"""Day-1 final security sprint: webapi High-finding regressions."""
from __future__ import annotations

import inspect
import os
import sys
from types import ModuleType

os.environ.setdefault("USE_MEMORY", "1")
os.environ.setdefault("USE_CATALOG_MYSQL", "0")
os.environ.setdefault("USE_APP_MYSQL", "0")
os.environ.setdefault("JWT_SECRET", "day1-test-secret-please-change-32chars")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("JWT_REVOKE_ALLOW_MEMORY", "1")
os.environ.setdefault("MFA_ALLOW_MEMORY", "1")
os.environ.setdefault("PASSWORD_RESET_ALLOW_MEMORY", "1")
os.environ.setdefault("CORS_ALLOW_ORIGINS", "http://localhost:5173")
os.environ.setdefault("ADMIN_EMAIL", "admin-day1@example.com")
os.environ.setdefault("ADMIN_PASSWORD", "adminpass12")

from shipments_api import register_shipment_routes


def test_register_shipment_routes_accepts_webapi_call():
    """Regression: unexpected get_owned_order kwarg previously crashed API boot."""
    class _R:
        def post(self, *a, **k):
            def deco(fn):
                return fn

            return deco

        def get(self, *a, **k):
            def deco(fn):
                return fn

            return deco

    register_shipment_routes(
        _R(),
        get_current_user=lambda: None,
        get_current_admin=lambda: None,
    )


def test_webapi_shipment_registration_source_has_no_owned_order_kwarg():
    import server as srv

    src = inspect.getsource(srv)
    # The call site must not pass unsupported get_owned_order=
    assert "get_owned_order=_owned_order_for_shipment" not in src


def test_app_health_is_admin_only():
    import server as srv

    src = inspect.getsource(srv.app_db_health)
    assert "get_current_admin" in src
    sig = str(inspect.signature(srv.app_db_health))
    assert "get_current_admin" in sig
