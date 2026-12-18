"""Security event emission — no secrets in payloads."""
from __future__ import annotations

from security_events import (
    CATEGORY_AUTH,
    SEVERITY_HIGH,
    emit_security_event,
)


def test_emit_redacts_secrets():
    event = emit_security_event(
        category=CATEGORY_AUTH,
        severity=SEVERITY_HIGH,
        reason="login_failed",
        service="webapi",
        action="reject",
        source={"ip": "203.0.113.10", "authorization": "Bearer abc.def"},
        details={"password": "hunter2", "email": "a@example.com", "note": "password=leak"},
    )
    assert event["category"] == CATEGORY_AUTH
    assert event["severity"] == SEVERITY_HIGH
    assert event["source"]["authorization"] == "[REDACTED]"
    assert event["details"]["password"] == "[REDACTED]"
    assert "hunter2" not in str(event)
    assert "[REDACTED]" in str(event["details"]["note"])


def test_emit_has_correlation_and_timestamp():
    event = emit_security_event(
        category=CATEGORY_AUTH,
        severity="info",
        reason="probe",
        correlation_id="abc123",
    )
    assert event["correlation_id"] == "abc123"
    assert event["ts"].endswith("Z")
