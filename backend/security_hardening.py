"""Production security helpers: rate limits, lockout, CORS, headers, safe errors."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time
import logging
import unicodedata
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Optional

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

logger = logging.getLogger("security")

# --- CORS ---
DEFAULT_CORS_ORIGINS = (
    "https://www.samphone.pt,"
    "https://samphone.pt,"
    "https://staging.samphone.pt,"
    "https://samphone.eu,"
    "https://www.samphone.eu,"
    "https://samphone.cloud,"
    "https://www.samphone.cloud,"
    "http://localhost:8081,"
    "http://localhost:19006,"
    "http://localhost:5173,"
    "http://localhost:4173,"
    "http://127.0.0.1:8081,"
    "http://127.0.0.1:19006,"
    "http://127.0.0.1:5173,"
    "http://127.0.0.1:4173"
)


def cors_origins() -> list[str]:
    raw = os.environ.get("CORS_ALLOW_ORIGINS", DEFAULT_CORS_ORIGINS).strip()
    if raw == "*":
        logger.warning("CORS_ALLOW_ORIGINS=* is insecure — restrict in production")
        return ["*"]
    origins = [o.strip() for o in raw.split(",") if o.strip()]
    return origins or list(DEFAULT_CORS_ORIGINS.split(","))


# --- Rate limiting (in-memory; use Redis in multi-instance prod) ---
class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, Deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, *, limit: int, window_sec: float) -> None:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window_sec:
                q.popleft()
            if len(q) >= limit:
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please try again later.",
                )
            q.append(now)


rate_limiter = RateLimiter()


def _first_ip(value: str) -> str:
    return (value or "").split(",")[0].strip()


def client_ip(request: Request) -> str:
    for header in ("x-vercel-forwarded-for", "x-real-ip", "x-forwarded-for", "cf-connecting-ip"):
        ip = _first_ip(request.headers.get(header) or "")
        if ip:
            return ip
    if request.client:
        return request.client.host or "unknown"
    return "unknown"


def rate_limit(request: Request, bucket: str, *, limit: int, window_sec: float) -> None:
    rate_limiter.check(f"{bucket}:{client_ip(request)}", limit=limit, window_sec=window_sec)


def auth_attempt_limit(
    request: Request,
    email: str,
    *,
    bucket: str,
    per_account: int = 8,
    per_ip: int = 80,
    window_sec: float = 60,
) -> None:
    """Limit by account first so a shared proxy IP cannot lock every shopper."""
    ident = (email or "").strip().lower()[:180]
    if ident:
        rate_limiter.check(f"{bucket}:acct:{ident}", limit=per_account, window_sec=window_sec)
    rate_limit(request, f"{bucket}_ip", limit=per_ip, window_sec=window_sec)


# --- Login lockout ---
class LoginLockout:
    def __init__(self, *, max_failures: int = 5, lock_sec: float = 900) -> None:
        self.max_failures = max_failures
        self.lock_sec = lock_sec
        self._failures: dict[str, list[float]] = defaultdict(list)
        self._lock = Lock()

    def _prune(self, key: str, now: float) -> None:
        self._failures[key] = [t for t in self._failures[key] if now - t < self.lock_sec]

    def assert_allowed(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._prune(key, now)
            if len(self._failures[key]) >= self.max_failures:
                raise HTTPException(
                    status_code=429,
                    detail="Account temporarily locked after too many failed attempts. Try again later.",
                )

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._prune(key, now)
            self._failures[key].append(now)

    def clear(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


login_lockout = LoginLockout()


# --- Safe client errors ---
def safe_http_error(
    status: int,
    public_detail: str,
    exc: Optional[BaseException] = None,
    *,
    log_msg: str = "",
) -> HTTPException:
    if exc is not None:
        logger.exception("%s: %s", log_msg or public_detail, exc)
    elif log_msg:
        logger.error("%s", log_msg)
    return HTTPException(status_code=status, detail=public_detail)


# --- Honeypot (bots fill hidden fields) ---
def reject_honeypot(value: Optional[str]) -> None:
    if value and str(value).strip():
        raise HTTPException(status_code=400, detail="Invalid request")


# --- Security headers middleware ---
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(self), geolocation=()",
        )
        # HSTS only meaningful over HTTPS; harmless on HTTP clients that ignore it
        if os.environ.get("ENABLE_HSTS", "1") == "1":
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )
        # API responses: tight CSP (JSON-first app)
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        )
        # Hide framework fingerprinting
        if "server" in response.headers:
            del response.headers["server"]
        return response


def production_mode() -> bool:
    return os.environ.get("ENVIRONMENT", os.environ.get("ENV", "development")).lower() in {
        "production",
        "prod",
    }


GENERIC_AUTH_FAILURE = "Incorrect email or password"
CLERK_BOOTSTRAP_CLOSED_DETAIL = (
    "Create the account from the sign-up screen. If you already have an account, use Forgot password."
)


def credentials_match(provided: str, expected: str) -> bool:
    """Compare secrets without stopping at the first differing byte."""
    left = (provided or "").encode("utf-8")
    right = (expected or "").encode("utf-8")
    if len(left) != len(right):
        hmac.compare_digest(left, left)
        return False
    return hmac.compare_digest(left, right)


# Shared login lockout. Cache keys stay under samphone:webapi: / samphone:myapi:.
# JWT revocation stays under samphone:authrevoke:. This prefix is separate so both
# APIs and every worker share one counter without colliding with catalog cache.
_DEFAULT_LOCK_PREFIX = "samphone:authlock:"
_LOCK_MAX = 5
_LOCK_TTL = 900
_SPRAY_MAX = 20
_CREATE_MAX = 20
_CREATE_TTL = 3600
_LOCK_DETAIL = "Account temporarily locked after too many failed attempts. Try again later."
_SPRAY_DETAIL = "Too many requests. Please try again later."
_LOCK_UNAVAILABLE = "Authentication service temporarily unavailable"

_INCR_LUA = """
local n = redis.call('INCR', KEYS[1])
local ttl = redis.call('TTL', KEYS[1])
if n == 1 or ttl < 0 then
  redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
