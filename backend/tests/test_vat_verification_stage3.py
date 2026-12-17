"""Stage 3: VAT / NIF format, VIES handling, duplicates, wholesale gate."""
from __future__ import annotations

import os

import pytest
from fastapi import HTTPException

os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("VAT_VERIFICATION_ENABLED", "1")
os.environ.setdefault("VAT_VIES_ENABLED", "1")
os.environ.setdefault("VAT_REQUIRE_VIES_FOR_APPROVE", "0")

import vat_verification as vv


@pytest.fixture(autouse=True)
def _clean():
    vv.clear_test_state()
    os.environ["VAT_VERIFICATION_ENABLED"] = "1"
    os.environ["VAT_VIES_ENABLED"] = "1"
    os.environ["VAT_REQUIRE_VIES_FOR_APPROVE"] = "0"
    yield
    vv.clear_test_state()


def test_portuguese_nif_checksum_valid():
    # Known-valid PT company NIF pattern (checksum verified in-module).
    parse = vv.parse_and_validate_format("PT502757191")
    assert parse.country == "PT"
    assert parse.format_valid and parse.checksum_valid
    bare = vv.parse_and_validate_format("502757191")
    assert bare.normalized == "PT502757191"
    assert bare.format_valid


def test_portuguese_nif_checksum_invalid():
    parse = vv.parse_and_validate_format("PT502757192")
    assert parse.format_valid is False
    assert "checksum" in (parse.format_error or "").lower()


def test_portuguese_nif_bad_first_digit():
    parse = vv.parse_and_validate_format("PT012345678")
    assert parse.format_valid is False


def test_eu_formats_de_nl_it():
    assert vv.parse_and_validate_format("DE123456789").format_valid
    assert vv.parse_and_validate_format("NL123456789B01").format_valid
    # Italian IVA checksum: 00000000000 → check digit 0 is valid for this edge body.
    # Use a clearly invalid length instead:
    bad_it = vv.parse_and_validate_format("IT123")
    assert bad_it.format_valid is False


def test_format_valid_does_not_grant_wholesale():
    vv.set_test_vies_response(
        "PT502757191",
        {"available": True, "valid": True, "name": "ACME LDA", "address": "Lisboa"},
    )
    result = vv.verify_vat("PT502757191", call_vies=True, source="test")
    assert result.status == vv.STATUS_VIES_VALID
    public = result.to_public()
    assert public["grantsWholesale"] is False
    assert public["formatValid"] is True


def test_vies_invalid_blocks_pending_and_approve():
    vv.set_test_vies_response(
        "PT502757191",
        {"available": True, "valid": False},
    )
    result = vv.verify_vat("PT502757191", call_vies=True)
    assert result.status == vv.STATUS_VIES_INVALID
    assert vv.is_vat_strong_enough_for_pending(result) is False
    user = {**vv.user_fields_from_result(result), "vatNumber": "PT502757191"}
    ok, reason = vv.can_admin_approve_wholesale(user)
    assert ok is False
    assert "VIES" in reason or "not registered" in reason.lower()


def test_vies_unavailable_keeps_format_valid_path():
    vv.set_test_vies_response(
        "PT502757191",
        {"available": False, "error": "Timeout"},
    )
    result = vv.verify_vat("PT502757191", call_vies=True)
    assert result.status == vv.STATUS_VIES_UNAVAILABLE
    assert vv.is_vat_strong_enough_for_pending(result) is True
    user = {**vv.user_fields_from_result(result), "vatNumber": "PT502757191"}
    ok, _ = vv.can_admin_approve_wholesale(user)
    assert ok is True  # soft policy — admin may approve after review


def test_duplicate_vat_requires_manual_review():
    vv.set_test_vies_response(
        "PT502757191",
        {"available": True, "valid": True, "name": "ACME"},
    )
    result = vv.verify_vat(
        "PT502757191",
        user_id="user-new",
        duplicate_user_ids=["user-old"],
        call_vies=True,
    )
    assert result.status in {vv.STATUS_DUPLICATE, vv.STATUS_MANUAL_REVIEW}
    user = {**vv.user_fields_from_result(result), "vatNumber": "PT502757191"}
    ok, reason = vv.can_admin_approve_wholesale(user)
    assert ok is False
    ok2, _ = vv.can_admin_approve_wholesale(user, allow_override=True)
    assert ok2 is True


def test_missing_vat_blocks_approve():
    ok, reason = vv.can_admin_approve_wholesale({"accountType": "b2b", "vatNumber": ""})
    assert ok is False
    assert "missing" in reason.lower()


def test_format_only_without_vies():
    result = vv.verify_vat("PT502757191", call_vies=False)
    assert result.status == vv.STATUS_FORMAT_VALID
    assert result.vies is None
    assert result.to_public()["grantsWholesale"] is False


def test_spanish_nif_checksum():
    # 12345678Z is a classic valid ES NIF example
    parse = vv.parse_and_validate_format("ES12345678Z")
    assert parse.country == "ES"
    assert parse.format_valid


def test_audit_events_recorded():
    vv.set_test_vies_response("PT502757191", {"available": True, "valid": True})
    vv.verify_vat("PT502757191", user_id="u1", call_vies=True, source="test")
    events = vv.peek_audit_events()
    assert events
    assert any(e.get("event_type") == "vies_check" for e in events)


def test_require_vies_for_approve_strict():
    os.environ["VAT_REQUIRE_VIES_FOR_APPROVE"] = "1"
    user = {
        "vatNumber": "PT502757191",
        "vatVerificationStatus": vv.STATUS_FORMAT_VALID,
    }
    ok, reason = vv.can_admin_approve_wholesale(user)
    assert ok is False
    assert "VIES" in reason
