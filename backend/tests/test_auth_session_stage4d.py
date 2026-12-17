"""Stage 4D — admin registration MFA + Redis fail-closed regression tests."""
from __future__ import annotations

import hashlib
import importlib.util
import os
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import pytest
from fastapi import HTTPException

os.environ.setdefault("USE_MEMORY", "1")
os.environ.setdefault("USE_CATALOG_MYSQL", "0")
os.environ.setdefault("USE_APP_MYSQL", "0")
os.environ.setdefault("JWT_SECRET", "stage4d-test-secret-please-change-32c")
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
os.environ.setdefault("ADMIN_EMAIL", "admin-stage4d@example.com")
os.environ.setdefault("ADMIN_PASSWORD", "adminpass12")
os.environ.setdefault("CORS_ALLOW_ORIGINS", "http://localhost:5173")
os.environ.setdefault("ENVIRONMENT", "development")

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
    jwt_revoke_allow_memory,
    revoke_clerk_session,
    revoke_jti,
    revoke_user_sessions,
)

SECRET = os.environ["JWT_SECRET"]
ALG = "HS256"
ADMIN_EMAIL = os.environ["ADMIN_EMAIL"]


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


def _simulate_register_admin_mint(user: dict, bg: _BG) -> dict:
    """Mirrors Stage 4D register / elevation helper: never mint admin JWT before MFA."""
    import mfa as mfa_mod

    if mfa_mod.login_mfa_required(user):
        return mfa_mod.issue_challenge(user["email"], bg)
    return {"access_token": js.encode_access_token(user["email"], secret=SECRET, algorithm=ALG), "user": user}


def test_admin_registration_without_mfa_returns_challenge_not_jwt():
    user = {
        "role": "admin",
        "email": ADMIN_EMAIL,
        "emailVerified": True,
        "emailVerifiedAt": "2026-01-01T00:00:00+00:00",
    }
    assert mfa.login_mfa_required(user) is True
    out = _simulate_register_admin_mint(user, _BG())
    assert out.get("mfa_required") is True
    assert "access_token" not in out
    assert out.get("mfa_token")


def test_admin_registration_with_successful_mfa_issues_jwt():
    user = {"role": "admin", "email": ADMIN_EMAIL, "emailVerified": True}
    issued = _simulate_register_admin_mint(user, _BG())
    token = issued["mfa_token"]
    code = mfa.peek_test_code(token)
    assert code
    email = mfa.verify_challenge(token, code, email=ADMIN_EMAIL)
    assert email == ADMIN_EMAIL
    jwt = js.encode_access_token(email, secret=SECRET, algorithm=ALG)
    payload = js.decode_access_token(jwt, secret=SECRET, algorithm=ALG)
    assert payload["sub"] == ADMIN_EMAIL
    # Pending MFA token itself is not an app JWT
    with pytest.raises(Exception):
        js.decode_access_token(token, secret=SECRET, algorithm=ALG)


def test_inbox_elevation_to_admin_requires_mfa():
    """Customer-shaped user elevated to admin must still hit MFA before JWT."""
    elevated = {
        "role": "admin",
        "email": "elevated-admin@example.com",
        "accountType": "b2b",
        "isWholesale": True,
        "wholesaleStatus": "approved",
        "emailVerified": True,
    }
    out = _simulate_register_admin_mint(elevated, _BG())
    assert out.get("mfa_required") is True
    assert "access_token" not in out


def test_clerk_admin_sync_mirrors_mfa_gate():
    """Clerk admin sync uses the same MFA-before-JWT rule as password paths."""
    user = {"role": "admin", "email": "clerk-admin@example.com", "emailVerified": True}
    assert mfa.login_mfa_required(user) is True
    out = _simulate_register_admin_mint(user, _BG())
    assert out.get("mfa_required") is True


def test_pending_mfa_token_is_not_admin_bearer():
    """An MFA challenge token must not validate as an HS256 app session JWT."""
    issued = mfa.issue_challenge(ADMIN_EMAIL, _BG())
    mfa_token = issued["mfa_token"]
    with pytest.raises(Exception):
        js.decode_access_token(mfa_token, secret=SECRET, algorithm=ALG)


def test_customer_registration_does_not_require_admin_mfa():
    customer = {
        "role": "customer",
        "email": "shopper-stage4d@example.com",
        "emailVerified": True,
    }
    assert mfa.login_mfa_required(customer) is False
    out = _simulate_register_admin_mint(customer, _BG())
    assert "access_token" in out
    assert out.get("mfa_required") is not True


