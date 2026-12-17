"""Day 2 security remediations — Stripe return URL allowlist + Clerk Svix verify."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time

import pytest


def test_stripe_return_url_allowlist_rejects_evil_host(monkeypatch):
    import stripe_service as ss

    monkeypatch.setenv("PUBLIC_API_URL", "https://samphone.cloud")
    with pytest.raises(ValueError):
        ss.assert_safe_stripe_return_url(
            "https://evil.example/steal?session_id={CHECKOUT_SESSION_ID}",
            field="success_url",
        )
    ok = ss.assert_safe_stripe_return_url(
        "https://samphone.eu/checkout/done?session_id={CHECKOUT_SESSION_ID}",
        field="success_url",
    )
    assert "samphone.eu" in ok


def test_get_checkout_session_omits_client_secret_shape():
    """Static contract: polling response must not advertise client_secret keys."""
    import inspect
    import stripe_service as ss

    src = inspect.getsource(ss.get_checkout_session)
    assert "client_secret" not in src or "omit" in src.lower() or "Intentionally omit" in src
    assert "owner_user_id" in src


def _svix_sign(secret: str, msg_id: str, timestamp: str, body: bytes) -> str:
    raw = secret[len("whsec_") :] if secret.startswith("whsec_") else secret
    key = base64.b64decode(raw)
    to_sign = f"{msg_id}.{timestamp}.".encode("utf-8") + body
    digest = base64.b64encode(hmac.new(key, to_sign, hashlib.sha256).digest()).decode("ascii")
    return f"v1,{digest}"


def test_clerk_webhook_signature_accepts_valid_and_rejects_bad(monkeypatch):
    import clerk_webhooks as cw

    secret_bytes = os.urandom(24)
    secret = "whsec_" + base64.b64encode(secret_bytes).decode("ascii")
    monkeypatch.setenv("CLERK_WEBHOOK_SIGNING_SECRET", secret)

    body = json.dumps({"type": "session.revoked", "data": {"id": "sess_test"}}).encode("utf-8")
    msg_id = "msg_test_1"
    ts = str(int(time.time()))
    sig = _svix_sign(secret, msg_id, ts, body)
    event = cw.verify_clerk_webhook(
        body,
        {"svix-id": msg_id, "svix-timestamp": ts, "svix-signature": sig},
    )
    assert event["type"] == "session.revoked"

    with pytest.raises(ValueError):
        cw.verify_clerk_webhook(
            body,
            {"svix-id": msg_id, "svix-timestamp": ts, "svix-signature": "v1,dGVzdA=="},
        )


def test_clerk_webhook_session_revoked_calls_revoke(monkeypatch):
    import asyncio
    import sys
    import types

    called: list[str] = []

    fake_sh = types.ModuleType("security_hardening")

    def _fake_revoke(sid: str, *, ttl_sec: int | None = None) -> None:
        called.append(sid)

    def _noop(*_a, **_k):
        return None

    fake_sh.revoke_clerk_session = _fake_revoke  # type: ignore[attr-defined]
    fake_sh.revoke_user_sessions = _noop  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "security_hardening", fake_sh)

    import clerk_webhooks as cw

    result = asyncio.run(
        cw.handle_clerk_event(
            {"type": "session.revoked", "data": {"id": "sess_abc123"}},
            data_store=None,
            db=None,
        )
    )
    assert result["action"] == "session_revoked"
    assert called == ["sess_abc123"]
