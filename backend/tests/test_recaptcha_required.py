"""CAPTCHA must fail closed when required but unconfigured."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest
from fastapi import HTTPException


@pytest.fixture()
def recaptcha(monkeypatch):
    import recaptcha as mod

    monkeypatch.delenv("RECAPTCHA_SECRET_KEY", raising=False)
    monkeypatch.delenv("RECAPTCHA_REQUIRED", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "development")
    return mod


@pytest.mark.asyncio
async def test_dev_skips_when_secret_missing(recaptcha, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    req = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), headers={})
    await recaptcha.verify_recaptcha(None, req, action="login")


@pytest.mark.asyncio
async def test_production_requires_secret(recaptcha, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    req = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), headers={})
    with pytest.raises(HTTPException) as exc:
        await recaptcha.verify_recaptcha(None, req, action="login")
    assert exc.value.status_code == 503


@pytest.mark.asyncio
async def test_explicit_required_flag(recaptcha, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("RECAPTCHA_REQUIRED", "1")
    req = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"), headers={})
    with pytest.raises(HTTPException) as exc:
        await recaptcha.verify_recaptcha("any-token", req, action="login")
    assert exc.value.status_code == 503


def test_enabled_only_when_secret_present(recaptcha, monkeypatch):
    assert recaptcha.enabled() is False
    monkeypatch.setenv("RECAPTCHA_SECRET_KEY", "test-secret")
    assert recaptcha.enabled() is True
