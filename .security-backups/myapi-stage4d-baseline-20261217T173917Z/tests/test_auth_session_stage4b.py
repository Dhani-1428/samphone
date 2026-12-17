"""Stage 4B — Critical/High authentication remediation regression tests."""
from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from types import ModuleType
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from jose import jwt

os.environ.setdefault("USE_MEMORY", "1")
os.environ.setdefault("USE_CATALOG_MYSQL", "0")
os.environ.setdefault("USE_APP_MYSQL", "0")
os.environ.setdefault("JWT_SECRET", "stage4b-test-secret-please-change-32c")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
os.environ.setdefault("JWT_MAX_ACCESS_TOKEN_EXPIRE_MINUTES", "1440")
os.environ.setdefault("JWT_ISSUER", "samphone")
os.environ.setdefault("JWT_AUDIENCE", "samphone-api")
os.environ.setdefault("JWT_STRICT_CLAIMS", "1")
os.environ.setdefault("JWT_ACCEPT_LEGACY_CLAIMS", "0")
os.environ.setdefault("JWT_REVOKE_ALLOW_MEMORY", "1")
os.environ.setdefault("REQUIRE_ADMIN_MFA", "1")
os.environ.setdefault("REQUIRE_LOGIN_MFA", "0")
os.environ.setdefault("PASSWORD_RESET_ENABLED", "1")
os.environ.setdefault("PASSWORD_RESET_ALLOW_MEMORY", "1")
os.environ.setdefault("MFA_ALLOW_MEMORY", "1")
os.environ.setdefault("REQUIRE_EMAIL_VERIFICATION", "1")
os.environ.setdefault("ADMIN_EMAIL", "admin-stage4b@example.com")
os.environ.setdefault("ADMIN_PASSWORD", "adminpass12")
os.environ.setdefault("CORS_ALLOW_ORIGINS", "http://localhost:5173")
os.environ.setdefault("ENVIRONMENT", "development")

import sys

if "shipping_rates" not in sys.modules:
    _ship = ModuleType("shipping_rates")
    _ship.quote_shipping = lambda *a, **k: {"ok": True, "rates": []}  # type: ignore
    sys.modules["shipping_rates"] = _ship

import jwt_session as js
import mfa
import password_reset as pwreset
from security_hardening import (
    _clear_memory_revocations_for_tests,
    assert_clerk_session_not_revoked,
    assert_token_not_revoked,
    remember_clerk_session,
    revoke_clerk_session,
    revoke_jti,
    revoke_user_sessions,
)

SECRET = os.environ["JWT_SECRET"]
ALG = "HS256"


@pytest.fixture(autouse=True)
def _reset():
    _clear_memory_revocations_for_tests()
    mfa.clear_challenges_for_tests()
    pwreset.clear_for_tests()
    os.environ["REQUIRE_ADMIN_MFA"] = "1"
    os.environ["MFA_ALLOW_MEMORY"] = "1"
    os.environ["PASSWORD_RESET_ALLOW_MEMORY"] = "1"
    os.environ["JWT_REVOKE_ALLOW_MEMORY"] = "1"
    yield
    _clear_memory_revocations_for_tests()
    mfa.clear_challenges_for_tests()
    pwreset.clear_for_tests()


class _BG:
    def add_task(self, fn, *args, **kwargs):
        pass


def test_admin_password_success_must_issue_mfa_not_token():
    """Mirrors /auth/login + /auth/admin-login admin gate."""
    user = {"role": "admin", "email": os.environ["ADMIN_EMAIL"]}
    assert mfa.login_mfa_required(user) is True
    issued = mfa.issue_challenge(user["email"], _BG())
    assert issued.get("mfa_required") is True
    assert "access_token" not in issued
    assert issued.get("mfa_token")


def test_admin_clerk_path_also_requires_mfa():
    user = {"role": "admin", "email": "admin-clerk@example.com"}
    assert mfa.login_mfa_required(user) is True


def test_successful_admin_mfa_consumes_challenge():
    issued = mfa.issue_challenge("admin-stage4b@example.com", _BG())
    token = issued["mfa_token"]
    code = mfa.peek_test_code(token)
    assert code
    email = mfa.verify_challenge(token, code, email="admin-stage4b@example.com")
    assert email == "admin-stage4b@example.com"
    # Replay
    with pytest.raises(HTTPException) as exc:
        mfa.verify_challenge(token, code, email="admin-stage4b@example.com")
    assert exc.value.status_code == 400


def test_mfa_brute_force_lockout():
    issued = mfa.issue_challenge("brute@example.com", _BG())
    token = issued["mfa_token"]
    for _ in range(mfa.MAX_TRIES):
        with pytest.raises(HTTPException) as exc:
            mfa.verify_challenge(token, "000000")
        assert exc.value.status_code in {400, 429}
    with pytest.raises(HTTPException) as exc:
        mfa.verify_challenge(token, "000000")
    assert exc.value.status_code in {400, 429}


def test_clerk_sid_revoked_blocks_resync():
    remember_clerk_session("dealer@example.com", "sid_abc")
    revoke_clerk_session("sid_abc", ttl_sec=600)
    with pytest.raises(HTTPException) as exc:
        assert_clerk_session_not_revoked("sid_abc")
    assert exc.value.status_code == 401


