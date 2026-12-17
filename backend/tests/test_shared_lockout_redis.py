"""Shared login lockout against local Redis DB 14. Not production."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import redis
from fastapi import HTTPException

WEB = Path(__file__).resolve().parents[1]
MOBILE = Path("/Users/yugrajsingh/Downloads/myapi")
PREFIX = "samphone:authlock:t20:"
HOST = "127.0.0.1"
PORT = 6379
DB = 14


def _load(alias: str, path: Path):
    spec = importlib.util.spec_from_file_location(alias, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[alias] = module
    spec.loader.exec_module(module)
    return module


def _arm(port: str = "6379") -> None:
    os.environ["REDIS_ENABLED"] = "1"
    os.environ["REDIS_HOST"] = HOST
    os.environ["REDIS_PORT"] = port
    os.environ["REDIS_DB"] = str(DB)
    os.environ["AUTH_LOCK_REDIS_PREFIX"] = PREFIX
    os.environ["REDIS_SOCKET_TIMEOUT"] = "0.4"
    os.environ.pop("REDIS_URL", None)
    os.environ.pop("REDIS_PASSWORD", None)


@pytest.fixture(scope="module")
def apis():
    probe = redis.Redis(host=HOST, port=PORT, db=DB, socket_connect_timeout=1, decode_responses=True)
    info = probe.info("server")
    kwargs = probe.connection_pool.connection_kwargs
    if "Darwin" not in str(info.get("os") or ""):
        pytest.fail("Redis is not the local Mac instance")
    if kwargs.get("host") not in {HOST, "localhost"} or int(kwargs.get("port") or 0) != PORT:
        pytest.fail("Redis target is not loopback:6379")
    if int(kwargs.get("db") or 0) != DB:
        pytest.fail("Redis database is not the isolated test db")
    _arm()
    web = _load("web_lock_sec", WEB / "security_hardening.py")
    mobile = _load("mobile_lock_sec", MOBILE / "security_hardening.py")
    for module in (web, mobile):
        module.reset_shared_lockout_for_tests()
    for key in probe.scan_iter(f"{PREFIX}*"):
        probe.delete(key)
    yield web, mobile, probe
    for key in probe.scan_iter(f"{PREFIX}*"):
        probe.delete(key)
    os.environ["REDIS_ENABLED"] = "0"
    web.reset_shared_lockout_for_tests()
    mobile.reset_shared_lockout_for_tests()


def _count(probe, module, kind: str, identity: str) -> int:
    key = f"{module.lockout_prefix()}{kind}:{module._subject(kind, identity)}"
    raw = probe.get(key)
    return int(raw or 0)


def test_redis_is_local_and_keys_hide_the_identity(apis):
    web, _mobile, probe = apis
    assert web.lockout_backend() == "redis"
    info = probe.info("server")
    assert "Darwin" in info["os"]
    assert int(info["tcp_port"]) == 6379
    web.record_login_failure("hidden-user@example.com")
    keys = [key for key in probe.scan_iter(f"{PREFIX}*")]
    assert keys
    assert all("@" not in key and "hidden-user" not in key for key in keys)
    web.clear_login_lockout("hidden-user@example.com")


def test_five_failures_lock_and_success_clears(apis):
    web, mobile, probe = apis
    email = " Admin@Example.com "
    for _ in range(4):
        web.record_admin_failure(email)
        mobile.assert_admin_lockout("admin@example.com")
    web.record_admin_failure("admin@example.com")
    with pytest.raises(HTTPException) as exc:
        mobile.assert_admin_lockout("ADMIN@example.com")
    assert exc.value.status_code == 429
    with pytest.raises(HTTPException) as exc:
        web.assert_login_lockout("admin@example.com")
    assert exc.value.status_code == 429
    assert _count(probe, web, "admin_login", "admin@example.com") >= 5
    mobile.clear_admin_lockout("admin@example.com")
    web.assert_admin_lockout("admin@example.com")
    mobile.assert_login_lockout("admin@example.com")
    assert _count(probe, mobile, "login", "admin@example.com") == 0


def test_workers_share_one_counter(apis):
    web, mobile, probe = apis
    email = "workers@example.com"
    web.clear_login_lockout(email)
    mobile.clear_login_lockout(email)

    def hit(module):
        module.record_login_failure(email)

    with ThreadPoolExecutor(max_workers=10) as pool:
        list(pool.map(lambda _i: hit(web if _i % 2 == 0 else mobile), range(30)))
    assert _count(probe, web, "login", email) == 30
    with pytest.raises(HTTPException) as exc:
        mobile.assert_login_lockout(email)
    assert exc.value.status_code == 429


def test_second_process_shares_the_counter(apis):
    web, _mobile, probe = apis
    email = "proc-lock@example.com"
    web.clear_login_lockout(email)
    script = f"""
