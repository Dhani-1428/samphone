"""Stage 3A security review: VAT change, overrides, VIES fail-safe, concurrency."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from fastapi import HTTPException

os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("VAT_VERIFICATION_ENABLED", "1")
os.environ.setdefault("VAT_VIES_ENABLED", "1")

import vat_verification as vv


@pytest.fixture(autouse=True)
def _clean():
    vv.clear_test_state()
    yield
    vv.clear_test_state()


def test_same_vat_normalized_does_not_count_as_change():
    assert vv.vat_values_equal("PT 502 757 191", "pt502757191")
    assert not vv.vat_values_equal("PT502757191", "PT509000000")


def test_approved_dealer_vat_change_requires_repend():
    user = {
        "vatNumber": "PT502757191",
        "wholesaleStatus": "approved",
        "isWholesale": True,
    }
    assert vv.wholesale_must_repend_on_vat_change(user, "PT509123456") is True
    assert vv.wholesale_must_repend_on_vat_change(user, "PT 502757191") is False
    demote = vv.demote_wholesale_for_vat_change()
    assert demote["isWholesale"] is False
    assert demote["wholesaleStatus"] == "pending"


def test_pending_dealer_vat_change_does_not_force_extra_demote_flag():
    user = {"vatNumber": "PT502757191", "wholesaleStatus": "pending", "isWholesale": False}
    # Still "changed" but must_repend is False for pending (already pending).
    assert vv.wholesale_must_repend_on_vat_change(user, "PT509123456") is False


def test_admin_override_restricted_and_audited():
    user = {
        "vatNumber": "PT502757191",
        "vatVerificationStatus": vv.STATUS_VIES_INVALID,
    }
    ok, _ = vv.can_admin_approve_wholesale(user, allow_override=False)
    assert ok is False
    ok2, reason = vv.can_admin_approve_wholesale(user, allow_override=True)
    assert ok2 is True and reason == "override"
    row = vv.audit_admin_vat_override(
        admin_id="admin-1",
        user_id="user-1",
        vat_normalized="PT502757191",
        previous_status=vv.STATUS_VIES_INVALID,
    )
    assert row["event_type"] == "admin_override_approve"
    assert any(e["event_type"] == "admin_override_approve" for e in vv.peek_audit_events())


def test_vies_malformed_xml_fails_closed():
    result = vv._parse_vies_xml("<not>closed")
    assert result.available is False
    assert result.valid is None


def test_vies_empty_body_fails_closed():
    result = vv._parse_vies_xml("   ")
    assert result.available is False


def test_vies_soap_fault_fails_closed():
    xml = """<?xml version="1.0"?>
    <Envelope><Body><Fault><faultstring>MS_UNAVAILABLE</faultstring></Fault></Body></Envelope>"""
    result = vv._parse_vies_xml(xml)
    assert result.available is False
    assert result.valid is not True


def test_vies_http_error_unavailable(monkeypatch):
    class Boom(Exception):
        pass

    def boom(*_a, **_k):
        raise TimeoutError("slow")

    monkeypatch.setattr(vv.urllib.request, "urlopen", boom)
    # Clear inject cache
    vv.clear_test_state()
    result = vv.check_vies("PT", "502757191", normalized="PT502757191")
    assert result.available is False
    assert "Timeout" in result.error or result.error.startswith("vies_")


def test_concurrent_vat_claim_lock():
    vv.acquire_vat_claim_lock("PT502757191")
    try:
        with pytest.raises(HTTPException) as exc:
            vv.acquire_vat_claim_lock("PT502757191")
        assert exc.value.status_code == 409
    finally:
        vv.release_vat_claim_lock("PT502757191")

    results: list[str] = []

    def attempt():
        try:
            vv.acquire_vat_claim_lock("PT509999991")
            results.append("got")
        except HTTPException as e:
            results.append(f"err{e.status_code}")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: attempt(), range(4)))
    assert results.count("got") == 1
    assert results.count("err409") == 3
    vv.release_vat_claim_lock("PT509999991")


def test_verify_never_grants_wholesale_even_when_vies_valid():
    vv.set_test_vies_response("PT502757191", {"available": True, "valid": True, "name": "X"})
    public = vv.verify_vat("PT502757191", call_vies=True).to_public()
    assert public["grantsWholesale"] is False


def test_migration_sql_files_exist_and_are_paired():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "migrations"
    up = (root / "stage3_vat_verification.sql").read_text()
    down = (root / "stage3_vat_verification_rollback.sql").read_text()
    assert "vat_normalized" in up and "vat_verification_events" in up
    assert "DROP TABLE IF EXISTS vat_verification_events" in down
    assert "DROP COLUMN vat_normalized" in down
    # Rollback must not DROP Stage 2 / 2B auth columns.
    assert "DROP COLUMN email_verified" not in down
    assert "DROP COLUMN clerk_id" not in down