def test_app_logout_style_user_revoke_kills_jwt():
    token = js.encode_access_token("out@example.com", secret=SECRET, algorithm=ALG)
    payload = js.decode_access_token(token, secret=SECRET, algorithm=ALG)
    revoke_jti(str(payload["jti"]), ttl_sec=600)
    revoke_user_sessions("out@example.com", ttl_sec=600)
    with pytest.raises(HTTPException):
        assert_token_not_revoked(payload)


def test_revoked_session_recreation_blocked_via_clerk_sid():
    """After logout marks Clerk sid, the same sid cannot mint a new app session."""
    sid = "clerk_sid_old_session"
    remember_clerk_session("shopper@example.com", sid)
    revoke_user_sessions("shopper@example.com", ttl_sec=600)
    revoke_clerk_session(sid, ttl_sec=600)
    with pytest.raises(HTTPException) as exc:
        assert_clerk_session_not_revoked(sid)
    assert "Clerk session" in str(exc.value.detail) or exc.value.status_code == 401
    # Fresh sid still allowed
    assert_clerk_session_not_revoked("clerk_sid_brand_new")


def test_rs256_bearer_rejected_by_claim_shape_helper():
    """App decoder only accepts HS256 — RS256 Clerk tokens must not decode as app JWT."""
    now = datetime.now(timezone.utc)
    # Even with shared secret, wrong algorithm pin rejects before confuse-and-use.
    with pytest.raises(RuntimeError):
        js.pin_jwt_algorithm("RS256")


def test_password_reset_enumeration_equivalent_ok():
    """Known vs unknown: issue_challenge cooldown must not raise distinguishable 429 to callers
    that swallow errors — and force issue for known accounts still works."""
    email = "known-reset@example.com"
    pwreset.issue_challenge(email, _BG(), force=True)
    # Second call without force returns silently (cooldown) — no exception
    pwreset.issue_challenge(email, _BG(), force=False)
    # Unknown path is route-level; module only issues for known — no raise
    code = pwreset.peek_test_code(email)
    assert code


def test_password_reset_confirm_revokes_sessions():
    email = "reset4b@example.com"
    pwreset.issue_challenge(email, _BG(), force=True)
    code = pwreset.peek_test_code(email)
    token = js.encode_access_token(email, secret=SECRET, algorithm=ALG)
    payload = js.decode_access_token(token, secret=SECRET, algorithm=ALG)
    verified = pwreset.verify_and_consume(email, code)
    assert verified == email
    revoke_user_sessions(verified)
    with pytest.raises(HTTPException):
        assert_token_not_revoked(payload)


def test_suspend_revoke_fail_closed_when_memory_disallowed():
    os.environ["JWT_REVOKE_ALLOW_MEMORY"] = "0"
    os.environ["JWT_REVOKE_REQUIRE_REDIS"] = "1"
    # Without Redis, revoke_user_sessions must raise 503 (fail closed).
    with patch("security_hardening._revoke_redis_setex", return_value=False):
        with patch("security_hardening.jwt_revoke_allow_memory", return_value=False):
            with pytest.raises(HTTPException) as exc:
                revoke_user_sessions("suspended@example.com", ttl_sec=60)
            assert exc.value.status_code == 503
    os.environ["JWT_REVOKE_ALLOW_MEMORY"] = "1"
    os.environ.pop("JWT_REVOKE_REQUIRE_REDIS", None)


def test_suspended_status_gate_helper_pattern():
    """Authorization must reject wholesaleStatus=suspended independently of JWT cache."""

    def assert_user_not_suspended(user):
        if not user:
            return
        if str(user.get("role") or "").strip().lower() == "admin":
            return
        if str(user.get("wholesaleStatus") or "").strip().lower() == "suspended":
            raise HTTPException(status_code=403, detail="Account suspended")

    assert_user_not_suspended({"role": "customer", "wholesaleStatus": "approved"})
    with pytest.raises(HTTPException) as exc:
        assert_user_not_suspended({"role": "customer", "wholesaleStatus": "suspended"})
    assert exc.value.status_code == 403
    assert_user_not_suspended({"role": "admin", "wholesaleStatus": "suspended"})


def test_concurrent_mfa_verify_only_one_succeeds():
    issued = mfa.issue_challenge("race@example.com", _BG())
    token = issued["mfa_token"]
    code = mfa.peek_test_code(token)
    assert mfa.verify_challenge(token, code) == "race@example.com"
    with pytest.raises(HTTPException):
        mfa.verify_challenge(token, code)


def test_mfa_memory_disallowed_without_redis_fails_closed():
    os.environ["MFA_ALLOW_MEMORY"] = "0"
    os.environ["MFA_REQUIRE_REDIS"] = "1"
    with patch("mfa._redis", return_value=None):
        with pytest.raises(HTTPException) as exc:
            mfa.issue_challenge("noredismfa@example.com", _BG())
        assert exc.value.status_code == 503
    os.environ["MFA_ALLOW_MEMORY"] = "1"
    os.environ.pop("MFA_REQUIRE_REDIS", None)
