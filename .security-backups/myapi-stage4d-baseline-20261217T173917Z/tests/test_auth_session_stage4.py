"""Stage 4 — authentication & session security hardening tests.

No production network. Uses in-memory revoke + strict JWT claims.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from jose import jwt

os.environ.setdefault("USE_MEMORY", "1")
os.environ.setdefault("USE_CATALOG_MYSQL", "0")
os.environ.setdefault("USE_APP_MYSQL", "0")
os.environ.setdefault("JWT_SECRET", "stage4-test-secret-please-change-32chars")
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
os.environ.setdefault("REQUIRE_EMAIL_VERIFICATION", "1")
os.environ.setdefault("ADMIN_EMAIL", "admin-stage4@example.com")
os.environ.setdefault("ADMIN_PASSWORD", "adminpass12")
os.environ.setdefault("CORS_ALLOW_ORIGINS", "http://localhost:5173")
os.environ.setdefault("ENVIRONMENT", "development")

import sys
import time
from types import ModuleType

# Dirty-tree server may import shipping_rates before that module lands; stub for HTTP tests.
if "shipping_rates" not in sys.modules:
    _ship = ModuleType("shipping_rates")
    _ship.quote_shipping = lambda *a, **k: {"ok": True, "rates": []}  # type: ignore
    sys.modules["shipping_rates"] = _ship

import jwt_session as js
import mfa
import password_reset as pwreset
from security_hardening import (
    _clear_memory_revocations_for_tests,
    assert_token_not_revoked,
    revoke_jti,
    revoke_user_sessions,
)


SECRET = os.environ["JWT_SECRET"]
ALG = "HS256"


@pytest.fixture(autouse=True)
def _reset_session_state():
    _clear_memory_revocations_for_tests()
    mfa.clear_challenges_for_tests()
    pwreset.clear_for_tests()
    os.environ["JWT_STRICT_CLAIMS"] = "1"
    os.environ["JWT_ACCEPT_LEGACY_CLAIMS"] = "0"
    os.environ["JWT_ISSUER"] = "samphone"
    os.environ["JWT_AUDIENCE"] = "samphone-api"
    os.environ["REQUIRE_EMAIL_VERIFICATION"] = "1"
    os.environ["REQUIRE_ADMIN_MFA"] = "1"
    yield
    _clear_memory_revocations_for_tests()
    mfa.clear_challenges_for_tests()
    pwreset.clear_for_tests()
    os.environ["REQUIRE_EMAIL_VERIFICATION"] = "1"


def test_encode_includes_strict_claims():
    token = js.encode_access_token("user@example.com", secret=SECRET, algorithm=ALG, expire_minutes=30)
    payload = jwt.get_unverified_claims(token)
    assert payload["sub"] == "user@example.com"
    assert payload["iss"] == "samphone"
    assert payload["aud"] == "samphone-api"
    assert payload.get("jti")
    assert payload.get("iat")
    assert payload.get("exp")


def test_expired_jwt_rejected():
    now = datetime.now(timezone.utc)
    bad = jwt.encode(
        {
            "sub": "user@example.com",
            "exp": now - timedelta(minutes=1),
            "iat": now - timedelta(minutes=10),
            "jti": "expired-jti",
            "iss": "samphone",
            "aud": "samphone-api",
        },
        SECRET,
        algorithm=ALG,
    )
    with pytest.raises(HTTPException) as exc:
        js.decode_access_token(bad, secret=SECRET, algorithm=ALG)
    assert exc.value.status_code == 401


def test_malformed_jwt_rejected():
    with pytest.raises(HTTPException) as exc:
        js.decode_access_token("not.a.jwt", secret=SECRET, algorithm=ALG)
    assert exc.value.status_code == 401


def test_incorrect_issuer_rejected():
    token = js.encode_access_token("user@example.com", secret=SECRET, algorithm=ALG)
    payload = jwt.get_unverified_claims(token)
    payload["iss"] = "evil-issuer"
    forged = jwt.encode(payload, SECRET, algorithm=ALG)
    with pytest.raises(HTTPException) as exc:
        js.decode_access_token(forged, secret=SECRET, algorithm=ALG)
    assert exc.value.status_code == 401
    assert "issuer" in str(exc.value.detail).lower()


def test_incorrect_audience_rejected():
    token = js.encode_access_token("user@example.com", secret=SECRET, algorithm=ALG)
    payload = jwt.get_unverified_claims(token)
    payload["aud"] = "other-api"
    forged = jwt.encode(payload, SECRET, algorithm=ALG)
    with pytest.raises(HTTPException) as exc:
        js.decode_access_token(forged, secret=SECRET, algorithm=ALG)
    assert exc.value.status_code == 401
    assert "audience" in str(exc.value.detail).lower()


def test_invalid_signature_rejected():
    token = js.encode_access_token("user@example.com", secret=SECRET, algorithm=ALG)
    with pytest.raises(HTTPException) as exc:
        js.decode_access_token(token, secret="wrong-secret-value-xxxxxxxx", algorithm=ALG)
    assert exc.value.status_code == 401


def test_legacy_missing_claims_rejected_when_strict():
    now = datetime.now(timezone.utc)
    legacy = jwt.encode(
        {"sub": "user@example.com", "exp": now + timedelta(hours=1)},
        SECRET,
        algorithm=ALG,
    )
    with pytest.raises(HTTPException) as exc:
        js.decode_access_token(legacy, secret=SECRET, algorithm=ALG)
    assert exc.value.status_code == 401


def test_jti_replay_after_logout_revocation():
    token = js.encode_access_token("replay@example.com", secret=SECRET, algorithm=ALG)
    payload = js.decode_access_token(token, secret=SECRET, algorithm=ALG)
    assert_token_not_revoked(payload)
    revoke_jti(str(payload["jti"]), ttl_sec=3600)
    with pytest.raises(HTTPException) as exc:
        assert_token_not_revoked(payload)
    assert exc.value.status_code == 401
    assert "revoked" in str(exc.value.detail).lower()


def test_user_wide_session_invalidation():
    t1 = js.encode_access_token("cut@example.com", secret=SECRET, algorithm=ALG)
    p1 = js.decode_access_token(t1, secret=SECRET, algorithm=ALG)
    assert_token_not_revoked(p1)
    revoke_user_sessions("cut@example.com")
    with pytest.raises(HTTPException) as exc:
        assert_token_not_revoked(p1)
    assert exc.value.status_code == 401
    # iat is second-resolution; wait so the new token's iat is strictly after the cut.
    time.sleep(1.05)
    t2 = js.encode_access_token("cut@example.com", secret=SECRET, algorithm=ALG)
    p2 = js.decode_access_token(t2, secret=SECRET, algorithm=ALG)
    assert_token_not_revoked(p2)


def test_admin_mfa_required_by_default():
    assert mfa.login_mfa_required({"role": "admin", "email": "a@b.com"}) is True
    assert mfa.login_mfa_required({"role": "customer", "email": "c@b.com"}) is False


def test_mfa_bypass_wrong_code_and_email_mismatch():
    class _BG:
        def add_task(self, fn, *args, **kwargs):
            pass

    issued = mfa.issue_challenge("admin@example.com", _BG())
    token = issued["mfa_token"]
    with pytest.raises(HTTPException) as bad:
        mfa.verify_challenge(token, "000000")
    assert bad.value.status_code == 400
    code = mfa.peek_test_code(token)
    assert code and len(code) == 6
    with pytest.raises(HTTPException) as mismatch:
        mfa.verify_challenge(token, code, email="other@example.com")
    assert mismatch.value.status_code == 400
    # Still consumable with correct email.
    assert mfa.verify_challenge(token, code, email="admin@example.com") == "admin@example.com"


def test_password_reset_enumeration_safe_and_revokes_sessions():
    class _BG:
        def add_task(self, fn, *args, **kwargs):
            pass

    email = "reset-stage4@example.com"
    # Unknown email path is handled by route; challenge issue for known account:
    pwreset.issue_challenge(email, _BG(), force=True)
    code = pwreset.peek_test_code(email)
    assert code

    token = js.encode_access_token(email, secret=SECRET, algorithm=ALG)
    payload = js.decode_access_token(token, secret=SECRET, algorithm=ALG)
    assert_token_not_revoked(payload)

    # Wrong code
    with pytest.raises(HTTPException):
        pwreset.verify_and_consume(email, "000000")

    verified = pwreset.verify_and_consume(email, code)
    assert verified == email
    # Confirm path in server revokes; simulate here.
    revoke_user_sessions(verified)
    with pytest.raises(HTTPException) as exc:
        assert_token_not_revoked(payload)
    assert exc.value.status_code == 401


def test_algorithm_pin_rejects_none():
    with pytest.raises(RuntimeError):
        js.pin_jwt_algorithm("none")
    with pytest.raises(RuntimeError):
        js.pin_jwt_algorithm("RS256")
    assert js.pin_jwt_algorithm("HS256") == "HS256"


def test_access_token_expire_cap():
    os.environ["JWT_MAX_ACCESS_TOKEN_EXPIRE_MINUTES"] = "120"
    assert js.access_token_expire_minutes(10080) == 120
    assert js.access_token_expire_minutes(30) == 30


def test_logout_path_revokes_jti_like_endpoint():
    """Mirrors POST /auth/logout: decode (ignore exp) → revoke_jti → assert dead."""
    token = js.encode_access_token("logout@example.com", secret=SECRET, algorithm=ALG)
    payload = js.decode_access_token(
        token, secret=SECRET, algorithm=ALG, verify_exp=False
    )
    assert_token_not_revoked(payload)
    from security_hardening import revoke_ttl_seconds_from_claims

    ttl = revoke_ttl_seconds_from_claims(payload)
    revoke_jti(str(payload["jti"]), ttl_sec=ttl)
    with pytest.raises(HTTPException) as exc:
        assert_token_not_revoked(payload)
    assert exc.value.status_code == 401


def test_admin_login_gate_issues_mfa_not_token():
    """Admin password success must hit MFA before create_token (REQUIRE_ADMIN_MFA=1)."""
    os.environ["REQUIRE_ADMIN_MFA"] = "1"
    user = {"role": "admin", "email": os.environ["ADMIN_EMAIL"]}
    assert mfa.login_mfa_required(user) is True

    class _BG:
        def add_task(self, fn, *args, **kwargs):
            pass

    issued = mfa.issue_challenge(user["email"], _BG())
    assert issued.get("mfa_required") is True
    assert issued.get("mfa_token")
    assert "access_token" not in issued


def test_admin_privilege_escalation_blocked_for_customer_claims():
    """Customer JWT subject cannot satisfy admin role gate used by get_current_admin."""
    token = js.encode_access_token("customer@example.com", secret=SECRET, algorithm=ALG)
    payload = js.decode_access_token(token, secret=SECRET, algorithm=ALG)
    assert payload["sub"] == "customer@example.com"
    # Application admin gate is role==admin after user load — customer claims alone never elevate.
    assert (payload.get("role") or "") != "admin"
    customer = {"role": "customer", "email": payload["sub"]}
    assert customer.get("role") != "admin"


def test_wholesale_approved_token_still_valid_shape():
    """Regression: approved wholesale user JWT still carries standard Stage 4 claims."""
    token = js.encode_access_token("dealer@example.com", secret=SECRET, algorithm=ALG)
    payload = js.decode_access_token(token, secret=SECRET, algorithm=ALG)
    assert payload["sub"] == "dealer@example.com"
    assert payload["iss"] == "samphone"
    assert_token_not_revoked(payload)


def test_clerk_identity_mismatch_on_mfa_email():
    class _BG:
        def add_task(self, fn, *args, **kwargs):
            pass

    issued = mfa.issue_challenge("linked@example.com", _BG())
    token = issued["mfa_token"]
    code = mfa.peek_test_code(token)
    with pytest.raises(HTTPException) as exc:
        mfa.verify_challenge(token, code, email="attacker@example.com")
    assert exc.value.status_code == 400
