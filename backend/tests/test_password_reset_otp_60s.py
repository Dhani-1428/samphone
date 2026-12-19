"""Password-reset OTP: 60s expiry, single use, wrong/expired/reuse rejected."""
from __future__ import annotations

import os
import time

import pytest
from fastapi import HTTPException

os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("PASSWORD_RESET_ENABLED", "1")
os.environ.setdefault("PASSWORD_RESET_ALLOW_MEMORY", "1")
os.environ.setdefault("JWT_SECRET", "otp60-test-secret-please-change-32ch")

import password_reset as pwreset


class _BG:
    def add_task(self, fn, *args, **kwargs):
        pass


@pytest.fixture(autouse=True)
def _reset_store():
    pwreset.clear_for_tests()
    yield
    pwreset.clear_for_tests()


def test_ttl_is_exactly_60_seconds():
    assert pwreset.TTL_SEC == 60
    assert pwreset.MAX_ATTEMPTS == 5


def test_valid_otp_verifies_and_confirm_consumes():
    email = "otp60-ok@example.com"
    pwreset.issue_challenge(email, _BG(), force=True)
    code = pwreset.peek_test_code(email)
    assert code and len(code) == 6
    assert pwreset.verify_challenge(email, code) == email
    assert pwreset.verify_and_consume(email, code) == email
    with pytest.raises(HTTPException) as reused:
        pwreset.verify_and_consume(email, code)
    assert reused.value.status_code == 400


def test_wrong_otp_rejected():
    email = "otp60-wrong@example.com"
    pwreset.issue_challenge(email, _BG(), force=True)
    with pytest.raises(HTTPException) as exc:
        pwreset.verify_challenge(email, "000000")
    assert exc.value.status_code == 400


def test_otp_still_valid_before_60_seconds(monkeypatch):
    email = "otp60-59@example.com"
    issued = {"t": 1_000_000.0}
    monkeypatch.setattr(pwreset.time, "time", lambda: issued["t"])
    pwreset.issue_challenge(email, _BG(), force=True)
    code = pwreset.peek_test_code(email)
    issued["t"] = 1_000_000.0 + 59
    assert pwreset.verify_challenge(email, code) == email


def test_expired_otp_rejected(monkeypatch):
    email = "otp60-exp@example.com"
    issued = {"t": 1_000_000.0}
    monkeypatch.setattr(pwreset.time, "time", lambda: issued["t"])
    pwreset.issue_challenge(email, _BG(), force=True)
    code = pwreset.peek_test_code(email)
    issued["t"] = 1_000_000.0 + 60
    with pytest.raises(HTTPException) as exc:
        pwreset.verify_challenge(email, code)
    assert exc.value.status_code == 400
    with pytest.raises(HTTPException):
        pwreset.verify_and_consume(email, code)


def test_fifth_wrong_otp_locks_challenge():
    email = "otp60-tries@example.com"
    pwreset.issue_challenge(email, _BG(), force=True)
    code = pwreset.peek_test_code(email)
    for _ in range(4):
        with pytest.raises(HTTPException) as exc:
            pwreset.verify_challenge(email, "000000")
        assert exc.value.status_code == 400
    with pytest.raises(HTTPException) as locked:
        pwreset.verify_challenge(email, "000000")
    assert locked.value.status_code == 429
    with pytest.raises(HTTPException):
        pwreset.verify_challenge(email, code)


def test_resend_invalidates_previous_otp():
    email = "otp60-resend@example.com"
    pwreset.issue_challenge(email, _BG(), force=True)
    first = pwreset.peek_test_code(email)
    pwreset.issue_challenge(email, _BG(), force=True)
    second = pwreset.peek_test_code(email)
    assert first and second
    if first != second:
        with pytest.raises(HTTPException):
            pwreset.verify_challenge(email, first)
    assert pwreset.verify_challenge(email, second) == email


def test_otp_not_stored_plaintext():
    email = "otp60-hash@example.com"
    pwreset.issue_challenge(email, _BG(), force=True)
    code = pwreset.peek_test_code(email)
    row = pwreset._MEM_CHALLENGES[email]
    assert code not in str(row)
    assert "code_hash" in row
    assert abs(float(row["exp"]) - (time.time() + 60)) < 2
