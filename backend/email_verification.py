"""Stage 2 / 2A: mandatory email-ownership verification (Redis HMAC OTP).

Unverified accounts must not receive normal application JWTs.
Wholesale / B2B approval remains a separate gate — email verify never grants dealer pricing.

Stage 2A:
- Legacy email_verified=NULL does NOT count as proven ownership (challenge on new JWTs).
- OTP storage fails closed when shared Redis is required/unavailable (no multi-worker memory split-brain).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
from typing import Any, Optional

from fastapi import HTTPException

logger = logging.getLogger(__name__)

TTL_SEC = 600
MAX_ATTEMPTS = 5
RESEND_COOLDOWN_SEC = 60
CODE_DIGITS = 6

_MEM_LOCK = threading.Lock()
_MEM_CHALLENGES: dict[str, dict[str, Any]] = {}
_MEM_RESEND: dict[str, float] = {}
# Non-production only: last issued code for automated tests (never logged).
_TEST_CODES: dict[str, str] = {}


def peek_test_code(email: str) -> Optional[str]:
    """Return last OTP for staging/unit tests. Always None in production."""
    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    if env in {"production", "prod"}:
        return None
    with _MEM_LOCK:
        return _TEST_CODES.get(normalize_email(email))


def feature_enabled() -> bool:
    raw = (os.environ.get("REQUIRE_EMAIL_VERIFICATION", "1") or "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def legacy_policy() -> str:
    """How to treat email_verified=NULL rows.

    challenge (default): NULL is NOT proven ownership — new JWTs require verify/Clerk proof.
    grandfather: old Stage-2 behaviour (NULL allowed) — emergency only.
    """
    raw = (os.environ.get("EMAIL_VERIFICATION_LEGACY_POLICY", "challenge") or "challenge").strip().lower()
    if raw in {"grandfather", "allow", "legacy"}:
        return "grandfather"
    return "challenge"


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def parse_clerk_email_ownership(clerk_user: dict) -> tuple[str, bool]:
    """Extract primary Clerk email + whether verification.status == verified.

    Does not trust frontend flags. Synthetic phone placeholders are never verified.
    """
    emails = clerk_user.get("email_addresses") or []
    primary_id = clerk_user.get("primary_email_address_id")
    email = ""
    verified = False
    for row in emails:
        if not isinstance(row, dict):
            continue
        addr = (row.get("email_address") or "").strip().lower()
        verification = row.get("verification") if isinstance(row.get("verification"), dict) else {}
        status = str(verification.get("status") or "").strip().lower()
        if row.get("id") == primary_id or not email:
            email = addr
            verified = status == "verified"
            if row.get("id") == primary_id:
                break
    return email, verified


def assert_clerk_body_email_matches(clerk_email: str, body_email: str) -> None:
    """Reject account-linking takeover via mismatched frontend email."""
    want = normalize_email(clerk_email)
    got = normalize_email(body_email)
    if got and want and got != want:
        raise HTTPException(status_code=400, detail="Email does not match Clerk session")


def _pepper() -> bytes:
    for key in (
        "EMAIL_VERIFY_OTP_PEPPER",
        "PASSWORD_RESET_OTP_PEPPER",
        "JWT_SECRET",
    ):
        raw = (os.environ.get(key) or "").strip()
        if len(raw) >= 16:
            return raw.encode("utf-8")
    return b"samphone-email-verify-dev-pepper"


def validate_pepper_config() -> None:
    if not feature_enabled():
        return
    for key in ("EMAIL_VERIFY_OTP_PEPPER", "PASSWORD_RESET_OTP_PEPPER"):
        raw = (os.environ.get(key) or "").strip()
        if len(raw) >= 32:
            return
    if (os.environ.get("ENVIRONMENT", "development") or "").lower() in {"production", "prod"}:
        raise RuntimeError(
            "EMAIL_VERIFY_OTP_PEPPER (or PASSWORD_RESET_OTP_PEPPER) must be ≥32 chars in production"
        )


def _email_key(email: str) -> str:
    digest = hashlib.sha256(normalize_email(email).encode("utf-8")).hexdigest()[:32]
    return digest


def _redis_key(email: str) -> str:
    try:
        from redis_cache import key_prefix

        prefix = key_prefix()
    except Exception:
        prefix = "samphone:webapi:"
    return f"{prefix}emailverify:{_email_key(email)}"


def _resend_key(email: str) -> str:
    try:
        from redis_cache import key_prefix

        prefix = key_prefix()
    except Exception:
        prefix = "samphone:webapi:"
    return f"{prefix}emailverify:resend:{_email_key(email)}"


def _hmac_digest(email: str, code: str) -> str:
    msg = f"{normalize_email(email)}|{code}".encode("utf-8")
    return hmac.new(_pepper(), msg, hashlib.sha256).hexdigest()


def _redis():
    try:
        from redis_cache import sync_client

        return sync_client()
    except Exception:
        return None


def memory_fallback_allowed() -> bool:
    """In-process OTP is single-worker only — never for multi-worker production."""
    raw = (os.environ.get("EMAIL_VERIFY_ALLOW_MEMORY", "") or "").strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    if env in {"production", "prod", "staging"}:
        return False
    # Local unit tests / USE_MEMORY without Redis.
    try:
        from redis_cache import redis_configured

        if redis_configured():
            return False
    except Exception:
        pass
    return True


def shared_store_required() -> bool:
    """True when OTP must use shared Redis (fail closed if unavailable)."""
    raw = (os.environ.get("EMAIL_VERIFY_REQUIRE_REDIS", "") or "").strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    if env in {"production", "prod", "staging"}:
        return True
    try:
        from redis_cache import redis_configured

        return bool(redis_configured())
    except Exception:
        return False


def _raise_store_unavailable() -> None:
    raise HTTPException(
        status_code=503,
        detail="Email verification temporarily unavailable. Try again shortly.",
    )


def is_email_verified(user: Optional[dict]) -> bool:
    """True when the account may receive a normal app JWT.

    - role=admin → always verified
    - emailVerified True/1 → verified
    - emailVerified False/0 → not verified
    - emailVerified missing/None → legacy; default policy is challenge (NOT proven)
    """
    if not feature_enabled():
        return True
    if not user:
        return False
    if str(user.get("role") or "").lower() == "admin":
        return True
    flag = user.get("emailVerified")
    if flag is None and "email_verified" in user:
        flag = user.get("email_verified")
    if flag is None and "emailVerified" not in user and "email_verified" not in user:
        # Key absent (e.g. synthetic dict) — treat like NULL legacy.
        flag = None
    if flag is None:
        return legacy_policy() == "grandfather"
    if isinstance(flag, bool):
        return flag
    try:
        return int(flag) == 1
    except (TypeError, ValueError):
        return str(flag).strip().lower() in {"1", "true", "yes"}


def require_email_verified(user: Optional[dict]) -> None:
    if is_email_verified(user):
        return
    email = normalize_email((user or {}).get("email") or "")
    raise HTTPException(
        status_code=403,
        detail={
            "code": "email_verification_required",
            "message": "Email verification required",
            "email_verification_required": True,
            "email": email,
        },
    )


def verification_pending_payload(email: str, user: Optional[dict] = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "email_verification_required": True,
        "emailVerificationRequired": True,
        "email": normalize_email(email),
    }
    if user:
        safe = {
            k: user.get(k)
            for k in (
                "id",
                "email",
                "name",
                "role",
                "accountType",
                "wholesaleStatus",
                "isWholesale",
                "emailVerified",
                "phone",
                "businessName",
                "vatNumber",
            )
            if k in user or k == "emailVerified"
        }
        safe["email"] = normalize_email(email)
        safe["emailVerified"] = False
        out["user"] = safe
    return out


def _store_challenge(email: str, code_hmac: str) -> None:
    email_n = normalize_email(email)
    payload = {
        "hmac": code_hmac,
        "tries": 0,
        "exp": time.time() + TTL_SEC,
        "email": email_n,
    }
    client = _redis()
    key = _redis_key(email_n)
    if client is not None:
        try:
            client.setex(key, TTL_SEC, json.dumps(payload))
            return
        except Exception as exc:
            logger.warning("email_verify redis store failed: %s", exc)
            if shared_store_required() or not memory_fallback_allowed():
                _raise_store_unavailable()
    elif shared_store_required() or not memory_fallback_allowed():
        _raise_store_unavailable()
    with _MEM_LOCK:
        _MEM_CHALLENGES[key] = payload


def _load_challenge_raw(email: str) -> tuple[Optional[dict[str, Any]], str]:
    """Return (payload, backend) where backend is 'redis' | 'memory' | 'none'."""
    email_n = normalize_email(email)
    key = _redis_key(email_n)
    client = _redis()
    if client is not None:
        try:
            raw = client.get(key)
            if raw:
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8")
                data = json.loads(raw)
                if isinstance(data, dict):
                    return data, "redis"
            return None, "redis"
        except Exception as exc:
            logger.warning("email_verify redis load failed: %s", exc)
            if shared_store_required() or not memory_fallback_allowed():
                _raise_store_unavailable()
    elif shared_store_required() or not memory_fallback_allowed():
        # Challenge may have been issued on Redis earlier; without Redis we cannot verify safely.
        _raise_store_unavailable()
    with _MEM_LOCK:
        row = _MEM_CHALLENGES.get(key)
        return (dict(row) if row else None), "memory"


def _save_challenge(email: str, payload: dict[str, Any], *, backend: str) -> None:
    email_n = normalize_email(email)
    key = _redis_key(email_n)
    ttl = max(1, int(float(payload.get("exp") or 0) - time.time()))
    if backend == "redis":
        client = _redis()
        if client is None:
            _raise_store_unavailable()
        try:
            client.setex(key, ttl, json.dumps(payload))
            return
        except Exception:
            _raise_store_unavailable()
    with _MEM_LOCK:
        _MEM_CHALLENGES[key] = payload


def _delete_challenge(email: str, *, backend: Optional[str] = None) -> bool:
    """Delete challenge. Returns True if a value was removed (atomic consume signal for redis)."""
    email_n = normalize_email(email)
    key = _redis_key(email_n)
    deleted = False
    if backend in {None, "redis"}:
        client = _redis()
        if client is not None:
            try:
                deleted = bool(client.delete(key))
            except Exception:
                if backend == "redis":
                    _raise_store_unavailable()
    if backend in {None, "memory"}:
        with _MEM_LOCK:
            if key in _MEM_CHALLENGES:
                _MEM_CHALLENGES.pop(key, None)
                deleted = True
    return deleted


def _atomic_consume_redis(email: str, expected_hmac: str, code: str) -> str:
    """Watch/multi consume so two workers cannot both accept the same OTP."""
    email_n = normalize_email(email)
    key = _redis_key(email_n)
    client = _redis()
    if client is None:
        _raise_store_unavailable()
    got = "".join(ch for ch in (code or "") if ch.isdigit())
    candidate = _hmac_digest(email_n, got)

    # redis-py WatchError
    try:
        from redis.exceptions import WatchError
    except Exception:  # pragma: no cover
        WatchError = Exception  # type: ignore

    for _ in range(8):
        try:
            with client.pipeline() as pipe:
                pipe.watch(key)
                raw = pipe.get(key)
                if not raw:
                    pipe.unwatch()
                    raise HTTPException(
                        status_code=400,
                        detail="Verification code expired. Request a new one.",
                    )
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8")
                row = json.loads(raw)
                if not isinstance(row, dict):
                    pipe.unwatch()
                    raise HTTPException(status_code=400, detail="Invalid verification code")
                if time.time() > float(row.get("exp") or 0):
                    pipe.multi()
                    pipe.delete(key)
                    pipe.execute()
                    raise HTTPException(
                        status_code=400,
                        detail="Verification code expired. Request a new one.",
                    )
                tries = int(row.get("tries") or 0) + 1
                if tries > MAX_ATTEMPTS:
                    pipe.multi()
                    pipe.delete(key)
                    pipe.execute()
                    raise HTTPException(
                        status_code=429,
                        detail="Too many verification attempts. Request a new code.",
                    )
                expected = str(row.get("hmac") or "")
                if not expected or not hmac.compare_digest(expected, candidate):
                    row["tries"] = tries
                    ttl = max(1, int(float(row.get("exp") or 0) - time.time()))
                    pipe.multi()
                    pipe.setex(key, ttl, json.dumps(row))
                    pipe.execute()
                    raise HTTPException(status_code=400, detail="Invalid verification code")
                # Success — delete under watch so a concurrent worker cannot also succeed.
                pipe.multi()
                pipe.delete(key)
                pipe.execute()
                return email_n
        except WatchError:
            continue
        except HTTPException:
            raise
    raise HTTPException(status_code=409, detail="Verification busy. Try again.")


def _resend_allowed(email: str) -> bool:
    email_n = normalize_email(email)
    key = _resend_key(email_n)
    client = _redis()
    now = time.time()
    if client is not None:
        try:
            if client.get(key):
                return False
            client.setex(key, RESEND_COOLDOWN_SEC, "1")
            return True
        except Exception:
            if shared_store_required() or not memory_fallback_allowed():
                _raise_store_unavailable()
    elif shared_store_required() or not memory_fallback_allowed():
        _raise_store_unavailable()
    with _MEM_LOCK:
        until = float(_MEM_RESEND.get(key) or 0)
        if until > now:
            return False
        _MEM_RESEND[key] = now + RESEND_COOLDOWN_SEC
        return True


def _generate_code() -> str:
    upper = 10**CODE_DIGITS
    return f"{secrets.randbelow(upper):0{CODE_DIGITS}d}"


def _send_verification_email(email: str, code: str) -> None:
    try:
        from email_service import send_email_verification

        send_email_verification(email, code, ttl_minutes=TTL_SEC // 60)
    except Exception as exc:
        logger.warning("email_verify send failed for %s: %s", normalize_email(email), exc)


def issue_challenge(email: str, background_tasks=None, *, force: bool = False) -> dict[str, Any]:
    email_n = normalize_email(email)
    if not email_n or "@" not in email_n:
        raise HTTPException(status_code=400, detail="Valid email is required")
    if not force and not _resend_allowed(email_n):
        raise HTTPException(
            status_code=429,
            detail="Please wait before requesting another verification code",
        )
    if force:
        _resend_allowed(email_n)
    code = _generate_code()
    digest = _hmac_digest(email_n, code)
    _store_challenge(email_n, digest)
    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    if env not in {"production", "prod"}:
        with _MEM_LOCK:
            _TEST_CODES[email_n] = code
    if background_tasks is not None:
        background_tasks.add_task(_send_verification_email, email_n, code)
    else:
        _send_verification_email(email_n, code)
    return verification_pending_payload(email_n)


def verify_code(email: str, code: str) -> str:
    """Validate OTP. Returns normalized email on success. Consumes the challenge (one-time)."""
    email_n = normalize_email(email)
    got = "".join(ch for ch in (code or "") if ch.isdigit())
    if not email_n or len(got) != CODE_DIGITS:
        raise HTTPException(status_code=400, detail="Invalid verification code")

    client = _redis()
    if client is not None or shared_store_required():
        if client is None:
            _raise_store_unavailable()
        return _atomic_consume_redis(email_n, "", got)

    # Single-worker memory path (local only).
    row, backend = _load_challenge_raw(email_n)
    if backend != "memory":
        _raise_store_unavailable()
    if not row or time.time() > float(row.get("exp") or 0):
        _delete_challenge(email_n, backend="memory")
        raise HTTPException(status_code=400, detail="Verification code expired. Request a new one.")
    tries = int(row.get("tries") or 0) + 1
    row["tries"] = tries
    if tries > MAX_ATTEMPTS:
        _delete_challenge(email_n, backend="memory")
        raise HTTPException(
            status_code=429,
            detail="Too many verification attempts. Request a new code.",
        )
    expected = str(row.get("hmac") or "")
    candidate = _hmac_digest(email_n, got)
    if not expected or not hmac.compare_digest(expected, candidate):
        _save_challenge(email_n, row, backend="memory")
        raise HTTPException(status_code=400, detail="Invalid verification code")
    if not _delete_challenge(email_n, backend="memory"):
        raise HTTPException(status_code=400, detail="Invalid verification code")
    return email_n


def clear_test_state() -> None:
    with _MEM_LOCK:
        _MEM_CHALLENGES.clear()
        _MEM_RESEND.clear()
        _TEST_CODES.clear()
