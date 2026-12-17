"""Staging-style failure simulations for EU ↔ PT product-source resilience."""
from __future__ import annotations

import os
from unittest.mock import patch

import pytest

import pt_source_resilience as pts
from jobs.sync_catalog import _replace_meta_for_products
from pt_source_resilience import (
    CircuitOpenError,
    assert_checkout_allowed,
    call_with_retry,
    checkout_policy,
    is_retryable_error,
    mark_sync_skipped,
    refuse_empty_meta_overwrite,
    refuse_empty_term_overwrite,
    reset_for_tests,
)


@pytest.fixture(autouse=True)
def _clean_breaker():
    reset_for_tests()
    old = {
        "PT_CIRCUIT_FAILURE_THRESHOLD": os.environ.get("PT_CIRCUIT_FAILURE_THRESHOLD"),
        "PT_CIRCUIT_OPEN_SEC": os.environ.get("PT_CIRCUIT_OPEN_SEC"),
        "PT_RETRY_MAX": os.environ.get("PT_RETRY_MAX"),
        "PT_RETRY_BASE_SEC": os.environ.get("PT_RETRY_BASE_SEC"),
        "CHECKOUT_WHEN_PT_UNAVAILABLE": os.environ.get("CHECKOUT_WHEN_PT_UNAVAILABLE"),
        "LIVE_MYSQL_HOST": os.environ.get("LIVE_MYSQL_HOST"),
    }
    os.environ["PT_CIRCUIT_FAILURE_THRESHOLD"] = "3"
    os.environ["PT_CIRCUIT_OPEN_SEC"] = "60"
    os.environ["PT_RETRY_MAX"] = "1"
    os.environ["PT_RETRY_BASE_SEC"] = "0.01"
    os.environ["CHECKOUT_WHEN_PT_UNAVAILABLE"] = "allow_clone_stale"
    yield
    reset_for_tests()
    for k, v in old.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


def test_retryable_classifies_timeout_dns_refused_http5xx():
    assert is_retryable_error(TimeoutError("timed out"))
    assert is_retryable_error(OSError("Connection refused"))
    assert is_retryable_error(RuntimeError("getaddrinfo failed"))
    assert is_retryable_error(RuntimeError("Name or service not known"))
    assert is_retryable_error(RuntimeError("HTTP 500: boom"))
    assert is_retryable_error(RuntimeError("HTTP 503"))
    assert not is_retryable_error(CircuitOpenError("open"))
    assert not is_retryable_error(ValueError("malformed json"))


def test_circuit_opens_after_threshold_and_fails_fast():
    calls = {"n": 0}

    def boom():
        calls["n"] += 1
        raise TimeoutError("simulated timeout")

    with pytest.raises(TimeoutError):
        call_with_retry(boom, label="sim_timeout", max_attempts=1)
    with pytest.raises(TimeoutError):
        call_with_retry(boom, label="sim_timeout", max_attempts=1)
    with pytest.raises(TimeoutError):
        call_with_retry(boom, label="sim_timeout", max_attempts=1)

    status = pts.pt_source_status()
    assert status["circuit_state"] == "open"

    before = calls["n"]
    with pytest.raises(CircuitOpenError):
        call_with_retry(boom, label="sim_timeout", max_attempts=1)
    assert calls["n"] == before  # fail fast — no further PT hits


def test_connection_refused_opens_circuit():
    def refused():
        raise OSError(61, "Connection refused")

    for _ in range(3):
        with pytest.raises(OSError):
            call_with_retry(refused, label="sim_refused", max_attempts=1)
    assert pts.pt_source_status()["circuit_state"] == "open"


def test_dns_failure_opens_circuit():
    def dns():
        raise OSError("nodename nor servname provided, or not known")

    for _ in range(3):
        with pytest.raises(OSError):
            call_with_retry(dns, label="sim_dns", max_attempts=1)
    assert pts.pt_source_status()["circuit_state"] == "open"


def test_http_500_classified_and_trips_circuit():
    def http500():
        raise RuntimeError("HTTP 500: internal")

    for _ in range(3):
        with pytest.raises(RuntimeError):
            call_with_retry(http500, label="sim_500", max_attempts=1)
    assert pts.pt_source_status()["circuit_state"] == "open"


def test_recovery_half_open_then_closed():
    import time as _time

    os.environ["PT_CIRCUIT_OPEN_SEC"] = "1"
    for _ in range(3):
        pts.record_pt_failure(TimeoutError("t"))
    assert pts.pt_source_status()["circuit_state"] == "open"

    # Force half-open window elapsed
    with patch.object(pts, "_opened_at", _time.time() - 5):
        assert pts.allow_pt_call() is True
        assert pts.pt_source_status()["circuit_state"] == "half_open"
        pts.record_pt_success()
    assert pts.pt_source_status()["circuit_state"] == "closed"


