"""
Structured security event emission — foundation for Samphone Security Centre.

Never log passwords, tokens, cookies, OTPs, API keys, or payment secrets.
Events are sanitized and suitable for admin dashboards / SIEM shipping later.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
import uuid
from typing import Any, Optional

logger = logging.getLogger("samphone.security")

# Categories align with monitoring requirements in the launch mission.
CATEGORY_AUTH = "auth"
CATEGORY_MFA = "mfa"
CATEGORY_JWT = "jwt"
CATEGORY_CLERK = "clerk"
CATEGORY_REDIS = "redis"
CATEGORY_ADMIN = "admin"
CATEGORY_WEBHOOK = "webhook"
CATEGORY_RATE_LIMIT = "rate_limit"
CATEGORY_PAYMENT = "payment"
CATEGORY_SYSTEM = "system"

SEVERITY_INFO = "info"
SEVERITY_LOW = "low"
SEVERITY_MEDIUM = "medium"
SEVERITY_HIGH = "high"
SEVERITY_CRITICAL = "critical"

_SECRET_RE = re.compile(
    r"(?i)(password|passwd|secret|token|authorization|cookie|otp|api[_-]?key|bearer)\s*[:=]\s*\S+"
)


def _sanitize(value: Any, *, depth: int = 0) -> Any:
    if depth > 4:
        return "[truncated]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        cleaned = _SECRET_RE.sub(r"\1=[REDACTED]", value)
        if len(cleaned) > 500:
            return cleaned[:500] + "…"
        return cleaned
    if isinstance(value, dict):
        out = {}
        for k, v in list(value.items())[:40]:
            key = str(k)
            if re.search(r"(?i)password|secret|token|cookie|otp|authorization|api.?key", key):
                out[key] = "[REDACTED]"
            else:
                out[key] = _sanitize(v, depth=depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [_sanitize(v, depth=depth + 1) for v in list(value)[:40]]
    return str(value)[:200]


def new_correlation_id() -> str:
    return uuid.uuid4().hex[:16]


def emit_security_event(
    *,
    category: str,
    severity: str,
    reason: str,
    service: Optional[str] = None,
    action: Optional[str] = None,
    correlation_id: Optional[str] = None,
    source: Optional[dict[str, Any]] = None,
    details: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """
    Emit one structured security event to the security logger.

    Returns the event dict (sanitized) for tests / in-process collectors.
    """
    svc = (service or os.environ.get("SAMPHONE_SERVICE_NAME") or "webapi").strip() or "webapi"
    event = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "category": category,
        "severity": severity,
        "service": svc,
        "reason": _sanitize(reason),
        "action": _sanitize(action) if action else None,
        "correlation_id": correlation_id or new_correlation_id(),
        "source": _sanitize(source or {}),
        "details": _sanitize(details or {}),
    }
    # Drop null action for cleaner JSON lines
    if event["action"] is None:
        event.pop("action", None)
    try:
        logger.info("SEC_EVENT %s", json.dumps(event, separators=(",", ":"), default=str))
    except Exception:
        logger.info("SEC_EVENT category=%s severity=%s reason=%s", category, severity, reason)
    return event
