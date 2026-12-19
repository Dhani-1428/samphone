"""Durable session-security pending state (DB-backed, not Redis).

Both myapi and webapi must call ``raise_if_session_security_pending`` after
loading the user. Missing/unreadable schema must fail closed — never treat
an absent column as pending=False.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import HTTPException

from security_hardening import log_security_event

logger = logging.getLogger(__name__)

PENDING_REASON_PASSWORD_RESET = "password_reset"
PENDING_DETAIL = (
    "Account temporarily locked while session security is recovered. "
    "Sign in with your password or complete password reset again."
)
PARTIAL_FAILURE_DETAIL = (
    "Partial failure: the password may have changed and this account is "
    "temporarily locked until session recovery completes. "
    "Retry password reset or use POST /auth/session-security/recover with email and password."
)
LOGIN_PENDING_DETAIL = (
    "Account temporarily locked while session security is recovered. "
    "Complete POST /auth/session-security/recover with your email and password "
    "(do not expect a new login token until recovery succeeds)."
)
SCHEMA_UNAVAILABLE_DETAIL = (
    "Authentication service temporarily unavailable "
    "(session security schema not verified)."
)

REQUIRED_USER_COLUMNS = (
    "session_security_pending",
    "session_security_reason",
    "session_security_at",
    "clerk_password_sync_pending",
)

# Process-local: True only after successful column verification this process.
_SCHEMA_OK: Optional[bool] = None
_SCHEMA_ENSURE_ATTEMPTED_AT: float = 0.0
_SCHEMA_ENSURE_COOLDOWN_SEC = 30.0


def mark_session_security_schema(ok: bool) -> None:
    global _SCHEMA_OK
    _SCHEMA_OK = bool(ok)
    if ok:
        logger.info("security_event=session_security_schema_ok")
    else:
        logger.critical("security_event=session_security_schema_missing")


def reset_session_security_schema_for_tests() -> None:
    """Test helper: clear process-local schema gate (does not touch the database)."""
    global _SCHEMA_OK, _SCHEMA_ENSURE_ATTEMPTED_AT
    _SCHEMA_OK = None
    _SCHEMA_ENSURE_ATTEMPTED_AT = 0.0


def session_security_schema_ok() -> bool:
    return _SCHEMA_OK is True


def _attempt_schema_ensure() -> None:
    """Ask AppDB to verify columns when this worker never warmed schema.

    Cooldown-limited so a down database cannot turn every auth request into a
    connection storm. Does not bypass the gate — only populates ``_SCHEMA_OK``.
    """
    global _SCHEMA_ENSURE_ATTEMPTED_AT
    import time

    now = time.time()
    if (now - float(_SCHEMA_ENSURE_ATTEMPTED_AT or 0)) < _SCHEMA_ENSURE_COOLDOWN_SEC:
        return
    _SCHEMA_ENSURE_ATTEMPTED_AT = now
    try:
        from app_db import get_app_db

        db = get_app_db()
        if not getattr(db, "configured", lambda: False)():
            return
        db.ensure_schema()
    except Exception as exc:
        logger.warning(
            "security_event=session_security_schema_ensure_failed err=%s",
            type(exc).__name__,
        )


def require_session_security_schema() -> None:
    """Fail closed if this process has not verified required users columns."""
    if _SCHEMA_OK is True:
        return
    # Workers that never ran startup ensure still verify once (Issue C / Dec17).
    _attempt_schema_ensure()
    if _SCHEMA_OK is True:
        return
    log_security_event("session_security_schema_unverified")
    raise HTTPException(status_code=503, detail=SCHEMA_UNAVAILABLE_DETAIL)


def verify_users_security_columns(column_names: set[str] | list[str]) -> bool:
    """Return True iff all REQUIRED_USER_COLUMNS are present in ``column_names``."""
    present = {str(c).lower() for c in column_names}
    missing = [c for c in REQUIRED_USER_COLUMNS if c not in present]
    ok = not missing
    mark_session_security_schema(ok)
    if missing:
        logger.critical(
            "security_event=session_security_schema_missing columns=%s",
            ",".join(missing),
        )
    return ok


def annotate_user_from_row(user: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    """Copy security fields from a DB row; mark schema readability on the user dict."""
    if "session_security_pending" not in row:
        user["_sessionSecuritySchemaOk"] = False
        user["sessionSecurityPending"] = None
        user["sessionSecurityReason"] = None
        user["sessionSecurityAt"] = None
        user["clerkPasswordSyncPending"] = None
        return user
    user["_sessionSecuritySchemaOk"] = True
    user["sessionSecurityPending"] = bool(row.get("session_security_pending"))
    user["sessionSecurityReason"] = row.get("session_security_reason")
    user["sessionSecurityAt"] = row.get("session_security_at")
    user["clerkPasswordSyncPending"] = bool(row.get("clerk_password_sync_pending"))
    return user


def is_session_security_pending(user: Optional[dict[str, Any]]) -> bool:
    """Return pending flag only when schema fields are readable; else raise 503."""
    require_session_security_schema()
    if not user:
        return False
    if user.get("_sessionSecuritySchemaOk") is False:
        raise HTTPException(status_code=503, detail=SCHEMA_UNAVAILABLE_DETAIL)
    if "sessionSecurityPending" in user:
        raw = user.get("sessionSecurityPending")
    elif "session_security_pending" in user:
        raw = user.get("session_security_pending")
    else:
        # Unannotated dict — never invent pending=False.
        raise HTTPException(status_code=503, detail=SCHEMA_UNAVAILABLE_DETAIL)
    if raw is None:
        raise HTTPException(status_code=503, detail=SCHEMA_UNAVAILABLE_DETAIL)
    if isinstance(raw, bool):
        return raw
    try:
        return int(raw) == 1
    except Exception:
        return bool(raw)


def raise_if_session_security_pending(user: Optional[dict[str, Any]]) -> None:
    """Reject authenticated API use while durable security recovery is required."""
    if not is_session_security_pending(user):
        return
    log_security_event(
        "session_security_pending_blocked",
        email_domain=_email_domain(user),
        reason=str(user.get("sessionSecurityReason") or user.get("session_security_reason") or ""),
    )
    raise HTTPException(status_code=403, detail=PENDING_DETAIL)


def raise_if_pending_blocks_login(user: Optional[dict[str, Any]]) -> None:
    """Refuse to mint a JWT for a pending account (myapi preferred policy)."""
    if not is_session_security_pending(user):
        return
    log_security_event(
        "session_security_pending_login_refused",
        email_domain=_email_domain(user),
    )
    raise HTTPException(status_code=403, detail=LOGIN_PENDING_DETAIL)


def _email_domain(user: Optional[dict[str, Any]]) -> str:
    email = str((user or {}).get("email") or "")
    return email.split("@")[-1] if "@" in email else ""


async def set_session_security_pending(email: str, *, reason: str, data_store, db) -> None:
    require_session_security_schema()
    updated = await data_store.update_user(
        email,
        {
            "sessionSecurityPending": True,
            "sessionSecurityReason": reason,
            "sessionSecurityAt": __import__("datetime").datetime.now(
                __import__("datetime").timezone.utc
            ).isoformat(),
        },
        db,
    )
    if not updated:
        raise HTTPException(status_code=500, detail="Could not set session security state")
    log_security_event(
        "session_security_pending_set",
        email_domain=(email.split("@")[-1] if "@" in email else ""),
        reason=reason,
    )
    logger.critical(
        "security_event=session_security_pending_set email_domain=%s reason=%s",
        email.split("@")[-1] if "@" in email else "",
        reason,
    )


async def clear_session_security_pending(email: str, *, data_store, db) -> None:
    require_session_security_schema()
    await data_store.update_user(
        email,
        {
            "sessionSecurityPending": False,
            "sessionSecurityReason": None,
            "sessionSecurityAt": None,
        },
        db,
    )
    log_security_event(
        "session_security_pending_cleared",
        email_domain=(email.split("@")[-1] if "@" in email else ""),
    )


async def set_clerk_sync_pending(email: str, *, data_store, db, pending: bool = True) -> None:
    require_session_security_schema()
    await data_store.update_user(email, {"clerkPasswordSyncPending": bool(pending)}, db)


def is_clerk_sync_pending(user: Optional[dict[str, Any]]) -> bool:
    require_session_security_schema()
    if not user:
        return False
    if user.get("_sessionSecuritySchemaOk") is False:
        raise HTTPException(status_code=503, detail=SCHEMA_UNAVAILABLE_DETAIL)
    raw = user.get("clerkPasswordSyncPending")
    if raw is None:
        raw = user.get("clerk_password_sync_pending")
    if isinstance(raw, bool):
        return raw
    try:
        return int(raw) == 1
    except Exception:
        return bool(raw)


AUTH_DB_UNAVAILABLE_DETAIL = (
    "Database temporarily unavailable; cannot verify session security. Try again shortly."
)