def test_empty_meta_overwrite_refused():
    assert refuse_empty_meta_overwrite([1, 2, 3], []) is True
    assert refuse_empty_meta_overwrite([1], [{"post_id": 1, "meta_key": "_price", "meta_value": "1"}]) is False
    assert refuse_empty_meta_overwrite([], []) is False


def test_empty_term_overwrite_refused():
    assert refuse_empty_term_overwrite([10], []) is True
    assert refuse_empty_term_overwrite([10], [{"object_id": 10, "term_taxonomy_id": 1}]) is False


def test_replace_meta_skips_delete_on_empty_rows():
    class FakeCur:
        def __init__(self):
            self.executed = []

        def execute(self, sql, args=None):
            self.executed.append(("execute", sql, args))

        def executemany(self, sql, rows):
            self.executed.append(("executemany", sql, rows))

    cur = FakeCur()
    n = _replace_meta_for_products(cur, "wp_", [101, 102], ("_price",), [])
    assert n == 0
    assert cur.executed == []  # no DELETE of good clone data


def test_replace_meta_writes_when_rows_present():
    class FakeCur:
        def __init__(self):
            self.executed = []

        def execute(self, sql, args=None):
            self.executed.append(("execute", sql[:40], args))

        def executemany(self, sql, rows):
            self.executed.append(("executemany", len(rows)))

    cur = FakeCur()
    rows = [{"post_id": 101, "meta_key": "_price", "meta_value": "9.99"}]
    n = _replace_meta_for_products(cur, "wp_", [101], ("_price",), rows)
    assert n == 1
    assert any(op[0] == "execute" for op in cur.executed)
    assert any(op[0] == "executemany" for op in cur.executed)


def test_checkout_allow_clone_stale_during_outage():
    os.environ["LIVE_MYSQL_HOST"] = "pt.example.invalid"
    os.environ["CHECKOUT_WHEN_PT_UNAVAILABLE"] = "allow_clone_stale"
    for _ in range(3):
        pts.record_pt_failure(TimeoutError("t"))
    policy = checkout_policy()
    assert policy["allow"] is True
    assert policy["inventory_confirmed"] is False
    assert policy["price_source"] == "clone_stale"
    assert assert_checkout_allowed()["allow"] is True


def test_checkout_reject_policy_blocks():
    os.environ["LIVE_MYSQL_HOST"] = "pt.example.invalid"
    os.environ["CHECKOUT_WHEN_PT_UNAVAILABLE"] = "reject"
    for _ in range(3):
        pts.record_pt_failure(TimeoutError("t"))
    policy = checkout_policy()
    assert policy["allow"] is False
    with pytest.raises(ValueError, match="temporarily unavailable"):
        assert_checkout_allowed()


def test_checkout_healthy_when_circuit_closed():
    os.environ["LIVE_MYSQL_HOST"] = "pt.example.invalid"
    pts.record_pt_success()
    policy = checkout_policy()
    assert policy["allow"] is True
    assert policy["inventory_confirmed"] is True
    assert policy["price_source"] == "clone_synced"


def test_mark_sync_skipped_preserves_catalog_contract():
    result = mark_sync_skipped("PT source circuit open")
    assert result["ok"] is False
    assert result["skipped"] is True
    assert result["stale_if_error"] is True


def test_malformed_json_not_retried_endlessly():
    calls = {"n": 0}

    def bad_json():
        calls["n"] += 1
        raise ValueError("Expecting value: line 1 column 1 (char 0)")

    with pytest.raises(ValueError):
        call_with_retry(bad_json, label="sim_json", max_attempts=5)
    assert calls["n"] == 1  # non-retryable — single attempt


def test_partial_empty_product_batch_does_not_wipe():
    """Simulated partial/empty meta response must not clear clone prices."""
    assert refuse_empty_meta_overwrite([1, 2, 3, 4, 5], []) is True


def test_connect_live_respects_circuit(monkeypatch):
    import live_mysql

    os.environ["LIVE_MYSQL_HOST"] = "127.0.0.1"
    os.environ["LIVE_MYSQL_USER"] = "u"
    os.environ["LIVE_MYSQL_PASSWORD"] = "p"
    os.environ["LIVE_MYSQL_DATABASE"] = "d"
    for _ in range(3):
        pts.record_pt_failure(TimeoutError("t"))
    assert pts.pt_source_status()["circuit_state"] == "open"

    with pytest.raises(CircuitOpenError):
        live_mysql.connect_live(read_only=True)


def test_pt_source_status_has_no_secrets():
    os.environ["LIVE_MYSQL_PASSWORD"] = "super-secret-password"
    status = pts.pt_source_status()
    blob = str(status)
    assert "super-secret-password" not in blob
    assert "durable_fallback" in status
    assert status["redis_is_durable"] is False
