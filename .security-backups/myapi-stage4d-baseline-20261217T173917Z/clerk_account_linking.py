"""Stage 2B: secure Clerk ↔ Samphone account linking (staging / local).

Policy goals
------------
- Never trust frontend-supplied email as identity proof.
- Never remap a Clerk identity onto a different Samphone inbox via the temporary
  B2C guest allowlist (that path enabled takeover of already-verified accounts).
- Bind clerk_id ↔ account email permanently (Redis; optional users.clerk_id).
- One Clerk identity ↔ one Samphone account; block silent reassignment.
- Guest allowlist may only hint B2C for the Clerk-owned inbox itself.
- Wholesale / admin boundaries are never granted or stripped by guest matching.
- Synthetic ``*@phone.users.samphone.cloud`` emails never prove email ownership.

No production deploy is performed by this module.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass
from typing import Any, Optional

from fastapi import HTTPException

logger = logging.getLogger(__name__)

_PHONE_PLACEHOLDER_SUFFIX = "@phone.users.samphone.cloud"
_LINK_PREFIX_DEFAULT = "samphone:clerklink:"
_LOCK_TTL_SEC = 15
_BIND_TTL_SEC = 60 * 60 * 24 * 365 * 5  # long-lived binding; not a session

_MEM_LOCK = threading.Lock()
_MEM_BIND_CLERK: dict[str, str] = {}  # clerk_id → email
_MEM_BIND_EMAIL: dict[str, str] = {}  # email → clerk_id
_MEM_LOCKS: dict[str, float] = {}


def policy_mode() -> str:
    """strict (default) | legacy (emergency remap — staging debug only)."""
    raw = (os.environ.get("CLERK_ACCOUNT_LINKING_POLICY", "strict") or "strict").strip().lower()
    if raw in {"legacy", "allow_remap", "off"}:
        return "legacy"
    return "strict"


def feature_enabled() -> bool:
    raw = (os.environ.get("CLERK_ACCOUNT_LINKING_ENABLED", "1") or "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def is_synthetic_phone_email(email: str) -> bool:
    return normalize_email(email).endswith(_PHONE_PLACEHOLDER_SUFFIX)


def _link_prefix() -> str:
    raw = (os.environ.get("CLERK_LINK_REDIS_PREFIX") or _LINK_PREFIX_DEFAULT).strip()
    if not raw:
        raw = _LINK_PREFIX_DEFAULT
    return raw if raw.endswith(":") else f"{raw}:"


def _redis():
    try:
        import redis_cache

        return redis_cache.sync_client()
    except Exception:
        return None


def _allow_memory() -> bool:
    raw = (os.environ.get("CLERK_LINK_ALLOW_MEMORY", "") or "").strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    return env not in {"production", "prod"} and _redis() is None


def _require_redis() -> bool:
    raw = (os.environ.get("CLERK_LINK_REQUIRE_REDIS", "") or "").strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    return (os.environ.get("ENVIRONMENT", "development") or "").lower() in {"production", "prod"}


def clear_test_state() -> None:
    with _MEM_LOCK:
        _MEM_BIND_CLERK.clear()
        _MEM_BIND_EMAIL.clear()
        _MEM_LOCKS.clear()


def log_link_event(event: str, **fields: Any) -> None:
    parts = [f"security_event={event}"]
    for key, value in fields.items():
        lk = str(key).lower()
        if lk in {"password", "token", "secret", "authorization", "jwt", "clerk_token"}:
            continue
        if lk in {"email", "account_email", "clerk_email", "target_email"}:
            # Hash-ish redaction: keep domain only for ops signal.
            em = normalize_email(str(value or ""))
            if "@" in em:
                value = f"*@{em.split('@', 1)[1]}"
            else:
                value = "*"
        parts.append(f"{key}={value}")
    logger.warning(" ".join(parts))


@dataclass(frozen=True)
class LinkDecision:
    """Resolved Samphone account key for a Clerk session."""

    account_email: str
    clerk_id: str
    clerk_email: str
    email_verified_by_clerk: bool
    synthetic_phone_email: bool
    guest_b2c: bool
    guest_display_name: str
    guest_phone: str
    remapped: bool
    reason: str


def match_guest_hint(*, clerk_email: str, clerk_phone: str) -> Optional[dict]:
    """Allowlist match from verified Clerk claims only (never body.phone / body.email)."""
    from wholesale import match_temporary_clerk_b2c

    return match_temporary_clerk_b2c(
        email=normalize_email(clerk_email),
        phone=(clerk_phone or "").strip(),
    )


def resolve_link_identity(
    clerk: dict,
    *,
    body_email: str = "",
    body_phone: str = "",
) -> LinkDecision:
    """Decide which Samphone inbox this Clerk session may open.

    Strict policy: account_email is always the Clerk-derived email (verified or
    synthetic placeholder). Guest allowlist never rewrites the inbox.
    """
    import email_verification as ev

    clerk_email = normalize_email(clerk.get("email") or "")
    clerk_id = str(clerk.get("clerk_id") or "").strip()
    synthetic = bool(clerk.get("synthetic_phone_email")) or is_synthetic_phone_email(clerk_email)
    clerk_verified = bool(clerk.get("email_verified")) and not synthetic
    clerk_phone = str(clerk.get("phone") or "").strip()

    # Frontend email is never identity — only reject mismatches (Stage 2A).
    ev.assert_clerk_body_email_matches(clerk_email, body_email or "")

    if not clerk_email or "@" not in clerk_email:
        raise HTTPException(status_code=400, detail="Clerk user has no email")
    if not clerk_id:
        raise HTTPException(status_code=401, detail="Clerk token missing subject")

    guest = match_guest_hint(clerk_email=clerk_email, clerk_phone=clerk_phone)
    # body_phone must never select an allowlist row (Stage 2B).
    if body_phone and not guest and is_synthetic_phone_email(clerk_email):
        log_link_event(
            "clerk_link_body_phone_ignored",
            clerk_id=clerk_id,
            synthetic=1,
        )

    guest_b2c = guest is not None
    guest_name = str((guest or {}).get("name") or "").strip()
    guest_phone = str((guest or {}).get("phone") or "").strip() or clerk_phone

    account_email = clerk_email
    remapped = False
    reason = "clerk_email"

    if guest and policy_mode() == "legacy":
        target = normalize_email(str(guest.get("email") or ""))
        if target and target != clerk_email:
            account_email = target
            remapped = True
            reason = "legacy_guest_remap"
            log_link_event(
                "clerk_link_legacy_remap",
                clerk_id=clerk_id,
                remapped=1,
            )
    elif guest:
        target = normalize_email(str(guest.get("email") or ""))
        if target and target != clerk_email:
            # Explicitly refuse remap — keep Clerk-owned inbox.
            log_link_event(
                "clerk_link_remap_blocked",
                clerk_id=clerk_id,
                guest_b2c=1,
                reason="allowlist_email_mismatch",
            )
            reason = "guest_hint_no_remap"
        else:
            reason = "guest_same_email" if target else "guest_phone_hint"

    return LinkDecision(
        account_email=account_email,
        clerk_id=clerk_id,
        clerk_email=clerk_email,
        email_verified_by_clerk=clerk_verified,
        synthetic_phone_email=synthetic,
        guest_b2c=guest_b2c,
        guest_display_name=guest_name,
        guest_phone=guest_phone,
        remapped=remapped,
        reason=reason,
    )


def _mem_get_bind(clerk_id: str = "", email: str = "") -> tuple[Optional[str], Optional[str]]:
    with _MEM_LOCK:
        if clerk_id:
            return _MEM_BIND_CLERK.get(clerk_id), None
        if email:
            return None, _MEM_BIND_EMAIL.get(normalize_email(email))
    return None, None


def _redis_get(key: str) -> tuple[bool, Optional[str]]:
    client = _redis()
    if client is None:
        return False, None
    try:
        raw = client.get(f"{_link_prefix()}{key}")
        if raw is None:
            return True, None
        return True, str(raw)
    except Exception as exc:
        log_link_event("clerk_link_redis_get_failed", err=type(exc).__name__)
        return False, None


def _redis_setnx(key: str, value: str, ttl: int) -> tuple[bool, bool]:
    """Return (ok, created). ok=False → Redis unavailable."""
    client = _redis()
    if client is None:
        return False, False
    try:
        created = bool(client.set(f"{_link_prefix()}{key}", value, nx=True, ex=ttl))
        if not created:
            # Confirm existing value for conflict detection.
            pass
        return True, created
    except Exception as exc:
        log_link_event("clerk_link_redis_set_failed", err=type(exc).__name__)
        return False, False


def _redis_getset_check(key: str, expect: str) -> tuple[bool, Optional[str]]:
    ok, val = _redis_get(key)
    return ok, val


def acquire_link_lock(clerk_id: str, account_email: str) -> None:
    """Serialize concurrent linking for the same Clerk id / inbox."""
    if not feature_enabled():
        return
    cid = (clerk_id or "").strip()
    em = normalize_email(account_email)
    keys = [f"lock:clerk:{cid}", f"lock:email:{em}"]
    held: list[str] = []
    client_ok = True
    for key in keys:
        ok, created = _redis_setnx(key, "1", _LOCK_TTL_SEC)
        if not ok:
            client_ok = False
            break
        if not created:
            for h in held:
                try:
                    client = _redis()
                    if client is not None:
                        client.delete(f"{_link_prefix()}{h}")
                except Exception:
                    pass
            log_link_event("clerk_link_concurrent_blocked", clerk_id=cid)
            raise HTTPException(
                status_code=409,
                detail="Account linking already in progress. Try again shortly.",
            )
        held.append(key)
    if client_ok:
        return
    if _require_redis():
        raise HTTPException(status_code=503, detail="Account linking temporarily unavailable")
    if not _allow_memory():
        raise HTTPException(status_code=503, detail="Account linking temporarily unavailable")
    now = time.monotonic()
    with _MEM_LOCK:
        stale = [k for k, ts in _MEM_LOCKS.items() if now - ts > _LOCK_TTL_SEC]
        for k in stale:
            _MEM_LOCKS.pop(k, None)
        for key in keys:
            if key in _MEM_LOCKS:
                log_link_event("clerk_link_concurrent_blocked", clerk_id=cid, store="memory")
                raise HTTPException(
                    status_code=409,
                    detail="Account linking already in progress. Try again shortly.",
                )
            _MEM_LOCKS[key] = now


def release_link_lock(clerk_id: str, account_email: str) -> None:
    cid = (clerk_id or "").strip()
    em = normalize_email(account_email)
    keys = [f"lock:clerk:{cid}", f"lock:email:{em}"]
    client = _redis()
    if client is not None:
        try:
            for key in keys:
                client.delete(f"{_link_prefix()}{key}")
        except Exception:
            pass
    with _MEM_LOCK:
        for key in keys:
            _MEM_LOCKS.pop(key, None)


def get_bound_email_for_clerk(clerk_id: str) -> Optional[str]:
    cid = (clerk_id or "").strip()
    if not cid:
        return None
    ok, val = _redis_get(f"clerk:{cid}")
    if ok:
        return normalize_email(val or "") or None
    if _allow_memory():
        bound, _ = _mem_get_bind(clerk_id=cid)
        return normalize_email(bound or "") or None
    return None


def get_bound_clerk_for_email(email: str) -> Optional[str]:
    em = normalize_email(email)
    if not em:
        return None
    ok, val = _redis_get(f"email:{em}")
    if ok:
        return (val or "").strip() or None
    if _allow_memory():
        _, bound = _mem_get_bind(email=em)
        return (bound or "").strip() or None
    return None


def assert_bindings_allow(decision: LinkDecision, existing: Optional[dict]) -> None:
    """Prevent one Clerk id claiming multiple accounts / silent reassignment."""
    if not feature_enabled():
        return
    cid = decision.clerk_id
    em = decision.account_email

    bound_email = get_bound_email_for_clerk(cid)
    if bound_email and bound_email != em:
        log_link_event(
            "clerk_link_duplicate_identity_blocked",
            clerk_id=cid,
            reason="clerk_already_bound",
        )
        raise HTTPException(
            status_code=403,
            detail="This Clerk identity is already linked to another account",
        )

    bound_clerk = get_bound_clerk_for_email(em)
    if bound_clerk and bound_clerk != cid:
        log_link_event(
            "clerk_link_reassign_blocked",
            clerk_id=cid,
            reason="email_already_bound",
        )
        raise HTTPException(
            status_code=403,
            detail="This account is already linked to a different Clerk identity",
        )

    # DB-held clerk_id (when column present) must agree.
    if existing:
        existing_clerk = str(existing.get("clerkId") or existing.get("clerk_id") or "").strip()
        if existing_clerk and existing_clerk != cid:
            log_link_event(
                "clerk_link_reassign_blocked",
                clerk_id=cid,
                reason="db_clerk_mismatch",
            )
            raise HTTPException(
                status_code=403,
                detail="This account is already linked to a different Clerk identity",
            )


def bind_clerk_identity(decision: LinkDecision) -> None:
    """Permanently associate clerk_id ↔ account_email (idempotent)."""
    if not feature_enabled():
        return
    cid = decision.clerk_id
    em = decision.account_email
    if not cid or not em:
        return

    ok1, created1 = _redis_setnx(f"clerk:{cid}", em, _BIND_TTL_SEC)
    ok2, created2 = _redis_setnx(f"email:{em}", cid, _BIND_TTL_SEC)
    if ok1 and ok2:
        # If keys already existed, verify they match (SETNX no-op).
        _, be = _redis_get(f"clerk:{cid}")
        _, bc = _redis_get(f"email:{em}")
        if normalize_email(be or "") not in {"", em} or (bc or "").strip() not in {"", cid}:
            log_link_event("clerk_link_bind_conflict", clerk_id=cid)
            raise HTTPException(status_code=403, detail="Clerk account binding conflict")
        if created1 or created2:
            log_link_event("clerk_link_bound", clerk_id=cid, guest_b2c=int(decision.guest_b2c))
        return

    if _require_redis():
        raise HTTPException(status_code=503, detail="Account linking temporarily unavailable")
    if not _allow_memory():
        raise HTTPException(status_code=503, detail="Account linking temporarily unavailable")

    with _MEM_LOCK:
        prev_e = _MEM_BIND_CLERK.get(cid)
        prev_c = _MEM_BIND_EMAIL.get(em)
        if prev_e and prev_e != em:
            raise HTTPException(
                status_code=403,
                detail="This Clerk identity is already linked to another account",
            )
        if prev_c and prev_c != cid:
            raise HTTPException(
                status_code=403,
                detail="This account is already linked to a different Clerk identity",
            )
        _MEM_BIND_CLERK[cid] = em
        _MEM_BIND_EMAIL[em] = cid
    log_link_event("clerk_link_bound", clerk_id=cid, store="memory", guest_b2c=int(decision.guest_b2c))


def assert_session_email_ownership(decision: LinkDecision, user: dict) -> dict:
    """Gate JWT issuance: Clerk must own the same inbox as the Samphone row.

    Returns a small policy dict consumed by clerk_sync:
      allow_auto_verify: mark emailVerified from Clerk claim
      allow_jwt_via_account_flag: trust existing emailVerified only if emails match
    """
    account_email = normalize_email(user.get("email") or "")
    if account_email != decision.account_email:
        log_link_event(
            "clerk_link_email_mismatch_blocked",
            clerk_id=decision.clerk_id,
            reason="user_email_ne_decision",
        )
        raise HTTPException(status_code=403, detail="Account email does not match Clerk identity")

    if decision.account_email != decision.clerk_email:
        # Remap path (legacy only): never auto-verify / never trust prior verification
        # for a different Clerk inbox — require OTP to the remapped inbox.
        log_link_event(
            "clerk_link_remapped_requires_otp",
            clerk_id=decision.clerk_id,
            remapped=1,
        )
        return {"allow_auto_verify": False, "force_otp": True}

    if decision.synthetic_phone_email:
        return {"allow_auto_verify": False, "force_otp": True}

    if decision.email_verified_by_clerk:
        return {"allow_auto_verify": True, "force_otp": False}

    return {"allow_auto_verify": False, "force_otp": False}


def guest_updates_for_existing(existing: dict, decision: LinkDecision) -> dict:
    """Guest allowlist must not strip wholesale/admin on an existing account.

    Only apply B2C coercion when the account is not already a business/admin row.
    """
    from wholesale import is_business_account

    if not decision.guest_b2c:
        return {}
    if str(existing.get("role") or "").lower() == "admin":
        return {}
    if is_business_account(existing):
        log_link_event(
            "clerk_link_guest_skip_business",
            clerk_id=decision.clerk_id,
            reason="preserve_wholesale",
        )
        return {}
    return {
        "accountType": "b2c",
        "isWholesale": False,
        "wholesaleStatus": None,
        "businessName": "",
        "vatNumber": "",
        "businessType": "",
    }


def clerk_id_user_update(decision: LinkDecision) -> dict:
    return {"clerkId": decision.clerk_id, "clerk_id": decision.clerk_id}
