"""Stage 4: password-reset OTP (app accounts) with session revocation.

Enumeration-safe request path. Confirm path updates hashed_password and
revokes all app JWTs. Clerk-managed password recovery remains on Clerk's own
flow; this module covers Samphone app DB passwords only.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import threading
import time
from typing import Any, Optional

from fastapi import HTTPException

logger = logging.getLogger(__name__)

TTL_SEC = 60
MAX_ATTEMPTS = 5
RESEND_COOLDOWN_SEC = 60
CODE_DIGITS = 6

_MEM_LOCK = threading.Lock()
_MEM_CHALLENGES: dict[str, dict[str, Any]] = {}
_MEM_RESEND: dict[str, float] = {}
_TEST_CODES: dict[str, str] = {}


def validate_otp_pepper_config() -> None:
    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    pepper = (os.environ.get("PASSWORD_RESET_OTP_PEPPER") or "").strip()
    if env in {"production", "prod"} and len(pepper) < 32:
        raise RuntimeError("PASSWORD_RESET_OTP_PEPPER missing or weak")
    # Local/staging: allow missing pepper so webapi can start for Stage work.


def feature_enabled() -> bool:
    raw = (os.environ.get("PASSWORD_RESET_ENABLED", "1") or "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def _pepper() -> str:
    pepper = (os.environ.get("PASSWORD_RESET_OTP_PEPPER") or "").strip()
    if pepper:
        return pepper
    # Dev/staging fallback — never use in production (validated at startup).
    return (os.environ.get("JWT_SECRET") or "dev-password-reset-pepper")[:64]


def _hash_code(email: str, code: str) -> str:
    msg = f"{normalize_email(email)}:{code}".encode("utf-8")
    return hmac.new(_pepper().encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _allow_memory() -> bool:
    raw = (os.environ.get("PASSWORD_RESET_ALLOW_MEMORY") or "").strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    require = (os.environ.get("PASSWORD_RESET_REQUIRE_REDIS") or "").strip().lower()
    if require in {"1", "true", "yes", "on"}:
        return False
    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    if env in {"production", "prod", "staging", "stage"}:
        return False
    try:
        import redis_cache

        return not redis_cache.redis_configured()
    except Exception:
        return True


def _redis():
    try:
        from redis_cache import sync_client

        return sync_client()
    except Exception:
        return None


def _redis_key(email: str) -> str:
    prefix = (os.environ.get("PASSWORD_RESET_REDIS_PREFIX") or "samphone:pwreset:").strip()
    if not prefix.endswith(":"):
        prefix = f"{prefix}:"
    digest = hashlib.sha256(normalize_email(email).encode("utf-8")).hexdigest()[:32]
    return f"{prefix}{digest}"


def _resend_redis_key(email: str) -> str:
    return f"{_redis_key(email)}:resend"


def _resend_allowed(email_n: str, now: float) -> bool:
    """True when a new OTP may be issued. Records cooldown in Redis when available."""
    client = _redis()
    if client is not None:
        try:
            key = _resend_redis_key(email_n)
            # SET NX EX — only the first request in the window proceeds.
            ok = client.set(key, str(int(now)), nx=True, ex=RESEND_COOLDOWN_SEC)
            if ok:
                with _MEM_LOCK:
                    _MEM_RESEND[email_n] = now
                return True
            return False
        except Exception as exc:
            logger.warning("password_reset resend redis failed: %s", type(exc).__name__)
            if not _allow_memory():
                raise HTTPException(status_code=503, detail="Password reset is temporarily unavailable")
    elif not _allow_memory():
        raise HTTPException(status_code=503, detail="Password reset is temporarily unavailable")
    with _MEM_LOCK:
        last = _MEM_RESEND.get(email_n, 0.0)
        if last and now - last < RESEND_COOLDOWN_SEC:
            return False
        _MEM_RESEND[email_n] = now
        return True


def peek_test_code(email: str) -> Optional[str]:
    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    if env in {"production", "prod"}:
        return None
    with _MEM_LOCK:
        return _TEST_CODES.get(normalize_email(email))


def clear_for_tests() -> None:
    with _MEM_LOCK:
        _MEM_CHALLENGES.clear()
        _MEM_RESEND.clear()
        _TEST_CODES.clear()


def issue_challenge(email: str, background_tasks, *, force: bool = False) -> None:
    """Store a reset OTP for a known account. Callers must already know the user exists
    but must not reveal that to the client."""
    if not feature_enabled():
        raise HTTPException(status_code=503, detail="Password reset is temporarily unavailable")
    email_n = normalize_email(email)
    if not email_n or "@" not in email_n:
        raise HTTPException(status_code=400, detail="Valid email is required")

    now = time.time()
    # Cooldown is enforced silently for callers that must stay enumeration-safe.
    # Returns without issuing when cooling down (unless force=True).
    if not force and not _resend_allowed(email_n, now):
        logger.info("security_event=password_reset_cooldown email_hash=%s", hashlib.sha256(email_n.encode()).hexdigest()[:12])
        return

    code = f"{secrets.randbelow(10 ** CODE_DIGITS):0{CODE_DIGITS}d}"
    row = {
        "code_hash": _hash_code(email_n, code),
        "exp": now + TTL_SEC,
        "tries": 0,
    }
    client = _redis()
    if client is not None:
        try:
            import json

            client.setex(_redis_key(email_n), TTL_SEC, json.dumps(row))
        except Exception as exc:
            logger.warning("password_reset redis set failed: %s", type(exc).__name__)
            client = None
    if client is None:
        if not _allow_memory():
            raise HTTPException(status_code=503, detail="Password reset is temporarily unavailable")
        with _MEM_LOCK:
            _MEM_CHALLENGES[email_n] = row

    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    if env not in {"production", "prod"}:
        with _MEM_LOCK:
            _TEST_CODES[email_n] = code

    background_tasks.add_task(_send_reset_email, email_n, code)


def _load_row(email_n: str) -> tuple[Optional[dict[str, Any]], Any, str]:
    row: Optional[dict[str, Any]] = None
    client = _redis()
    redis_key = _redis_key(email_n)
    if client is not None:
        try:
            import json

            raw = client.get(redis_key)
            if raw:
                row = json.loads(raw)
        except Exception as exc:
            logger.warning("password_reset redis get failed: %s", type(exc).__name__)
            client = None
    if row is None:
        if client is None and not _allow_memory():
            raise HTTPException(status_code=503, detail="Password reset is temporarily unavailable")
        with _MEM_LOCK:
            row = dict(_MEM_CHALLENGES.get(email_n) or {})
    return row, client, redis_key


def _normalize_code(code: str) -> str:
    got = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(got) != CODE_DIGITS:
        raise HTTPException(status_code=400, detail="Invalid or expired reset code")
    return got


def verify_challenge(email: str, code: str) -> str:
    """Validate OTP without consuming it. Confirm still consumes the same code."""
    if not feature_enabled():
        raise HTTPException(status_code=503, detail="Password reset is temporarily unavailable")
    email_n = normalize_email(email)
    got = _normalize_code(code)
    row, client, redis_key = _load_row(email_n)
    if not row or time.time() >= float(row.get("exp") or 0):
        _drop(email_n, client, redis_key)
        raise HTTPException(status_code=400, detail="Invalid or expired reset code")

    expected = str(row.get("code_hash") or "")
    if not hmac.compare_digest(expected, _hash_code(email_n, got)):
        tries = int(row.get("tries") or 0) + 1
        row["tries"] = tries
        if tries >= MAX_ATTEMPTS:
            _drop(email_n, client, redis_key)
            raise HTTPException(status_code=429, detail="Too many reset attempts. Request a new code.")
        _store_row(email_n, row, client, redis_key)
        raise HTTPException(status_code=400, detail="Invalid or expired reset code")

    return email_n


def verify_and_consume(email: str, code: str) -> str:
    """Validate OTP and consume it. Returns normalized email on success."""
    if not feature_enabled():
        raise HTTPException(status_code=503, detail="Password reset is temporarily unavailable")
    email_n = normalize_email(email)
    got = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(got) != CODE_DIGITS:
        raise HTTPException(status_code=400, detail="Invalid or expired reset code")

    row: Optional[dict[str, Any]] = None
    client = _redis()
    redis_key = _redis_key(email_n)
    if client is not None:
        try:
            import json

            raw = client.get(redis_key)
            if raw:
                row = json.loads(raw)
        except Exception as exc:
            logger.warning("password_reset redis get failed: %s", type(exc).__name__)
            client = None
    if row is None:
        if client is None and not _allow_memory():
            raise HTTPException(status_code=503, detail="Password reset is temporarily unavailable")
        with _MEM_LOCK:
            row = dict(_MEM_CHALLENGES.get(email_n) or {})

    if not row or time.time() >= float(row.get("exp") or 0):
        _drop(email_n, client, redis_key)
        raise HTTPException(status_code=400, detail="Invalid or expired reset code")

    tries = int(row.get("tries") or 0) + 1
    row["tries"] = tries
    if tries > MAX_ATTEMPTS:
        _drop(email_n, client, redis_key)
        raise HTTPException(status_code=429, detail="Too many reset attempts. Request a new code.")

    expected = str(row.get("code_hash") or "")
    if not hmac.compare_digest(expected, _hash_code(email_n, got)):
        _store_row(email_n, row, client, redis_key)
        raise HTTPException(status_code=400, detail="Invalid or expired reset code")

    _drop(email_n, client, redis_key)
    return email_n


def _store_row(email_n: str, row: dict, client, redis_key: str) -> None:
    ttl = max(1, int(float(row.get("exp") or time.time()) - time.time()))
    if client is not None:
        try:
            import json

            client.setex(redis_key, ttl, json.dumps(row))
            return
        except Exception:
            pass
    with _MEM_LOCK:
        _MEM_CHALLENGES[email_n] = row


def _drop(email_n: str, client, redis_key: str) -> None:
    if client is not None:
        try:
            client.delete(redis_key)
        except Exception:
            pass
    with _MEM_LOCK:
        _MEM_CHALLENGES.pop(email_n, None)
        _TEST_CODES.pop(email_n, None)


def _send_reset_email(email: str, code: str) -> None:
    try:
        from email_service import send_email

        send_email(
            email,
            "Reset your Samphone password",
            f"<p>Your password reset code is <strong>{code}</strong>.</p>"
            f"<p>It expires in 60 seconds. If you did not request this, ignore this email.</p>",
            f"Your password reset code is {code}. It expires in 60 seconds.",
        )
    except Exception as exc:
        logger.warning("Password reset email failed: %s", type(exc).__name__)
