"""Shared async Redis cache for Samphone FastAPI backends (website + mobile).

Phase 1: public catalog/homepage payloads only. Fail-open if Redis is down.
Never store auth tokens, orders, carts, payments, or private customer data here.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import time
from typing import Any, Optional

logger = logging.getLogger("redis_cache")

# Proposed TTLs from the Phase-1 inspection report (seconds).
TTL_HOME_RAILS = 180
TTL_FEATURED = 180
TTL_NEW_ARRIVALS = 180
TTL_BANNERS = 600
TTL_CATEGORIES = 900
TTL_BRANDS = 900
TTL_BRAND_MODELS = 900
TTL_PRODUCT_LIST = 120
TTL_PRODUCT_DETAIL = 120
TTL_RELATED = 180

_CLIENT = None  # redis.asyncio.Redis | None
_SYNC_CLIENT = None
_ENABLED = False
_NAMESPACE = "webapi"
_LAST_ERROR = ""
_LAST_PING_OK: Optional[bool] = None
_CONNECT_LOCK = asyncio.Lock()


def _env_bool(name: str, default: bool = False) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def redis_configured() -> bool:
    if not _env_bool("REDIS_ENABLED", False):
        return False
    if (os.environ.get("REDIS_URL") or "").strip():
        return True
    return bool((os.environ.get("REDIS_HOST") or "127.0.0.1").strip())


def set_namespace(name: str) -> None:
    """Service namespace segment: webapi | myapi."""
    global _NAMESPACE
    cleaned = (name or "webapi").strip().lower().replace(" ", "")
    _NAMESPACE = cleaned or "webapi"


def namespace() -> str:
    return _NAMESPACE


def _prefix() -> str:
    return f"samphone:{_NAMESPACE}:"


def _build_url() -> str:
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


def public_price_bucket(viewer: Optional[dict]) -> Optional[str]:
    """Return 'public' only when the response is guest-priced and safe to share.

    Wholesale / admin / per-user discount viewers must not share public keys.
    Returns None → skip Redis for this request.
    """
    if not viewer:
        return "public"
    role = str(viewer.get("role") or "").strip().lower()
    if role == "admin":
        return None
    status = str(
        viewer.get("wholesaleStatus") or viewer.get("wholesale_status") or ""
    ).strip().lower()
    if status == "approved":
        return None
    if viewer.get("_active_discounts"):
        return None
    # Pending B2B / personal accounts see public shelf prices.
    return "public"


def _hash_parts(*parts: Any) -> str:
    raw = "|".join("" if p is None else str(p) for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


async def connect() -> bool:
    """Establish the async Redis client. Safe to call multiple times."""
    global _CLIENT, _ENABLED, _LAST_ERROR, _LAST_PING_OK
    if not redis_configured():
        _ENABLED = False
        _LAST_PING_OK = False
        _LAST_ERROR = "REDIS_ENABLED is off or host unset"
        logger.info("Redis cache disabled (%s)", _LAST_ERROR)
        return False
    async with _CONNECT_LOCK:
        if _CLIENT is not None:
            return True
        try:
            import redis.asyncio as redis_async

            timeout = float(os.environ.get("REDIS_SOCKET_TIMEOUT", "1.5") or "1.5")
            client = redis_async.from_url(
                _build_url(),
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=timeout,
                socket_timeout=timeout,
                health_check_interval=30,
            )
            await asyncio.wait_for(client.ping(), timeout=timeout + 0.5)
            _CLIENT = client
            _ENABLED = True
            _LAST_PING_OK = True
            _LAST_ERROR = ""
            logger.info("Redis connected (namespace=%s)", _NAMESPACE)
            return True
        except Exception as exc:
            _CLIENT = None
            _ENABLED = False
            _LAST_PING_OK = False
            _LAST_ERROR = str(exc)[:240]
            logger.warning("Redis unavailable — continuing without it: %s", _LAST_ERROR)
            return False


def _sync_client():
    """Lazy sync client for invalidation from sync/thread contexts."""
    global _SYNC_CLIENT
    if not redis_configured():
        return None
    if _SYNC_CLIENT is not None:
        return _SYNC_CLIENT
    try:
        import redis as redis_sync

        timeout = float(os.environ.get("REDIS_SOCKET_TIMEOUT", "1.5") or "1.5")
        _SYNC_CLIENT = redis_sync.from_url(
            _build_url(),
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=timeout,
            socket_timeout=timeout,
        )
        _SYNC_CLIENT.ping()
        return _SYNC_CLIENT
    except Exception as exc:
        _SYNC_CLIENT = None
        logger.warning("Redis sync client failed: %s", exc)
        return None


async def close() -> None:
    global _CLIENT, _SYNC_CLIENT, _ENABLED
    client = _CLIENT
    _CLIENT = None
    _ENABLED = False
    if client is not None:
        try:
            await client.aclose()
        except Exception:
            try:
                await client.close()
            except Exception:
                pass
    if _SYNC_CLIENT is not None:
        try:
            _SYNC_CLIENT.close()
        except Exception:
            pass
        _SYNC_CLIENT = None


async def ping() -> bool:
    global _LAST_PING_OK, _LAST_ERROR
    if not redis_configured():
        _LAST_PING_OK = False
        return False
    if _CLIENT is None:
        ok = await connect()
        return ok
    try:
        await asyncio.wait_for(_CLIENT.ping(), timeout=1.5)
        _LAST_PING_OK = True
        _LAST_ERROR = ""
        return True
    except Exception as exc:
        _LAST_PING_OK = False
        _LAST_ERROR = str(exc)[:240]
        return False


def health() -> dict[str, Any]:
    return {
        "configured": redis_configured(),
        "enabled": _ENABLED,
        "namespace": _NAMESPACE,
        "ok": bool(_LAST_PING_OK),
        "error": _LAST_ERROR or None,
    }


def sync_client():
    """Public sync Redis client for security helpers (may be None)."""
    return _sync_client()


def key_prefix() -> str:
    return _prefix()


def rate_limit_hit(bucket: str, *, limit: int, window_sec: float) -> Optional[bool]:
    """Shared Redis counter for rate limits across uvicorn workers.

    Returns:
      True  — under limit (counted)
      False — over limit
      None  — Redis unavailable (caller should fall back to memory)
    """
    client = _sync_client()
    if client is None:
        return None
    key = f"{_prefix()}rl:{bucket}"
    try:
        pipe = client.pipeline()
        pipe.incr(key)
        pipe.ttl(key)
        count, ttl = pipe.execute()
        count = int(count or 0)
        ttl = int(ttl or -1)
        if count == 1 or ttl < 0:
            client.expire(key, max(1, int(window_sec)))
        return count <= int(limit)
    except Exception as exc:
        logger.warning("Redis rate_limit_hit failed: %s", exc)
        return None


async def _gen() -> int:
    if _CLIENT is None:
        return 0
    key = f"{_prefix()}catalog:gen"
    try:
        val = await _CLIENT.get(key)
        return int(val or 0)
    except Exception:
        return 0


def _gen_sync() -> int:
    client = _sync_client()
    if client is None:
        return 0
    try:
        val = client.get(f"{_prefix()}catalog:gen")
        return int(val or 0)
    except Exception:
        return 0


async def bump_catalog_generation() -> int:
    """Invalidate all catalog keys for this namespace by bumping the generation."""
    if _CLIENT is None:
        await connect()
    if _CLIENT is None:
        # Try sync path so admin edits still bust cache when event loop client is cold.
        return bump_catalog_generation_sync()
    try:
        return int(await _CLIENT.incr(f"{_prefix()}catalog:gen"))
    except Exception as exc:
        logger.warning("Redis catalog bump failed: %s", exc)
        return bump_catalog_generation_sync()


def bump_catalog_generation_sync() -> int:
    client = _sync_client()
    if client is None:
        return 0
    try:
        return int(client.incr(f"{_prefix()}catalog:gen"))
    except Exception as exc:
        logger.warning("Redis sync catalog bump failed: %s", exc)
        return 0


async def _full_key(kind: str, *parts: Any) -> str:
    gen = await _gen()
    return f"{_prefix()}c:{gen}:{kind}:" + ":".join("" if p is None else str(p) for p in parts)


async def get_json(kind: str, *parts: Any) -> tuple[Optional[Any], str]:
    """Return (payload_or_None, hit|miss|skip|error)."""
    if not redis_configured():
        return None, "skip"
    if _CLIENT is None:
        await connect()
    if _CLIENT is None:
        return None, "error"
    key = await _full_key(kind, *parts)
    try:
        raw = await _CLIENT.get(key)
        if raw is None:
            return None, "miss"
        return json.loads(raw), "hit"
    except Exception as exc:
        logger.warning("Redis GET failed (%s): %s", kind, exc)
        return None, "error"


async def set_json(kind: str, payload: Any, ttl: int, *parts: Any) -> str:
    if not redis_configured() or payload is None:
        return "skip"
    if _CLIENT is None:
        await connect()
    if _CLIENT is None:
        return "error"
    key = await _full_key(kind, *parts)
    try:
        await _CLIENT.set(key, json.dumps(payload, ensure_ascii=False, default=str), ex=max(1, int(ttl)))
        return "set"
    except Exception as exc:
        logger.warning("Redis SET failed (%s): %s", kind, exc)
        return "error"


def cache_headers(status: str, *, public: bool = True) -> dict[str, str]:
    headers = {
        "X-Redis-Cache": status.upper(),
        "Vary": "Authorization",
    }
    if public and status == "hit":
        headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=120"
    elif public:
        headers.setdefault("Cache-Control", "public, max-age=60, stale-while-revalidate=120")
    else:
        headers["Cache-Control"] = "private, no-store"
    return headers


# ---- key helpers for routes ----

def products_list_key_parts(
    *,
    limit: int,
    offset: int,
    q: str = "",
    category: str = "",
    brand: str = "",
    subcategory: str = "",
    model: str = "",
    model_wc_id: Any = "",
    leaf_category: str = "",
    category_group: str = "",
    best_seller: Any = None,
    new_arrival: Any = None,
    min_price: Any = None,
    max_price: Any = None,
    sort: str = "",
) -> tuple[str, ...]:
    digest = _hash_parts(
        limit,
        offset,
        (q or "").strip().lower(),
        category,
        brand,
        subcategory,
        model,
        model_wc_id,
        leaf_category,
        category_group,
        best_seller,
        new_arrival,
        min_price,
        max_price,
        sort,
    )
    return ("public", digest)


def log_cache(event: str, kind: str, *, ms: Optional[int] = None, extra: str = "") -> None:
    if ms is None:
        logger.info("redis_cache %s kind=%s ns=%s %s", event, kind, _NAMESPACE, extra)
    else:
        logger.info("redis_cache %s kind=%s ns=%s ms=%s %s", event, kind, _NAMESPACE, ms, extra)


class timed:
    """Simple perf helper for route wrappers."""

    def __init__(self) -> None:
        self.t0 = time.perf_counter()

    def ms(self) -> int:
        return int((time.perf_counter() - self.t0) * 1000)


async def get_or_set_public(
    viewer: Optional[dict],
    kind: str,
    ttl: int,
    parts: tuple[Any, ...],
    factory,
) -> tuple[Any, str]:
    """Cache only public-priced responses. `factory` may be sync or async callable."""
    if public_price_bucket(viewer) != "public":
        data = factory()
        if asyncio.iscoroutine(data):
            data = await data
        return data, "skip"

    clock = timed()
    cached, status = await get_json(kind, *parts)
    if cached is not None:
        log_cache("HIT", kind, ms=clock.ms())
        return cached, "hit"

    data = factory()
    if asyncio.iscoroutine(data):
        data = await data
    write_status = await set_json(kind, data, ttl, *parts)
    log_cache("MISS", kind, ms=clock.ms(), extra=f"write={write_status}")
    return data, "miss" if status != "error" else status
