"""Task 3: webapi clerk-sync must not mint or mutate pending accounts."""
from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timezone
from types import ModuleType
from unittest.mock import patch

from fastapi.testclient import TestClient

os.environ["USE_MEMORY"] = "1"
os.environ["USE_CATALOG_MYSQL"] = "0"
os.environ["USE_APP_MYSQL"] = "0"
os.environ.setdefault("JWT_SECRET", "task3-web-clerk-sync-pending-32chars")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("JWT_STRICT_CLAIMS", "1")
os.environ.setdefault("JWT_REVOKE_ALLOW_MEMORY", "1")
os.environ.setdefault("MFA_ALLOW_MEMORY", "1")
os.environ.setdefault("CLERK_LINK_ALLOW_MEMORY", "1")
os.environ.setdefault("REQUIRE_EMAIL_VERIFICATION", "1")
os.environ.setdefault("REQUIRE_ADMIN_MFA", "0")
os.environ.setdefault("REQUIRE_LOGIN_MFA", "0")
os.environ.setdefault("ADMIN_EMAIL", "admin-task3-web-clerk@example.com")
os.environ.setdefault("ADMIN_PASSWORD", "adminpass12")
os.environ.setdefault("CORS_ALLOW_ORIGINS", "http://localhost:5173")
os.environ.setdefault("ENVIRONMENT", "development")

if "shipping_rates" not in sys.modules:
    _ship = ModuleType("shipping_rates")
    _ship.quote_shipping = lambda *a, **k: {"ok": True, "rates": []}  # type: ignore
    sys.modules["shipping_rates"] = _ship

import memory_store  # noqa: E402
import session_security as ss  # noqa: E402
import server as srv  # noqa: E402

ss.mark_session_security_schema(True)
client = TestClient(srv.app)

ADMIN_EMAIL = os.environ["ADMIN_EMAIL"]
ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"]


def _seed(
    email: str,
    password: str,
    *,
    pending: bool = False,
    role: str = "customer",
    name: str = "Task3 User",
) -> None:
    memory_store.insert_user(
        {
            "id": str(uuid.uuid4()),
            "email": email,
            "name": name,
            "hashed_password": srv.hash_password(password),
            "role": role,
            "accountType": "b2c",
            "emailVerified": True,
            "emailVerifiedAt": datetime.now(timezone.utc).isoformat(),
            "wholesaleStatus": None,
            "isWholesale": False,
            "sessionSecurityPending": pending,
            "session_security_pending": pending,
            "_sessionSecuritySchemaOk": True,
            "notificationPrefs": {"mfaEnabled": False},
        }
    )


def _clerk_payload(email: str) -> dict:
    return {
        "email": email,
        "clerk_id": f"clerk-{email}",
        "email_verified": True,
        "name": "Clerk User",
        "sid": f"sid-{email}",
        "phone": "",
        "unsafe_metadata": {},
    }


def test_pending_clerk_sync_does_not_mint_or_mutate():
    email = "task3-web-pending-clerk@example.com"
    _seed(email, "pendpass12", pending=True, name="Original Name")

    with patch.object(srv, "_verify_clerk_session_token", return_value=_clerk_payload(email)):
        resp = client.post(
            "/api/auth/clerk-sync",
            json={"clerk_token": "clerk-session-token-task3-web", "email": email, "name": "Hijacked"},
        )
    assert resp.status_code == 403, resp.text
    assert not (resp.json() or {}).get("access_token")
    user = memory_store.find_user(email)
    assert ss.is_session_security_pending(user) is True
    assert user.get("name") == "Original Name"


def test_pending_admin_clerk_sync_is_refused_without_mutation():
    _seed(ADMIN_EMAIL, ADMIN_PASSWORD, pending=True, role="admin", name="Admin Original")

    with patch.object(srv, "_verify_clerk_session_token", return_value=_clerk_payload(ADMIN_EMAIL)):
        resp = client.post(
            "/api/auth/clerk-sync",
            json={"clerk_token": "clerk-session-token-admin-web", "email": ADMIN_EMAIL, "name": "Hijacked Admin"},
        )
    assert resp.status_code == 403, resp.text
    assert not (resp.json() or {}).get("access_token")
    user = memory_store.find_user(ADMIN_EMAIL)
    assert ss.is_session_security_pending(user) is True
    assert user.get("name") == "Admin Original"