import os, sys
os.environ["REDIS_ENABLED"] = "1"
os.environ["REDIS_HOST"] = "{HOST}"
os.environ["REDIS_PORT"] = "{PORT}"
os.environ["REDIS_DB"] = "{DB}"
os.environ["AUTH_LOCK_REDIS_PREFIX"] = "{PREFIX}"
os.environ["REDIS_SOCKET_TIMEOUT"] = "0.4"
sys.path.insert(0, {str(WEB)!r})
from security_hardening import record_login_failure
record_login_failure({email!r})
record_login_failure({email!r})
"""
    subprocess.check_call([sys.executable, "-c", script])
    web.record_login_failure(email)
    web.record_login_failure(email)
    web.record_login_failure(email)
    assert _count(probe, web, "login", email) == 5
    with pytest.raises(HTTPException) as exc:
        web.assert_login_lockout(email)
    assert exc.value.status_code == 429


def test_counter_expires(apis):
    web, _mobile, _probe = apis
    email = "expire-lock@example.com"
    os.environ["AUTH_LOCK_TTL_SEC"] = "1"
    try:
        web.clear_login_lockout(email)
        for _ in range(5):
            web.record_login_failure(email)
        with pytest.raises(HTTPException):
            web.assert_login_lockout(email)
        time.sleep(1.4)
        web.assert_login_lockout(email)
    finally:
        os.environ.pop("AUTH_LOCK_TTL_SEC", None)
        web.clear_login_lockout(email)


def test_spray_does_not_lock_a_new_identity(apis):
    web, _mobile, probe = apis
    os.environ["AUTH_LOCK_SPRAY_MAX"] = "3"
    try:
        for i in range(3):
            web.record_login_failure(f"spray{i}@example.com", ip="203.0.113.50")
        with pytest.raises(HTTPException) as exc:
            web.record_login_failure("unrelated@example.com", ip="203.0.113.50")
        assert exc.value.status_code == 429
        assert _count(probe, web, "login", "unrelated@example.com") == 0
        web.record_login_failure("unrelated@example.com", ip="203.0.113.51")
        assert _count(probe, web, "login", "unrelated@example.com") == 1
    finally:
        os.environ.pop("AUTH_LOCK_SPRAY_MAX", None)


def test_create_cap_ignores_email_changes(apis):
    web, mobile, _probe = apis
    os.environ["AUTH_CREATE_MAX"] = "3"
    try:
        for i in range(3):
            web.reserve_account_create("198.51.100.10")
        with pytest.raises(HTTPException) as exc:
            mobile.reserve_account_create("198.51.100.10")
        assert exc.value.status_code == 429
        web.reserve_account_create("198.51.100.11")
    finally:
        os.environ.pop("AUTH_CREATE_MAX", None)


def test_redis_down_does_not_use_the_process_counter(apis):
    web, _mobile, _probe = apis
    email = "outage@example.com"
    os.environ["REDIS_ENABLED"] = "0"
    web.reset_shared_lockout_for_tests()
    web.record_login_failure(email)
    web.record_login_failure(email)
    before = len(web.login_lockout._failures)
    os.environ["REDIS_ENABLED"] = "1"
    os.environ["REDIS_PORT"] = "6399"
    web._close_lock_client()
    assert web.lockout_backend() == "unavailable"
    with pytest.raises(HTTPException) as exc:
        web.record_login_failure(email)
    assert exc.value.status_code == 503
    with pytest.raises(HTTPException) as exc:
        web.assert_login_lockout(email)
    assert exc.value.status_code == 503
    assert len(web.login_lockout._failures) == before
    os.environ["REDIS_PORT"] = str(PORT)
    web._close_lock_client()
    assert web.lockout_backend() == "redis"
    web.record_login_failure("recovered@example.com")
    web.clear_login_lockout("recovered@example.com")


def test_guest_body_email_cannot_select_another_inbox(apis):
    web, _mobile, _probe = apis
    os.environ["REDIS_ENABLED"] = "0"

    def fake(*, email: str = "", phone: str = ""):
        if (email or "").strip().lower() == "shopper@example.com":
            return {"email": "shopper@example.com", "phone": "+100", "name": "Shopper"}
        digits = "".join(ch for ch in (phone or "") if ch.isdigit())
        if digits == "15550001111":
            return {"email": "shopper@example.com", "phone": "+15550001111", "name": "Shopper"}
        return None

    import sys

    sys.path.insert(0, str(WEB))
    import wholesale

    original = wholesale.match_temporary_clerk_b2c
    wholesale.match_temporary_clerk_b2c = fake
    try:
        assert web.guest_allowlist_match(verified_email="shopper@example.com")["email"] == "shopper@example.com"
        assert (
            web.guest_allowlist_match(
                verified_email="other@example.com",
                body_phone="+15550001111",
            )
            is None
        )
        # Stage 2B: body_phone alone must not select an allowlist row.
        assert (
            web.guest_allowlist_match(
                verified_email="15550001111@phone.users.samphone.cloud",
                body_phone="+15550001111",
            )
            is None
        )
        matched = web.guest_allowlist_match(
            verified_email="15550001111@phone.users.samphone.cloud",
            verified_phone="+15550001111",
        )
        assert matched["email"] == "shopper@example.com"
    finally:
        wholesale.match_temporary_clerk_b2c = original
        os.environ["REDIS_ENABLED"] = "1"
        web._close_lock_client()
