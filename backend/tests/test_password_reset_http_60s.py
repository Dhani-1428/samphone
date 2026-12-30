"""HTTP password-reset flow: 60s OTP, new password, session revoke, logout."""
from __future__ import annotations

import os
import sys
import time
import uuid
from datetime import datetime, timezone
from types import ModuleType

os.environ.setdefault("USE_MEMORY", "1")
os.environ.setdefault("USE_CATALOG_MYSQL", "0")
os.environ.setdefault("USE_APP_MYSQL", "0")
os.environ.setdefault("JWT_SECRET", "pwreset-http-test-secret-32chars")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
os.environ.setdefault("JWT_STRICT_CLAIMS", "1")
os.environ.setdefault("JWT_ACCEPT_LEGACY_CLAIMS", "0")
os.environ.setdefault("JWT_REVOKE_ALLOW_MEMORY", "1")
os.environ.setdefault("PASSWORD_RESET_ENABLED", "1")
os.environ.setdefault("PASSWORD_RESET_ALLOW_MEMORY", "1")
os.environ.setdefault("REQUIRE_ADMIN_MFA", "0")
os.environ.setdefault("REQUIRE_LOGIN_MFA", "0")
os.environ.setdefault("ADMIN_EMAIL", "admin-pwreset@example.com")
os.environ.setdefault("ADMIN_PASSWORD", "adminpass12")
os.environ.setdefault("CORS_ALLOW_ORIGINS", "http://localhost:5173")
os.environ.setdefault("ENVIRONMENT", "development")

if "shipping_rates" not in sys.modules:
    _ship = ModuleType("shipping_rates")
    _ship.quote_shipping = lambda *a, **k: {"ok": True, "rates": []}  # type: ignore
    sys.modules["shipping_rates"] = _ship

from fastapi.testclient import TestClient

import memory_store
import password_reset as pwreset
import session_security as ss
from server import app, hash_password

# Local memory tests have no MySQL users table; mark the schema gate the same
# way production startup does after column verification.
ss.mark_session_security_schema(True)

client = TestClient(app)


def _seed_and_login(email: str, password: str) -> str:
    memory_store.insert_user(
        {
            "id": str(uuid.uuid4()),
            "email": email,
            "name": "Reset User",
            "hashed_password": hash_password(password),
            "role": "customer",
            "accountType": "b2c",
            "emailVerified": True,
            "emailVerifiedAt": datetime.now(timezone.utc).isoformat(),
            "wholesaleStatus": None,
            "isWholesale": False,
            "sessionSecurityPending": False,
            "session_security_pending": False,
            "_sessionSecuritySchemaOk": True,
        }
    )
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    token = login.json().get("access_token")
    assert token
    return token


def test_password_reset_http_verify_confirm_login_and_logout():
    email = "pwreset-http@example.com"
    old_password = "oldpass12"
    new_password = "newpass34"
    old_token = _seed_and_login(email, old_password)

    unknown = client.post("/api/auth/password-reset/request", json={"email": "missing-pwreset@example.com"})
    known = client.post("/api/auth/password-reset/request", json={"email": email})
    assert unknown.status_code == 200
    assert known.status_code == 200
    assert unknown.json() == known.json() == {"ok": True}

    code = pwreset.peek_test_code(email)
    assert code and len(code) == 6

    wrong = client.post("/api/auth/password-reset/verify", json={"email": email, "code": "000000"})
    assert wrong.status_code == 400

    verified = client.post("/api/auth/password-reset/verify", json={"email": email, "code": code})
    assert verified.status_code == 200, verified.text
    assert verified.json().get("ok") is True

    confirmed = client.post(
        "/api/auth/password-reset/confirm",
        json={"email": email, "code": code, "password": new_password},
    )
    assert confirmed.status_code == 200, confirmed.text
    # User-session revoke uses iat <= cutoff; wait so the replacement login is newer.
    time.sleep(1.1)

    reused = client.post(
        "/api/auth/password-reset/confirm",
        json={"email": email, "code": code, "password": "another12"},
    )
    assert reused.status_code == 400

    old_login = client.post("/api/auth/login", json={"email": email, "password": old_password})
    assert old_login.status_code in {400, 401}

    new_login = client.post("/api/auth/login", json={"email": email, "password": new_password})
    assert new_login.status_code == 200, new_login.text
    new_token = new_login.json()["access_token"]

    stale = client.get("/api/auth/me", headers={"Authorization": f"Bearer {old_token}"})
    assert stale.status_code == 401

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_token}"})
    assert me.status_code == 200
    assert me.json()["email"] == email

    orders_anon = client.get("/api/orders")
    assert orders_anon.status_code in {401, 403}

    other = "pwreset-other@example.com"
    other_token = _seed_and_login(other, "otherpass12")
    mine = client.get("/api/orders", headers={"Authorization": f"Bearer {new_token}"})
    theirs = client.get("/api/orders", headers={"Authorization": f"Bearer {other_token}"})
    assert mine.status_code == 200, mine.text
    assert theirs.status_code == 200, theirs.text

    logout = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {new_token}"}, json={})
    assert logout.status_code == 200, logout.text
    after = client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_token}"})
    assert after.status_code == 401
