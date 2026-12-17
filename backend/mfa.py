"""Email OTP MFA used by `/auth/mfa/verify` (webapi + myapi).

Stage 4B: Redis-backed challenges (shared across workers/APIs). Memory only when
explicitly allowed for local/dev — never for staging/production-like envs.

Challenge tokens authorize MFA verify only; they are not application JWTs.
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
MAX_TRIES = 8
CODE_DIGITS = 6

_MEM_LOCK = threading.Lock()
_MEM_CHALLENGES: dict[str, dict[str, Any]] = {}
_TEST_CODES: dict[str, str] = {}


def admin_mfa_required() -> bool:
    raw = (os.environ.get("REQUIRE_ADMIN_MFA", "1") or "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def login_mfa_required(user: dict) -> bool:
    role = str((user or {}).get("role") or "").strip().lower()
    if role == "admin" and admin_mfa_required():
        return True
    if os.environ.get("REQUIRE_LOGIN_MFA", "0") == "1":
        return True
    prefs = (user or {}).get("notificationPrefs") or {}
    return bool(prefs.get("mfaEnabled") or prefs.get("mfa_enabled"))


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def _pepper() -> str:
    for key in ("MFA_OTP_PEPPER", "PASSWORD_RESET_OTP_PEPPER", "JWT_SECRET"):
        raw = (os.environ.get(key) or "").strip()
        if len(raw) >= 16:
            return raw
    return "samphone-mfa-dev-pepper"


def _hash_code(email: str, code: str) -> str:
    msg = f"{normalize_email(email)}:{code}".encode("utf-8")
    return hmac.new(_pepper().encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _allow_memory() -> bool:
    raw = (os.environ.get("MFA_ALLOW_MEMORY") or "").strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    require = (os.environ.get("MFA_REQUIRE_REDIS") or "").strip().lower()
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


def _redis_prefix() -> str:
    raw = (os.environ.get("MFA_REDIS_PREFIX") or "samphone:mfa:").strip()
    if not raw.endswith(":"):
        raw = f"{raw}:"
    return raw


def _challenge_key(token: str) -> str:
    digest = hashlib.sha256((token or "").encode("utf-8")).hexdigest()[:40]
    return f"{_redis_prefix()}chal:{digest}"


def _raise_unavailable() -> None:
    raise HTTPException(
        status_code=503,
        detail="MFA temporarily unavailable. Try again shortly.",
    )


def peek_test_code(mfa_token: str) -> Optional[str]:
    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    if env in {"production", "prod"}:
        return None
    key = (mfa_token or "").strip()
    with _MEM_LOCK:
        if key in _TEST_CODES:
            return _TEST_CODES.get(key)
    row = _load_row(key)
    if not row:
        return None
    return str(row.get("test_code") or "") or None


def clear_challenges_for_tests() -> None:
    with _MEM_LOCK:
        _MEM_CHALLENGES.clear()
        _TEST_CODES.clear()


def issue_challenge(email: str, background_tasks) -> dict:
    email_n = normalize_email(email)
    if not email_n or "@" not in email_n:
        raise HTTPException(status_code=400, detail="Email is required for MFA")
    token = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(10 ** CODE_DIGITS):0{CODE_DIGITS}d}"
    now = time.time()
    row: dict[str, Any] = {
        "email": email_n,
        "code_hash": _hash_code(email_n, code),
        "exp": now + TTL_SEC,
        "tries": 0,
    }
    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    if env not in {"production", "prod"}:
        row["test_code"] = code

    client = _redis()
    stored = False
    if client is not None:
        try:
            client.setex(_challenge_key(token), TTL_SEC, json.dumps(row))
            stored = True
        except Exception as exc:
            logger.warning("mfa redis set failed: %s", type(exc).__name__)
            client = None
    if not stored:
        if not _allow_memory():
            _raise_unavailable()
        with _MEM_LOCK:
            _MEM_CHALLENGES[token] = row

    if env not in {"production", "prod"}:
        with _MEM_LOCK:
            _TEST_CODES[token] = code

    background_tasks.add_task(_send_code_email, email_n, code)
    return {
        "mfa_required": True,
        "mfaRequired": True,
        "mfa_token": token,
        "mfaToken": token,
    }


def _load_row(token: str) -> Optional[dict[str, Any]]:
    key = (token or "").strip()
    if not key:
        return None
    client = _redis()
    if client is not None:
        try:
            raw = client.get(_challenge_key(key))
            if raw:
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8")
                return json.loads(raw)
        except Exception as exc:
            logger.warning("mfa redis get failed: %s", type(exc).__name__)
            if not _allow_memory():
                _raise_unavailable()
    elif not _allow_memory():
        _raise_unavailable()
    with _MEM_LOCK:
        row = _MEM_CHALLENGES.get(key)
        return dict(row) if row else None


def _store_row(token: str, row: dict[str, Any]) -> None:
    key = (token or "").strip()
    ttl = max(1, int(float(row.get("exp") or time.time()) - time.time()))
    client = _redis()
    if client is not None:
        try:
            client.setex(_challenge_key(key), ttl, json.dumps(row))
            return
        except Exception:
            if not _allow_memory():
                _raise_unavailable()
    elif not _allow_memory():
        _raise_unavailable()
    with _MEM_LOCK:
        _MEM_CHALLENGES[key] = row


def _drop(token: str) -> None:
    key = (token or "").strip()
    client = _redis()
    if client is not None:
        try:
            client.delete(_challenge_key(key))
        except Exception:
            pass
    with _MEM_LOCK:
        _MEM_CHALLENGES.pop(key, None)
        _TEST_CODES.pop(key, None)


def _verify_redis_challenge(client, key: str, got: str, email: Optional[str]) -> str:
    """Redis path with WATCH/MULTI for atomic consume (works without Lua cjson)."""
    rkey = _challenge_key(key)
    for _ in range(5):
        try:
            client.watch(rkey)
            raw = client.get(rkey)
            if not raw:
                client.unwatch()
                raise HTTPException(status_code=400, detail="MFA session expired. Sign in again.")
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            row = json.loads(raw)
            if time.time() > float(row.get("exp") or 0):
                pipe = client.pipeline()
                pipe.delete(rkey)
                pipe.execute()
                raise HTTPException(status_code=400, detail="MFA session expired. Sign in again.")
            stored_email = normalize_email(str(row.get("email") or ""))
            tries = int(row.get("tries") or 0) + 1
            row["tries"] = tries
            if tries > MAX_TRIES:
                pipe = client.pipeline()
                pipe.delete(rkey)
                pipe.execute()
                raise HTTPException(status_code=429, detail="Too many MFA attempts. Sign in again.")
            if email and normalize_email(email) not in {"", stored_email}:
                pipe = client.pipeline()
                ttl = max(1, int(float(row.get("exp") or time.time()) - time.time()))
                pipe.setex(rkey, ttl, json.dumps(row))
                pipe.execute()
                raise HTTPException(status_code=400, detail="MFA email mismatch")
            expected = str(row.get("code_hash") or "")
            if not expected or not hmac.compare_digest(expected, _hash_code(stored_email, got)):
                pipe = client.pipeline()
                ttl = max(1, int(float(row.get("exp") or time.time()) - time.time()))
                pipe.setex(rkey, ttl, json.dumps(row))
                pipe.execute()
                raise HTTPException(status_code=400, detail="Invalid verification code")
            pipe = client.pipeline()
            pipe.delete(rkey)
            pipe.execute()
            return stored_email
        except HTTPException:
            try:
                client.unwatch()
            except Exception:
                pass
            raise
        except Exception as exc:
            # WATCH conflict / transient — retry
            logger.debug("mfa redis watch retry: %s", type(exc).__name__)
            try:
                client.unwatch()
            except Exception:
                pass
            continue
    raise HTTPException(status_code=400, detail="MFA session expired. Sign in again.")


def verify_challenge(mfa_token: str, code: str, email: Optional[str] = None) -> str:
    """Atomically validate and consume an MFA challenge. Returns normalized email."""
    key = (mfa_token or "").strip()
    got = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(got) != CODE_DIGITS:
        raise HTTPException(status_code=400, detail="Invalid verification code")

    client = _redis()
    if client is not None:
        try:
            email_n = _verify_redis_challenge(client, key, got, email)
            with _MEM_LOCK:
                _MEM_CHALLENGES.pop(key, None)
                _TEST_CODES.pop(key, None)
            return email_n
        except HTTPException:
            raise
        except Exception as exc:
            logger.warning("mfa redis verify failed: %s", type(exc).__name__)
            if not _allow_memory():
                _raise_unavailable()

    # Memory path (local/dev/tests only) — guarded by process lock for concurrent verifies.
    with _MEM_LOCK:
        row = _MEM_CHALLENGES.get(key)
        if not row or time.time() > float(row.get("exp") or 0):
            _MEM_CHALLENGES.pop(key, None)
            _TEST_CODES.pop(key, None)
            raise HTTPException(status_code=400, detail="MFA session expired. Sign in again.")
        tries = int(row.get("tries") or 0) + 1
        row["tries"] = tries
        if tries > MAX_TRIES:
            _MEM_CHALLENGES.pop(key, None)
            _TEST_CODES.pop(key, None)
            raise HTTPException(status_code=429, detail="Too many MFA attempts. Sign in again.")
        stored_email = normalize_email(str(row.get("email") or ""))
        if email and normalize_email(email) not in {"", stored_email}:
            raise HTTPException(status_code=400, detail="MFA email mismatch")
        expected = str(row.get("code_hash") or "")
        if expected:
            if not hmac.compare_digest(expected, _hash_code(stored_email, got)):
                raise HTTPException(status_code=400, detail="Invalid verification code")
        else:
            legacy = str(row.get("code") or "")
            if not legacy or got != legacy:
                raise HTTPException(status_code=400, detail="Invalid verification code")
        _MEM_CHALLENGES.pop(key, None)
        _TEST_CODES.pop(key, None)
        return stored_email


def _send_code_email(email: str, code: str) -> None:
    try:
        from email_service import send_email

        send_email(
            email,
            "Your Samphone verification code",
            f"<p>Your verification code is <strong>{code}</strong>.</p><p>It expires in 10 minutes.</p>",
            f"Your verification code is {code}. It expires in 10 minutes.",
        )
    except Exception as exc:
        logger.warning("MFA email failed for %s: %s", email, exc)
    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    if env in {"development", "test", "testing"} and os.environ.get("MFA_LOG_CODES", "").strip() in {
        "1",
        "true",
        "yes",
    }:
        logger.info("MFA code for %s: %s", email, code)
