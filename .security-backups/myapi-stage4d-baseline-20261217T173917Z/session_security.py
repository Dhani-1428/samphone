"""Session-security helpers referenced by auth routes.

Staging stub: durable pending/clerk-sync flags live on the user record when present.
Does not invent wholesale privileges. Fail-open for missing schema so local/USE_MEMORY works.
"""
from __future__ import annotations

from typing import Any, Optional

AUTH_DB_UNAVAILABLE_DETAIL = (
    "Database temporarily unavailable. Try again shortly."
)


def require_session_security_schema() -> None:
    return None


def is_session_security_pending(user: Optional[dict]) -> bool:
    if not user:
        return False
    prefs = user.get("notificationPrefs") or {}
    if isinstance(prefs, dict) and prefs.get("sessionSecurityPending"):
        return True
    return bool(user.get("sessionSecurityPending") or user.get("session_security_pending"))


def raise_if_session_security_pending(user: Optional[dict]) -> None:
    from fastapi import HTTPException

    if is_session_security_pending(user):
        raise HTTPException(
            status_code=403,
            detail="Account temporarily locked while session security is recovered.",
        )


def raise_if_pending_blocks_login(user: Optional[dict]) -> None:
    raise_if_session_security_pending(user)


def is_clerk_sync_pending(user: Optional[dict]) -> bool:
    if not user:
        return False
    prefs = user.get("notificationPrefs") or {}
    if isinstance(prefs, dict) and prefs.get("clerkSyncPending"):
        return True
    return bool(user.get("clerkSyncPending") or user.get("clerk_sync_pending"))


async def clear_session_security_pending(
    email: str, *, data_store=None, db=None
) -> None:
    if data_store is None:
        return
    user = await data_store.find_user(email, db)
    if not user:
        return
    prefs = dict(user.get("notificationPrefs") or {})
    prefs.pop("sessionSecurityPending", None)
    await data_store.update_user(
        email,
        {"notificationPrefs": prefs, "sessionSecurityPending": False},
        db,
    )


async def set_clerk_sync_pending(
    email: str, *, data_store=None, db=None, pending: bool = True
) -> None:
    if data_store is None:
        return
    user = await data_store.find_user(email, db)
    if not user:
        return
    prefs = dict(user.get("notificationPrefs") or {})
    if pending:
        prefs["clerkSyncPending"] = True
    else:
        prefs.pop("clerkSyncPending", None)
    await data_store.update_user(
        email,
        {"notificationPrefs": prefs, "clerkSyncPending": bool(pending)},
        db,
    )