end
return n
"""

_SPRAY_LUA = """
local member = ARGV[2]
local cap = tonumber(ARGV[1])
if redis.call('SISMEMBER', KEYS[1], member) == 1 then
  return 1
end
if redis.call('SCARD', KEYS[1]) >= cap then
  return -1
end
redis.call('SADD', KEYS[1], member)
if redis.call('TTL', KEYS[1]) < 0 then
  redis.call('EXPIRE', KEYS[1], tonumber(ARGV[3]))
end
return 1
"""

_lock_client = None
_lock_client_key = ""
_spray_slots: dict[str, set[str]] = {}
_spray_guard = Lock()


def normalize_login_identity(value: str) -> str:
    """One identity for Admin@X, admin@x, and copies that differ only by spaces."""
    text = unicodedata.normalize("NFKC", value or "")
    return "".join(text.strip().lower().split())[:180]


def lockout_prefix() -> str:
    raw = (os.environ.get("AUTH_LOCK_REDIS_PREFIX") or _DEFAULT_LOCK_PREFIX).strip()
    if not raw:
        raw = _DEFAULT_LOCK_PREFIX
    return raw if raw.endswith(":") else f"{raw}:"


def shared_lockout_required() -> bool:
    return (os.environ.get("REDIS_ENABLED") or "").strip().lower() in {"1", "true", "yes", "on"}


def lockout_backend() -> str:
    """process = Redis is off. redis = shared client is up. unavailable = Redis is required and down.

    A down client is never reported as redis, and callers do not switch to the in-process counter.
    """
    if not shared_lockout_required():
        return "process"
    try:
        client = _lock_redis()
    except HTTPException:
        return "unavailable"
    if client is None:
        return "process"
    return "redis"


def _lock_limits() -> tuple[int, int]:
    try:
        max_failures = int(os.environ.get("AUTH_LOCK_MAX") or _LOCK_MAX)
        ttl = int(os.environ.get("AUTH_LOCK_TTL_SEC") or _LOCK_TTL)
    except ValueError:
        max_failures, ttl = _LOCK_MAX, _LOCK_TTL
    return max(1, max_failures), max(1, ttl)


def _create_limits() -> tuple[int, int]:
    try:
        maximum = int(os.environ.get("AUTH_CREATE_MAX") or _CREATE_MAX)
        ttl = int(os.environ.get("AUTH_CREATE_TTL_SEC") or _CREATE_TTL)
    except ValueError:
        maximum, ttl = _CREATE_MAX, _CREATE_TTL
    return max(1, maximum), max(1, ttl)


def _subject(kind: str, identity: str) -> str:
    raw = f"{kind}:{normalize_login_identity(identity)}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _lock_redis_url() -> str:
    url = (os.environ.get("REDIS_URL") or "").strip()
    if url:
        return url
    host = (os.environ.get("REDIS_HOST") or "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.environ.get("REDIS_PORT") or "6379")
    db = int(os.environ.get("REDIS_DB") or "0")
    password = (os.environ.get("REDIS_PASSWORD") or "").strip()
    if password:
        return f"redis://:{password}@{host}:{port}/{db}"
    return f"redis://{host}:{port}/{db}"


def _close_lock_client() -> None:
    global _lock_client, _lock_client_key
    client = _lock_client
    _lock_client = None
    _lock_client_key = ""
    if client is not None:
        try:
            client.close()
        except Exception:
            pass


def reset_shared_lockout_for_tests() -> None:
    """Drop the cached client and the in-process counters. Tests only."""
    _close_lock_client()
    with login_lockout._lock:
        login_lockout._failures.clear()
    with _spray_guard:
        _spray_slots.clear()


def _lock_unavailable() -> None:
    raise HTTPException(status_code=503, detail=_LOCK_UNAVAILABLE)


def _lock_redis():
    """Shared client, or None when Redis is not enabled.

    When Redis is enabled and cannot be used, raise 503. Do not consult the
    in-process counter and describe that result as shared lockout.
    """
    global _lock_client, _lock_client_key
    if not shared_lockout_required():
        return None
    url = _lock_redis_url()
    if _lock_client is not None and _lock_client_key == url:
        return _lock_client
    _close_lock_client()
    try:
        import redis as redis_sync

        timeout = float(os.environ.get("REDIS_SOCKET_TIMEOUT") or "1.5")
        client = redis_sync.Redis.from_url(
            url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=timeout,
            socket_timeout=timeout,
        )
        client.ping()
        _lock_client = client
        _lock_client_key = url
        return client
    except Exception as exc:
        logger.warning("security_event=auth_lock_redis_unavailable err=%s", type(exc).__name__)
        _lock_unavailable()
        return None


def _pad_locked_compare() -> None:
    credentials_match("locked-account", "locked-account")


def _memory_assert(kind: str, identity: str) -> None:
    max_failures, _ttl = _lock_limits()
    previous = login_lockout.max_failures
    login_lockout.max_failures = max_failures
    try:
        login_lockout.assert_allowed(f"{kind}:{_subject(kind, identity)}")
    finally:
        login_lockout.max_failures = previous


def _memory_record(kind: str, identity: str) -> None:
    login_lockout.record_failure(f"{kind}:{_subject(kind, identity)}")


def _reject_spray(ip: str, member: str) -> None:
    """One source may not lock a new identity after it has already touched the cap."""
    if not ip:
        return
    cap = _SPRAY_MAX
    try:
        cap = max(1, int(os.environ.get("AUTH_LOCK_SPRAY_MAX") or _SPRAY_MAX))
    except ValueError:
        cap = _SPRAY_MAX
    _ttl_unused_max, ttl = _lock_limits()
    client = _lock_redis()
    if client is None:
        with _spray_guard:
            slots = _spray_slots.setdefault(ip, set())
            if member in slots:
                return
            if len(slots) >= cap:
                raise HTTPException(status_code=429, detail=_SPRAY_DETAIL)
            slots.add(member)
        return
    key = f"{lockout_prefix()}spray:{_subject('ip', ip)}"
    try:
        result = int(client.eval(_SPRAY_LUA, 1, key, str(cap), member, str(ttl)))
    except Exception as exc:
        logger.warning("security_event=auth_lock_spray_failed err=%s", type(exc).__name__)
        _close_lock_client()
        _lock_unavailable()
        return
    if result < 0:
        raise HTTPException(status_code=429, detail=_SPRAY_DETAIL)


def _incr_kind(kind: str, identity: str) -> int:
    _max_failures, ttl = _lock_limits()
    client = _lock_redis()
    if client is None:
        _memory_record(kind, identity)
        return 0
    key = f"{lockout_prefix()}{kind}:{_subject(kind, identity)}"
    try:
        return int(client.eval(_INCR_LUA, 1, key, str(ttl)))
    except Exception as exc:
        logger.warning("security_event=auth_lock_write_failed err=%s", type(exc).__name__)
        _close_lock_client()
        _lock_unavailable()
        return 0


def assert_login_lockout(identity: str) -> None:
    _assert_kind("login", identity)


def record_login_failure(identity: str, ip: str = "") -> None:
    _reject_spray(ip, _subject("login", identity))
    _incr_kind("login", identity)


def clear_login_lockout(identity: str) -> None:
    """Clear only after the password or equivalent proof has succeeded."""
    _clear_kind("login", identity)


def _assert_kind(kind: str, identity: str) -> None:
    max_failures, _ttl = _lock_limits()
    client = _lock_redis()
    if client is None:
        _memory_assert(kind, identity)
        return
    key = f"{lockout_prefix()}{kind}:{_subject(kind, identity)}"
    try:
        count = int(client.get(key) or 0)
    except Exception as exc:
        logger.warning("security_event=auth_lock_read_failed err=%s", type(exc).__name__)
        _close_lock_client()
        _lock_unavailable()
        return
    if count >= max_failures:
        _pad_locked_compare()
        raise HTTPException(status_code=429, detail=_LOCK_DETAIL)


def _clear_kind(kind: str, identity: str) -> None:
    client = _lock_redis()
    if client is None:
        login_lockout.clear(f"{kind}:{_subject(kind, identity)}")
        return
    key = f"{lockout_prefix()}{kind}:{_subject(kind, identity)}"
    try:
        client.delete(key)
    except Exception as exc:
        logger.warning("security_event=auth_lock_clear_failed err=%s", type(exc).__name__)
        _close_lock_client()
        _lock_unavailable()


def assert_admin_lockout(email: str) -> None:
    """Reject a locked admin inbox. Does not clear earlier failures."""
    _assert_kind("admin_login", email)
    _assert_kind("login", email)


def record_admin_failure(email: str, ip: str = "") -> None:
    _reject_spray(ip, _subject("admin", email))
    _incr_kind("admin_login", email)
    _incr_kind("login", email)


def clear_admin_lockout(email: str) -> None:
    _clear_kind("admin_login", email)
    _clear_kind("login", email)


def reserve_account_create(ip: str) -> None:
    """Bound new account inserts per source. Changing the email does not reset this."""
    maximum, ttl = _create_limits()
    source = normalize_login_identity(ip or "") or "unknown"
    client = _lock_redis()
    if client is None:
        key = f"create:{_subject('create', source)}"
        with login_lockout._lock:
            login_lockout._failures[key].append(time.monotonic())
            if len(login_lockout._failures[key]) > maximum:
                raise HTTPException(status_code=429, detail=_SPRAY_DETAIL)
        return
    key = f"{lockout_prefix()}create:{_subject('create', source)}"
    try:
        count = int(client.eval(_INCR_LUA, 1, key, str(ttl)))
    except Exception as exc:
        logger.warning("security_event=auth_create_cap_failed err=%s", type(exc).__name__)
        _close_lock_client()
        _lock_unavailable()
        return
    if count > maximum:
        raise HTTPException(status_code=429, detail=_SPRAY_DETAIL)


def guest_allowlist_match(
    *,
    verified_email: str,
    verified_phone: str = "",
    body_phone: str = "",
) -> Optional[dict]:
    """Match the temporary phone-shopper list from verified Clerk data only.

    Stage 2B: never consult caller-supplied ``body_phone`` / body email. A synthetic
    phone-placeholder Clerk user may match via verified Clerk phone only.
    ``body_phone`` is accepted for call-site compatibility and ignored.
    """
    from wholesale import match_temporary_clerk_b2c

    _ = body_phone  # intentionally unused — must not select allowlist rows
    return match_temporary_clerk_b2c(
        email=verified_email or "",
        phone=verified_phone or "",
    )


def admin_password_ok(email: str, password: str, admin_email: str, admin_password: str) -> bool:
    """True only when both the inbox and the password match. The password is always compared."""
    if not (admin_password or "").strip():
        return False
    email_ok = (email or "").strip().lower() == (admin_email or "").strip().lower()
    password_ok = credentials_match(password or "", admin_password or "")
    return email_ok and password_ok


def reject_public_clerk_bootstrap(email: str, password: str) -> None:
    """
    Public bootstrap must not create a Clerk user or set a password.

    Registration stays on the Clerk sign-up SDK and POST /auth/register.
    Password recovery stays on Clerk's reset-password flow, which does not call this route.
    """
    email_ok = "@" in (email or "").strip()
    password_ok = len((password or "").strip()) >= 8
    if not email_ok or not password_ok:
        raise HTTPException(
            status_code=400,
            detail="Valid email and a password of at least 8 characters are required",
        )
    raise HTTPException(status_code=403, detail=CLERK_BOOTSTRAP_CLOSED_DETAIL)


# --- JWT revocation (jti + user-wide cutover) ---
# Shared across myapi + webapi. Independent of catalog cache namespaces
# (samphone:myapi: / samphone:webapi:). Do not point revoke keys at cache prefix.
_revoked_jtis: dict[str, float] = {}
_user_revoke_after: dict[str, float] = {}
_jwt_lock = Lock()
_DEFAULT_TOKEN_TTL_SEC = 60 * 60 * 24 * 7
_DEFAULT_JWT_REVOKE_PREFIX = "samphone:authrevoke:"
_AUTH_UNAVAILABLE_DETAIL = "Authentication service temporarily unavailable"


def jwt_revoke_key_prefix() -> str:
    """Explicit shared Redis prefix for JWT revocation (both APIs must match)."""
    raw = (os.environ.get("JWT_REVOKE_REDIS_PREFIX") or _DEFAULT_JWT_REVOKE_PREFIX).strip()
    if not raw:
        raw = _DEFAULT_JWT_REVOKE_PREFIX
    return raw if raw.endswith(":") else f"{raw}:"


def jwt_revoke_allow_memory() -> bool:
    """Process-local revocation when Redis is absent (local/dev/tests only).

    Staging/production default fail-closed unless JWT_REVOKE_ALLOW_MEMORY=1.
    """
    raw = (os.environ.get("JWT_REVOKE_ALLOW_MEMORY") or "").strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    require = (os.environ.get("JWT_REVOKE_REQUIRE_REDIS") or "").strip().lower()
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


def _auth_service_unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail=_AUTH_UNAVAILABLE_DETAIL)


def _revoke_redis_client():
    """Sync Redis client for revocation only. None if Redis cannot be used."""
    try:
        import redis_cache

        return redis_cache.sync_client()
    except Exception:
        return None


def _revoke_redis_get(logical_key: str) -> tuple[bool, Optional[str]]:
    """Return (ok, value). ok=False means Redis unavailable / transport error."""
    try:
        client = _revoke_redis_client()
        if client is None:
            if jwt_revoke_allow_memory():
                return True, None
            return False, None
        raw = client.get(f"{jwt_revoke_key_prefix()}{logical_key}")
        if raw is None:
            return True, None
        return True, str(raw)
    except Exception as exc:
        logger.warning("security_event=jwt_revoke_redis_get_failed err=%s", type(exc).__name__)
        if jwt_revoke_allow_memory():
            return True, None
        return False, None


def _revoke_redis_setex(logical_key: str, ttl: int, value: str) -> bool:
    """Persist a revocation key under the shared prefix. False if Redis unavailable."""
    try:
        client = _revoke_redis_client()
        if client is None:
            return False
        client.setex(f"{jwt_revoke_key_prefix()}{logical_key}", max(1, int(ttl)), value)
        return True
    except Exception as exc:
        logger.warning("security_event=jwt_revoke_redis_set_failed err=%s", type(exc).__name__)
        return False


def revoke_ttl_seconds_from_claims(
    payload: dict,
    *,
    now: float | None = None,
    clock_skew_sec: int = 5,
) -> int:
    """Redis revocation TTL from the JWT's actual ``exp`` (remaining lifetime).

    Does **not** use per-service ``ACCESS_TOKEN_EXPIRE_MINUTES``. If ``exp`` is
    missing or malformed, falls back to ``_DEFAULT_TOKEN_TTL_SEC`` (7 days) so a
    short-lived service cannot under-revoke a longer-lived peer token.
    """
    ts = time.time() if now is None else float(now)
    skew = max(0, int(clock_skew_sec))
    exp = payload.get("exp") if isinstance(payload, dict) else None
    if exp is not None:
        try:
            exp_ts = float(exp.timestamp()) if hasattr(exp, "timestamp") else float(exp)
            remaining = int(exp_ts - ts) + skew
            return remaining if remaining >= 1 else 1
        except Exception:
            logger.warning("security_event=jwt_revoke_ttl_bad_exp")
    return _DEFAULT_TOKEN_TTL_SEC


def min_user_revoke_ttl_seconds() -> int:
    """Minimum Redis TTL for user-wide session revocation.

    Prevents a short-lived API (e.g. 1-day ``ACCESS_TOKEN_EXPIRE_MINUTES``) from
    under-revoking longer JWTs issued by a peer that shares ``JWT_SECRET``.

    Resolution order:
    1. ``JWT_USER_REVOKE_MIN_TTL_SEC`` (explicit override; used in unit tests)
    2. ``max(_DEFAULT_TOKEN_TTL_SEC, JWT_MAX_ACCESS_TOKEN_EXPIRE_MINUTES*60,
       ACCESS_TOKEN_EXPIRE_MINUTES*60)``
    """
    override = (os.environ.get("JWT_USER_REVOKE_MIN_TTL_SEC") or "").strip()
    if override:
        try:
            return max(1, int(override))
        except ValueError:
            logger.warning("security_event=jwt_user_revoke_min_ttl_bad_override")
    candidates = [_DEFAULT_TOKEN_TTL_SEC]
    for key in ("JWT_MAX_ACCESS_TOKEN_EXPIRE_MINUTES", "ACCESS_TOKEN_EXPIRE_MINUTES"):
        raw = (os.environ.get(key) or "").strip()
        if not raw:
            continue
        try:
            candidates.append(max(1, int(raw)) * 60)
        except ValueError:
            logger.warning("security_event=jwt_user_revoke_min_ttl_bad_%s", key.lower())
    return max(candidates)


def resolve_user_revoke_ttl_seconds(ttl_sec: float | None = None) -> int:
    """Effective user-revocation Redis TTL (never below ``min_user_revoke_ttl_seconds``)."""
    floor = min_user_revoke_ttl_seconds()
    if ttl_sec is None:
        return floor
    return max(1, int(ttl_sec), floor)


def revoke_jti(jti: str, *, ttl_sec: float | None = None) -> None:
    """Invalidate a single app JWT until natural expiry (Redis is source of truth)."""
    token = (jti or "").strip()
    if not token:
        return
    ttl = max(1, int(ttl_sec if ttl_sec is not None else _DEFAULT_TOKEN_TTL_SEC))
    expires = time.time() + ttl
    with _jwt_lock:
        _revoked_jtis[token] = expires
        if len(_revoked_jtis) > 5000:
            now = time.time()
            for k in [k for k, exp in _revoked_jtis.items() if exp <= now]:
                _revoked_jtis.pop(k, None)
    if not _revoke_redis_setex(f"jwt:rev:{token}", ttl, "1"):
        if jwt_revoke_allow_memory():
            logger.warning("security_event=jwt_revoke_jti_memory_only")
        else:
            logger.error("security_event=jwt_revoke_jti_redis_unavailable")
            raise _auth_service_unavailable()
    logger.info("security_event=jwt_revoked_jti")


def revoke_user_sessions(email: str, *, ttl_sec: float | None = None) -> None:
    """Invalidate all app JWTs for an email issued at or before now.

    Redis TTL is floored by ``min_user_revoke_ttl_seconds`` so peer APIs with
    longer access tokens cannot regain validity after the Redis key expires.
    """
    key = (email or "").strip().lower()
    if not key:
        return
    now = time.time()
    ttl = resolve_user_revoke_ttl_seconds(ttl_sec)
    with _jwt_lock:
        _user_revoke_after[key] = now
    if not _revoke_redis_setex(f"jwt:userrev:{key}", ttl, str(int(now))):
        if jwt_revoke_allow_memory():
            logger.warning("security_event=jwt_revoke_user_memory_only")
        else:
            # Do not leave sticky process-local revoke after failed durable write —
            # password-reset rollback paths must not keep rejecting JWTs only on this worker.
            with _jwt_lock:
                _user_revoke_after.pop(key, None)
            logger.error("security_event=jwt_revoke_user_redis_unavailable")
            raise _auth_service_unavailable()
    logger.info("security_event=jwt_revoked_user ttl_sec=%s", ttl)


def _token_iat_unix(payload: dict) -> float:
    raw = payload.get("iat")
    if raw is None:
        return 0.0
    try:
        if hasattr(raw, "timestamp"):
            return float(raw.timestamp())
        return float(raw)
    except Exception:
        return 0.0


_remembered_clerk_sids: dict[str, str] = {}
_revoked_clerk_sids: dict[str, float] = {}


def _clear_memory_revocations_for_tests() -> None:
    """Test helper: drop process-local revoke state (Redis keys untouched)."""
    with _jwt_lock:
        _revoked_jtis.clear()
        _user_revoke_after.clear()
        _remembered_clerk_sids.clear()
        _revoked_clerk_sids.clear()


def remember_clerk_session(email: str, sid: str, *, ttl_sec: int | None = None) -> None:
    """Bind the latest Clerk session id to an app user (for logout invalidation)."""
    email_n = (email or "").strip().lower()
    sid_n = (sid or "").strip()
    if not email_n or not sid_n:
        return
    ttl = max(60, int(ttl_sec if ttl_sec is not None else _DEFAULT_TOKEN_TTL_SEC))
    with _jwt_lock:
        _remembered_clerk_sids[email_n] = sid_n
    _revoke_redis_setex(f"jwt:clerksidmap:{email_n}", ttl, sid_n)


def lookup_clerk_session(email: str) -> Optional[str]:
    email_n = (email or "").strip().lower()
    if not email_n:
        return None
    ok, raw = _revoke_redis_get(f"jwt:clerksidmap:{email_n}")
    if ok and raw:
        return str(raw).strip() or None
    with _jwt_lock:
        return _remembered_clerk_sids.get(email_n)


def revoke_clerk_session(sid: str, *, ttl_sec: int | None = None) -> None:
    """Mark a Clerk session id as unusable for clerk-sync → app JWT issuance.

    Does not call Clerk's API — the Clerk session cookie/JWT may still exist
    client-side until Clerk expires it. Samphone will refuse to mint a new app JWT.
    """
    sid_n = (sid or "").strip()
    if not sid_n:
        return
    ttl = max(60, int(ttl_sec if ttl_sec is not None else _DEFAULT_TOKEN_TTL_SEC))
    expires = time.time() + ttl
    with _jwt_lock:
        _revoked_clerk_sids[sid_n] = expires
    if not _revoke_redis_setex(f"jwt:clerksidrev:{sid_n}", ttl, "1"):
        if jwt_revoke_allow_memory():
            logger.warning("security_event=clerk_sid_revoke_memory_only")
        else:
            raise _auth_service_unavailable()
    logger.info("security_event=clerk_sid_revoked")


def assert_clerk_session_not_revoked(sid: str) -> None:
    sid_n = (sid or "").strip()
    if not sid_n:
        raise HTTPException(status_code=401, detail="Clerk session required")
    ok, hit = _revoke_redis_get(f"jwt:clerksidrev:{sid_n}")
    if not ok:
        raise _auth_service_unavailable()
    if hit:
        raise HTTPException(
            status_code=401,
            detail="Clerk session is no longer valid for Samphone. Sign in again.",
        )
    now = time.time()
    with _jwt_lock:
        exp = _revoked_clerk_sids.get(sid_n)
        if exp and exp > now:
            raise HTTPException(
                status_code=401,
                detail="Clerk session is no longer valid for Samphone. Sign in again.",
            )
        if exp and exp <= now:
            _revoked_clerk_sids.pop(sid_n, None)


def assert_token_not_revoked(payload: dict) -> None:
    """Raise 401 if revoked; 503 if revocation status cannot be verified via Redis."""
    jti = str(payload.get("jti") or "").strip()
    email = str(payload.get("sub") or "").strip().lower()
    iat = _token_iat_unix(payload)
    now = time.time()

    if jti:
        ok, redis_hit = _revoke_redis_get(f"jwt:rev:{jti}")
        if not ok:
            raise _auth_service_unavailable()
        if redis_hit:
            raise HTTPException(status_code=401, detail="Token revoked")
        with _jwt_lock:
            exp = _revoked_jtis.get(jti)
            if exp and exp > now:
                raise HTTPException(status_code=401, detail="Token revoked")
            if exp and exp <= now:
                _revoked_jtis.pop(jti, None)

    if email:
        ok, raw = _revoke_redis_get(f"jwt:userrev:{email}")
        if not ok:
            raise _auth_service_unavailable()
        cut: Optional[float] = None
        if raw is not None:
            try:
                cut = float(raw)
            except Exception:
                logger.warning("security_event=jwt_userrev_malformed")
                raise _auth_service_unavailable()
        if cut is None:
            with _jwt_lock:
                cut = _user_revoke_after.get(email)
        if cut is not None and iat <= float(cut):
            raise HTTPException(status_code=401, detail="Token revoked")


# --- Webhook idempotency ---
_webhook_seen: dict[str, float] = {}
_webhook_lock = Lock()


def mark_webhook_once(provider: str, event_id: str, *, ttl_sec: int = 7 * 24 * 3600) -> bool:
    eid = (event_id or "").strip()
    prov = (provider or "hook").strip().lower() or "hook"
    if not eid:
        return True
    key = f"wh:{prov}:{eid}"
    now = time.time()
    try:
        import redis_cache

        client = redis_cache.sync_client()
        if client is not None:
            rkey = f"{redis_cache.key_prefix()}{key}"
            ok = client.set(rkey, "1", nx=True, ex=max(1, int(ttl_sec)))
            return bool(ok)
    except Exception:
        pass
    with _webhook_lock:
        exp = _webhook_seen.get(key)
        if exp and exp > now:
            return False
        _webhook_seen[key] = now + max(1, int(ttl_sec))
        if len(_webhook_seen) > 8000:
            for k in [k for k, e in _webhook_seen.items() if e <= now]:
                _webhook_seen.pop(k, None)
        return True


# --- Upload magic-byte validation ---
def sniff_image_extension(data: bytes) -> Optional[str]:
    if not data or len(data) < 12:
        return None
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return ".gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def assert_safe_image_bytes(data: bytes, *, max_bytes: int = 8 * 1024 * 1024) -> str:
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > max_bytes:
        raise HTTPException(status_code=400, detail="Image too large (max 8MB)")
    head = data[:256].lstrip().lower()
    if head.startswith(b"<") or b"<svg" in head or b"<!doctype" in head:
        raise HTTPException(status_code=400, detail="Invalid image content")
    ext = sniff_image_extension(data)
    if not ext:
        raise HTTPException(status_code=400, detail="Unsupported or invalid image type")
    return ext


def log_security_event(event: str, **fields) -> None:
    parts = [f"security_event={event}"]
    for key, value in fields.items():
        if key.lower() in {"password", "token", "secret", "authorization", "jwt", "card"}:
            continue
        parts.append(f"{key}={value}")
    logger.warning(" ".join(parts))



def verify_woo_webhook_signature(payload: bytes, signature_header: str, secret: str) -> None:
    """Fail closed. A missing secret is 503. A bad or missing signature is 401."""
    key = (secret or "").strip()
    if not key:
        raise HTTPException(status_code=503, detail="WooCommerce webhook is not configured")
    expected = hmac.new(key.encode("utf-8"), payload or b"", hashlib.sha256).digest()
    raw = (signature_header or "").strip()
    try:
        got = base64.b64decode(raw, validate=False) if raw else b""
    except Exception:
        got = b""
    if len(got) != len(expected) or not hmac.compare_digest(expected, got):
        raise HTTPException(status_code=401, detail="Invalid WooCommerce webhook signature")
