"""Source checks for the admin lockout wiring. Does not import server.py.

The local website server still cannot be imported here: it depends on modules
such as shipping_rates that are not in this tree. The mobile API test imports
the live handlers.
"""
from pathlib import Path
import os

from fastapi import HTTPException
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys_path = __import__("sys").path
if str(ROOT) not in sys_path:
    sys_path.insert(0, str(ROOT))
SERVER = (ROOT / "server.py").read_text()


def _fn(name: str) -> str:
    start = SERVER.index(f"async def {name}(")
    nxt = SERVER.index("\n@", start + 1)
    return SERVER[start:nxt]


def test_admin_failures_lock_both_login_routes():
    from security_hardening import assert_admin_lockout, clear_admin_lockout, record_admin_failure

    email = "website-lockout-probe@example.com"
    os.environ["REDIS_ENABLED"] = "0"
    from security_hardening import (
        assert_admin_lockout,
        clear_admin_lockout,
        record_admin_failure,
        reset_shared_lockout_for_tests,
    )

    reset_shared_lockout_for_tests()
    clear_admin_lockout(email)
    for _ in range(5):
        record_admin_failure(email)
    with pytest.raises(HTTPException) as exc:
        assert_admin_lockout(email)
    assert exc.value.status_code == 429
    clear_admin_lockout(email)
    assert_admin_lockout(email)


def test_website_login_checks_lockout_before_clearing_it():
    admin_src = _fn("admin_login")
    login_src = _fn("login")
    bootstrap_src = _fn("clerk_bootstrap")
    assert "Wrong admin email" not in admin_src
    assert "login_lockout.clear" not in admin_src
    assert "_assert_account_lock" in admin_src
    assert admin_src.index("_assert_account_lock") < admin_src.index("admin_password_ok")
    assert admin_src.index("admin_password_ok") < admin_src.index("clear_admin_lockout")
    guest_branch = login_src.split("elif guest_login", 1)[1].split("else:", 1)[0]
    assert "_assert_account_lock" in guest_branch
    assert "clear" not in guest_branch
    assert "reserve_account_create" in _fn("register")
    sync_src = _fn("clerk_sync")
    # Stage 2B: guest allowlist remapping moved into clerk_account_linking.resolve_link_identity
    # — clerk_sync must not call guest_allowlist_match or clear login lockout on sync.
    assert "guest_allowlist_match" not in sync_src
    assert "resolve_link_identity" in sync_src
    assert "email = decision.account_email" in sync_src
    assert "login_lockout.clear" not in sync_src
    assert "reject_public_clerk_bootstrap" in bootstrap_src
    assert "api.clerk.com" not in bootstrap_src
