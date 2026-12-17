"""
Samphone.eu resilience for the samphone.pt product source.

Protects EU against PT outages without changing or disabling PT:
- Short connect/read timeouts for LIVE_MYSQL and Woo REST
- Bounded retries with exponential backoff + jitter
- Circuit breaker so request paths do not hammer a failing source
- Sync health + stale-if-error helpers
- Explicit checkout policy when live inventory/price cannot be confirmed

Catalog reads already use the local MySQL clone (USE_CATALOG_MYSQL).
Redis remains an optional cache only — never the durable fallback.
"""
from __future__ import annotations

import logging
import os
import random
import threading
import time
from typing import Any, Callable, Optional, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

_STATE_LOCK = threading.RLock()

# Circuit: closed → open after N failures; half-open after open_sec; success → closed.
_circuit_state = "closed"  # closed | open | half_open
_failure_count = 0
_opened_at = 0.0
_half_open_probes = 0
_last_failure_at = 0.0
_last_success_at = 0.0
_last_error = ""
_last_sync_ok_at = 0.0
_last_sync_result: dict[str, Any] = {}


class CircuitOpenError(RuntimeError):
    """Raised when the PT source circuit is open (fail fast)."""


def _env_int(name: str, default: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def mysql_timeouts() -> dict[str, int]:
    """Short defaults so PT outages fail fast instead of blocking workers."""
    return {
        "connect_timeout": max(1, _env_int("LIVE_MYSQL_CONNECT_TIMEOUT", 5)),
        "read_timeout": max(1, _env_int("LIVE_MYSQL_READ_TIMEOUT", 30)),
        "write_timeout": max(1, _env_int("LIVE_MYSQL_WRITE_TIMEOUT", 15)),
    }


def rest_timeout_sec() -> float:
    return max(1.0, _env_float("PT_REST_TIMEOUT_SEC", 8.0))


def retry_settings() -> dict[str, float | int]:
    return {
        "max_attempts": max(1, _env_int("PT_RETRY_MAX", 2) + 1),  # first try + retries
        "base_sec": max(0.05, _env_float("PT_RETRY_BASE_SEC", 0.25)),
        "max_sec": max(0.1, _env_float("PT_RETRY_MAX_SEC", 2.0)),
    }


def circuit_settings() -> dict[str, float | int]:
    return {
        "failure_threshold": max(1, _env_int("PT_CIRCUIT_FAILURE_THRESHOLD", 3)),
        "open_sec": max(5.0, _env_float("PT_CIRCUIT_OPEN_SEC", 60.0)),
        "half_open_max": max(1, _env_int("PT_CIRCUIT_HALF_OPEN_MAX", 1)),
    }


def reset_for_tests() -> None:
    """Clear breaker + sync health (unit tests only)."""
    global _circuit_state, _failure_count, _opened_at, _half_open_probes
    global _last_failure_at, _last_success_at, _last_error
    global _last_sync_ok_at, _last_sync_result
    with _STATE_LOCK:
        _circuit_state = "closed"
        _failure_count = 0
        _opened_at = 0.0
        _half_open_probes = 0
        _last_failure_at = 0.0
        _last_success_at = 0.0
        _last_error = ""
        _last_sync_ok_at = 0.0
        _last_sync_result = {}


def _transition_to_open(err: str) -> None:
    global _circuit_state, _opened_at, _half_open_probes
    _circuit_state = "open"
    _opened_at = time.time()
    _half_open_probes = 0
    logger.warning(
        "PT source circuit OPEN after failures (err=%s). EU catalog continues from local MySQL clone.",
        (err or "")[:160],
    )


def allow_pt_call() -> bool:
    """Return True if a call to PT (LIVE_MYSQL / Woo REST) may proceed."""
    global _circuit_state, _half_open_probes
    cfg = circuit_settings()
    with _STATE_LOCK:
        if _circuit_state == "closed":
            return True
        if _circuit_state == "open":
            if time.time() - _opened_at >= float(cfg["open_sec"]):
                _circuit_state = "half_open"
                _half_open_probes = 0
                logger.info("PT source circuit HALF-OPEN — allowing probe")
            else:
                return False
        if _circuit_state == "half_open":
            if _half_open_probes >= int(cfg["half_open_max"]):
                return False
            _half_open_probes += 1
            return True
        return True


def record_pt_success() -> None:
    global _circuit_state, _failure_count, _half_open_probes, _last_success_at, _last_error
    with _STATE_LOCK:
        _circuit_state = "closed"
        _failure_count = 0
        _half_open_probes = 0
        _last_success_at = time.time()
        _last_error = ""


def record_pt_failure(exc: BaseException | str) -> None:
    global _failure_count, _last_failure_at, _last_error
    msg = str(exc) if not isinstance(exc, BaseException) else f"{type(exc).__name__}: {exc}"
    cfg = circuit_settings()
    with _STATE_LOCK:
        _failure_count += 1
        _last_failure_at = time.time()
        _last_error = msg[:300]
        if _circuit_state == "half_open":
            _transition_to_open(_last_error)
            return
        if _failure_count >= int(cfg["failure_threshold"]):
            _transition_to_open(_last_error)


def mark_sync_ok(result: Optional[dict[str, Any]] = None) -> None:
    global _last_sync_ok_at, _last_sync_result
    with _STATE_LOCK:
        _last_sync_ok_at = time.time()
        _last_sync_result = dict(result or {"ok": True})


def mark_sync_skipped(reason: str) -> dict[str, Any]:
    payload = {"ok": False, "skipped": True, "reason": reason, "stale_if_error": True}
    logger.info("PT catalog sync skipped: %s", reason)
    return payload


def is_retryable_error(exc: BaseException) -> bool:
    """Classify transport / transient errors suitable for bounded retry."""
    if isinstance(exc, CircuitOpenError):
        return False
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    needles = (
        "timeout",
        "timed out",
        "connection refused",
        "connection reset",
        "temporarily unavailable",
        "broken pipe",
        "server has gone away",
        "lost connection",
        "getaddrinfo",
        "name or service not known",
        "nodename nor servname",
        "network is unreachable",
        "ssl",
        "errno 61",
        "errno 111",
        "errno 110",
        "http 500",
        "http 502",
        "http 503",
        "http 504",
        "status code 500",
        "status code 502",
        "status code 503",
        "status code 504",
    )
    if any(n in msg for n in needles):
        return True
    if "operationalerror" in name or "interfaceerror" in name:
        return True
    return False


def call_with_retry(
    fn: Callable[[], T],
    *,
    label: str = "pt_call",
    max_attempts: Optional[int] = None,
) -> T:
    """
    Run fn with bounded retries + exponential backoff + jitter.
    Does not retry indefinitely; circuit failures are not retried.
    """
    settings = retry_settings()
    attempts = int(max_attempts or settings["max_attempts"])
    base = float(settings["base_sec"])
    cap = float(settings["max_sec"])
    last_exc: Optional[BaseException] = None
    for attempt in range(1, attempts + 1):
        if not allow_pt_call():
            raise CircuitOpenError("PT source circuit open — using local catalog fallback")
        try:
            result = fn()
            record_pt_success()
            return result
        except CircuitOpenError:
            raise
        except Exception as exc:
            last_exc = exc
            retryable = is_retryable_error(exc)
            record_pt_failure(exc)
            if not retryable or attempt >= attempts:
                logger.warning(
                    "%s failed (attempt %s/%s, retryable=%s): %s",
                    label,
                    attempt,
                    attempts,
                    retryable,
                    str(exc)[:200],
                )
                raise
            delay = min(cap, base * (2 ** (attempt - 1)))
            delay = delay * (0.5 + random.random())  # full-jitter-ish
            logger.info("%s retry in %.2fs after: %s", label, delay, str(exc)[:120])
            time.sleep(delay)
    assert last_exc is not None
    raise last_exc


def refuse_empty_meta_overwrite(product_ids: list[int], meta_rows: list) -> bool:
    """
    Return True if the caller must NOT delete/replace clone price meta.

    Empty meta for a non-empty product batch is treated as a failed/partial
    response — keep last good clone data (stale-if-error).
    """
    if product_ids and not meta_rows:
        logger.warning(
            "Refusing empty price-meta overwrite for %s products (stale-if-error)",
            len(product_ids),
        )
        return True
    return False


def refuse_empty_term_overwrite(product_ids: list[int], term_rows: list) -> bool:
    """Keep clone term_relationships when live returns no rows for a product batch."""
    if product_ids and not term_rows:
        logger.warning(
            "Refusing empty term_relationships overwrite for %s products (stale-if-error)",
            len(product_ids),
        )
        return True
    return False


def checkout_policy() -> dict[str, Any]:
    """
    Safe checkout policy when PT live validation is unavailable.

    CHECKOUT_WHEN_PT_UNAVAILABLE:
      - allow_clone_stale (default): price/stock from local MySQL clone;
        inventory is NOT confirmed live; order metadata must say so.
      - reject: block new checkouts until PT recovers (explicit safe policy).
    """
    mode = (os.environ.get("CHECKOUT_WHEN_PT_UNAVAILABLE") or "allow_clone_stale").strip().lower()
    if mode not in {"allow_clone_stale", "reject"}:
        mode = "allow_clone_stale"

    with _STATE_LOCK:
        state = _circuit_state
        last_sync = _last_sync_ok_at
        last_err = _last_error

    live_ok = state == "closed" and (
        last_sync > 0 or not (os.environ.get("LIVE_MYSQL_HOST") or "").strip()
    )
    # If LIVE_MYSQL is configured and circuit is open / half-open, treat as unconfirmed.
    live_configured = bool((os.environ.get("LIVE_MYSQL_HOST") or "").strip())
    inventory_confirmed = bool(live_configured and state == "closed")
    if not live_configured:
        # No PT sync configured — clone/memory is the only source (local/dev).
        inventory_confirmed = True
        price_source = "local"
    elif inventory_confirmed:
        price_source = "clone_synced"
    else:
        price_source = "clone_stale"

    allow = True
    reason = "ok"
    if live_configured and not inventory_confirmed and mode == "reject":
        allow = False
        reason = "pt_source_unavailable_checkout_rejected"

    return {
        "allow": allow,
        "mode": mode,
        "inventory_confirmed": inventory_confirmed,
        "price_source": price_source,
        "circuit_state": state,
        "live_ok": live_ok,
        "reason": reason,
        "last_error": (last_err[:160] if last_err and not allow else ""),
    }


def assert_checkout_allowed() -> dict[str, Any]:
    """Raise ValueError when configured policy blocks checkout during PT outage."""
    policy = checkout_policy()
    if not policy["allow"]:
        raise ValueError(
            "Checkout is temporarily unavailable while the product source cannot confirm "
            "live prices and stock. Please try again shortly."
        )
    return policy


def pt_source_status() -> dict[str, Any]:
    """Safe status for /health and ops — no secrets or customer data."""
    cfg = circuit_settings()
    timeouts = mysql_timeouts()
    policy = checkout_policy()
    with _STATE_LOCK:
        return {
            "circuit_state": _circuit_state,
            "failure_count": _failure_count,
            "failure_threshold": int(cfg["failure_threshold"]),
            "open_sec": float(cfg["open_sec"]),
            "last_success_at": _last_success_at or None,
            "last_failure_at": _last_failure_at or None,
            "last_sync_ok_at": _last_sync_ok_at or None,
            "last_error_class": (_last_error.split(":", 1)[0] if _last_error else ""),
            "mysql_connect_timeout": timeouts["connect_timeout"],
            "mysql_read_timeout": timeouts["read_timeout"],
            "rest_timeout_sec": rest_timeout_sec(),
            "checkout": {
                "mode": policy["mode"],
                "inventory_confirmed": policy["inventory_confirmed"],
                "price_source": policy["price_source"],
                "allow": policy["allow"],
            },
            "durable_fallback": "catalog_mysql",
            "redis_is_durable": False,
        }