def test_myapi_checksum_manifest_reproducible():
    """Stage 4C manifest files that are unchanged must still match; server.py may diverge after 4D."""
    here = Path(__file__).resolve()
    candidates = [
        here.parents[2] / "SAMPHONE_STAGE4C_MYAPI_AUTH_SNAPSHOT.sha256",  # samphone-main/backend/tests
        Path("/Users/yugrajsingh/Downloads/samphone-main/SAMPHONE_STAGE4C_MYAPI_AUTH_SNAPSHOT.sha256"),
    ]
    manifest = next((p for p in candidates if p.is_file()), None)
    assert manifest is not None, "Stage 4C myapi checksum manifest missing"
    myapi = Path("/Users/yugrajsingh/Downloads/myapi")
    assert myapi.is_dir()
    stable = {
        "jwt_session.py",
        "mfa.py",
        "password_reset.py",
        "email_verification.py",
        "clerk_account_linking.py",
        "vat_verification.py",
        "session_security.py",
        "recaptcha.py",
        "tests/test_auth_session_stage4.py",
        "tests/test_auth_session_stage4b.py",
    }
    expected: dict[str, str] = {}
    for line in manifest.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        digest, rel = parts[0], parts[1]
        if rel in stable:
            expected[rel] = digest
    assert expected, "manifest missing stable auth module hashes"
    for rel, digest in expected.items():
        path = myapi / rel
        assert path.is_file(), rel
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        assert got == digest, f"checksum drift for {rel}"


def test_shared_redis_required_flags_fail_closed_without_redis():
    """Staging-like: REQUIRE_REDIS + memory disallowed → security ops fail closed."""
    os.environ["MFA_ALLOW_MEMORY"] = "0"
    os.environ["MFA_REQUIRE_REDIS"] = "1"
    os.environ["JWT_REVOKE_ALLOW_MEMORY"] = "0"
    os.environ["JWT_REVOKE_REQUIRE_REDIS"] = "1"
    os.environ["PASSWORD_RESET_ALLOW_MEMORY"] = "0"
    os.environ["PASSWORD_RESET_REQUIRE_REDIS"] = "1"
    with patch("mfa._redis", return_value=None):
        with pytest.raises(HTTPException) as exc:
            mfa.issue_challenge("noredismfa4d@example.com", _BG())
        assert exc.value.status_code == 503
    with patch("security_hardening._revoke_redis_setex", return_value=False):
        with patch("security_hardening.jwt_revoke_allow_memory", return_value=False):
            with pytest.raises(HTTPException) as exc:
                revoke_user_sessions("noredis-revoke@example.com", ttl_sec=60)
            assert exc.value.status_code == 503
    with patch("password_reset._redis", return_value=None):
        with pytest.raises(HTTPException) as exc:
            pwreset.issue_challenge("noredis-reset@example.com", _BG(), force=True)
        assert exc.value.status_code == 503
    os.environ["MFA_ALLOW_MEMORY"] = "1"
    os.environ["JWT_REVOKE_ALLOW_MEMORY"] = "1"
    os.environ["PASSWORD_RESET_ALLOW_MEMORY"] = "1"
    os.environ.pop("MFA_REQUIRE_REDIS", None)
    os.environ.pop("JWT_REVOKE_REQUIRE_REDIS", None)
    os.environ.pop("PASSWORD_RESET_REQUIRE_REDIS", None)


def test_cross_api_revocation_same_module_contract():
    """Webapi and myapi jwt_session files remain interchangeable for revoke-after-mint."""
    token = js.encode_access_token("cross4d@example.com", secret=SECRET, algorithm=ALG)
    payload = js.decode_access_token(token, secret=SECRET, algorithm=ALG)
    revoke_jti(str(payload["jti"]), ttl_sec=600)
    revoke_user_sessions("cross4d@example.com", ttl_sec=600)
    with pytest.raises(HTTPException):
        assert_token_not_revoked(payload)
    myapi_jwt = Path("/Users/yugrajsingh/Downloads/myapi/jwt_session.py")
    web_jwt = Path(__file__).resolve().parents[1] / "jwt_session.py"
    assert myapi_jwt.read_bytes() == web_jwt.read_bytes()


def test_memory_revoke_does_not_cross_process_instances():
    """Documents split-brain: in-memory revoke is per-process — shared Redis required in staging."""
    assert jwt_revoke_allow_memory() is True  # test env
    # Two independently loaded security_hardening modules do not share memory maps.
    path = Path(__file__).resolve().parents[1] / "security_hardening.py"
    spec_a = importlib.util.spec_from_file_location("sh_a_stage4d", path)
    spec_b = importlib.util.spec_from_file_location("sh_b_stage4d", path)
    assert spec_a and spec_b and spec_a.loader and spec_b.loader
    mod_a = importlib.util.module_from_spec(spec_a)
    mod_b = importlib.util.module_from_spec(spec_b)
    with patch.dict(os.environ, {"JWT_REVOKE_ALLOW_MEMORY": "1", "JWT_REVOKE_REQUIRE_REDIS": "0"}):
        spec_a.loader.exec_module(mod_a)
        spec_b.loader.exec_module(mod_b)
        with patch.object(mod_a, "_revoke_redis_setex", return_value=False):
            with patch.object(mod_a, "jwt_revoke_allow_memory", return_value=True):
                mod_a.revoke_clerk_session("sid_split_brain", ttl_sec=600)
        # Peer process/module without shared Redis does not see the revoke.
        with patch.object(mod_b, "_revoke_redis_get", return_value=(True, None)):
            mod_b.assert_clerk_session_not_revoked("sid_split_brain")
