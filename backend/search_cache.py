"""Short-lived Redis cache for anonymous public product search pages.

Only a viewer with no identity is eligible. Wholesale, admin, and any
signed-in customer bypass this cache, and a page that still contains
business-price fields is never stored or served.

Redis errors are ignored. Search falls back to the database.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
import unicodedata
from typing import Any, Callable, Optional

logger = logging.getLogger("search_cache")

SEARCH_CACHE_VERSION = "v1"
DEFAULT_TTL_SEC = 45
_SENSITIVE_KEYS = frozenset(
    {
        "wholesalePrice",
        "wholesaleDiscount",
        "minimumWholesaleQuantity",
        "dealerOnly",
        "dealerTier",
        "dealerOnlyOffers",
        "apiPrice",
        "stored_business_price",
        "stored_b2c_override",
        "stored_public_price",
        "b2b_price",
        "b2c_override",
    }
)
_SURFACE = re.compile(r"^[a-z0-9]{1,24}$")

_test_client: Any = None
_client: Any = None
_down_until = 0.0
_stats = {
    "hits": 0,
    "misses": 0,
    "stores": 0,
    "skipped_private": 0,
    "rejected_payload": 0,
    "redis_errors": 0,
    "bypassed": 0,
}
_stats_lock = threading.Lock()


def _bump(name: str) -> None:
    with _stats_lock:
        _stats[name] = int(_stats.get(name) or 0) + 1


def stats() -> dict[str, int]:
    with _stats_lock:
        return dict(_stats)


def reset_for_tests(client: Any = None, *, ttl: Optional[int] = None) -> None:
    global _test_client, _client, _down_until
    _test_client = client
    _client = None
    _down_until = 0.0
    if ttl is not None:
        os.environ["SEARCH_CACHE_TTL_SEC"] = str(ttl)
    with _stats_lock:
        for key in _stats:
            _stats[key] = 0


def ttl_sec() -> int:
    raw = (os.environ.get("SEARCH_CACHE_TTL_SEC") or "").strip()
    try:
        value = int(raw) if raw else DEFAULT_TTL_SEC
    except ValueError:
        value = DEFAULT_TTL_SEC
    return max(15, min(value, 120))


def normalize_search_text(value: str) -> str:
    text = unicodedata.normalize("NFKC", value or "")
    text = text.strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text[:160]


def anonymous_viewer(user: Optional[dict]) -> bool:
    """True only when there is no signed-in identity to personalize prices."""
    if not user:
        return True
    if not isinstance(user, dict):
        return False
    if user.get("id") or user.get("sub") or user.get("email"):
        return False
    if user.get("role"):
        return False
    if user.get("_active_discounts"):
        return False
    if user.get("isWholesale") or user.get("isWholesaleRole"):
        return False
    account = str(user.get("accountType") or user.get("account_type") or "").strip()
    if account:
        return False
    status = str(user.get("wholesaleStatus") or user.get("wholesale_status") or "").strip()
    if status:
        return False
    return True


def _enabled() -> bool:
    raw = (os.environ.get("REDIS_ENABLED") or "").strip().lower()
    if raw not in {"1", "true", "yes", "on"}:
        return False
    return True


def _client_or_none():
    global _client, _down_until
    if _test_client is not None:
        return _test_client
    if not _enabled():
        return None
    now = time.time()
    if now < _down_until:
        return None
    if _client is not None:
        return _client
    try:
        import redis

        url = (os.environ.get("REDIS_URL") or "").strip()
        timeout = float(os.environ.get("REDIS_SOCKET_TIMEOUT") or "1.5")
        if not url:
            host = (os.environ.get("REDIS_HOST") or "127.0.0.1").strip() or "127.0.0.1"
            port = int(os.environ.get("REDIS_PORT") or "6379")
            db = int(os.environ.get("REDIS_DB") or "0")
            password = (os.environ.get("REDIS_PASSWORD") or "").strip() or None
            url = f"redis://{host}:{port}/{db}"
            client = redis.Redis.from_url(
                url,
                password=password,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=timeout,
                socket_timeout=timeout,
            )
        else:
            client = redis.Redis.from_url(
                url,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=timeout,
                socket_timeout=timeout,
            )
        client.ping()
        _client = client
        return client
    except Exception as exc:
        _client = None
        _down_until = time.time() + 30
        _bump("redis_errors")
        logger.warning("search cache redis unavailable: %s", str(exc)[:180])
        return None


def cache_key(surface: str, parts: dict[str, Any]) -> str:
    cleaned = (surface or "").strip().lower()
    if not _SURFACE.fullmatch(cleaned):
        raise ValueError("unsafe cache surface")
    payload = json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return f"samphone:{cleaned}:search:{SEARCH_CACHE_VERSION}:anon:{digest}"


def page_is_public_safe(page: Any) -> bool:
    if not isinstance(page, dict):
        return False
    items = page.get("items")
    if not isinstance(items, list):
        return False
    for item in items:
        if not isinstance(item, dict):
            return False
        if _SENSITIVE_KEYS.intersection(item.keys()):
            return False
    return True


def _load_page(client, key: str) -> Optional[dict]:
    raw = client.get(key)
    if not raw:
        return None
    try:
        page = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not page_is_public_safe(page):
        _bump("rejected_payload")
        try:
            client.delete(key)
        except Exception:
            _bump("redis_errors")
        return None
    return page


def lookup_public_search(
    surface: str,
    user: Optional[dict],
    parts: dict[str, Any],
) -> tuple[Optional[str], Optional[dict]]:
    """Return (cache_key, page).

    page is set on a hit. cache_key is set on a miss that should be stored.
    Both are None when this viewer must not use the public cache, or Redis
    is off. Never raises.
    """
    if not anonymous_viewer(user):
        _bump("skipped_private")
        return None, None
    query = normalize_search_text(str(parts.get("q") or ""))
    if not query:
        return None, None
    if parts.get("preview"):
        return None, None
    try:
        key = cache_key(surface, {**parts, "q": query, "audience": "anon"})
    except ValueError:
        return None, None
    client = _client_or_none()
    if client is None:
        _bump("bypassed")
        return None, None
    try:
        hit = _load_page(client, key)
    except Exception:
        _bump("redis_errors")
        return None, None
    if hit is not None:
        _bump("hits")
        return key, hit
    lock = key + ":lock"
    try:
        claimed = client.set(lock, "1", nx=True, ex=8)
    except Exception:
        _bump("redis_errors")
        _bump("misses")
        return key, None
    if not claimed:
        for _ in range(8):
            time.sleep(0.03)
            try:
                hit = _load_page(client, key)
            except Exception:
                _bump("redis_errors")
                break
            if hit is not None:
                _bump("hits")
                return key, hit
    _bump("misses")
    return key, None


def remember_public(key: Optional[str], page: Any, *, ttl: Optional[int] = None) -> bool:
    if not key or ":search:v1:anon:" not in key:
        return False
    if not page_is_public_safe(page):
        _bump("rejected_payload")
        return False
    client = _client_or_none()
    if client is None:
        _bump("bypassed")
        return False
    try:
        body = json.dumps(page, separators=(",", ":"), default=str)
        client.set(key, body, ex=int(ttl or ttl_sec()))
        try:
            client.delete(key + ":lock")
        except Exception:
            _bump("redis_errors")
        _bump("stores")
        return True
    except Exception:
        _bump("redis_errors")
        return False


def load_public_search(
    surface: str,
    user: Optional[dict],
    parts: dict[str, Any],
    loader: Callable[[], dict],
) -> tuple[dict, str]:
    """Cache helper for tests and callers that can pass the whole loader."""
    key, hit = lookup_public_search(surface, user, parts)
    if hit is not None:
        return hit, "hit"
    page = loader()
    if key:
        remember_public(key, page)
    return page, "miss" if key else "bypass"


def invalidate_public_search(*, max_keys: int = 5000) -> int:
    """Drop anonymous public search pages after catalog commits.

    Uses SCAN so Redis workers share invalidation without a blocking FLUSH.
    Returns the number of keys deleted (best-effort; 0 when Redis is down).
    """
    client = _client_or_none()
    if client is None:
        return 0
    pattern = f"samphone:*:search:{SEARCH_CACHE_VERSION}:anon:*"
    deleted = 0
    try:
        cursor = 0
        while True:
            cursor, keys = client.scan(cursor=cursor, match=pattern, count=200)
            if keys:
                # Skip lock keys; delete page payloads only.
                page_keys = [k for k in keys if not str(k).endswith(":lock")]
                if page_keys:
                    deleted += int(client.delete(*page_keys))
            if cursor == 0 or deleted >= max_keys:
                break
    except Exception as exc:
        _bump("redis_errors")
        logger.warning("search cache invalidate failed: %s", str(exc)[:180])
        return deleted
    return deleted
