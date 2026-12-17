"""Stage 2B: Clerk account-linking security (guest allowlist / binding / takeover)."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from fastapi import HTTPException

os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("CLERK_ACCOUNT_LINKING_ENABLED", "1")
os.environ.setdefault("CLERK_ACCOUNT_LINKING_POLICY", "strict")
os.environ.setdefault("CLERK_LINK_ALLOW_MEMORY", "1")
os.environ.setdefault("CLERK_LINK_REQUIRE_REDIS", "0")
os.environ.setdefault("REQUIRE_EMAIL_VERIFICATION", "1")
os.environ.setdefault("EMAIL_VERIFY_ALLOW_MEMORY", "1")
os.environ.setdefault("EMAIL_VERIFY_REQUIRE_REDIS", "0")
os.environ.setdefault("EMAIL_VERIFY_OTP_PEPPER", "test-pepper-stage2b-clerk-link-32chxx")

import clerk_account_linking as cal
import email_verification as ev


@pytest.fixture(autouse=True)
def _clean():
    cal.clear_test_state()
    ev.clear_test_state()
    os.environ["CLERK_ACCOUNT_LINKING_POLICY"] = "strict"
    os.environ["CLERK_LINK_ALLOW_MEMORY"] = "1"
    os.environ["CLERK_LINK_REQUIRE_REDIS"] = "0"
    yield
    cal.clear_test_state()
    ev.clear_test_state()


def _clerk(
    *,
    email: str,
    clerk_id: str = "user_test_1",
    verified: bool = True,
    synthetic: bool = False,
    phone: str = "",
) -> dict:
    return {
        "email": email,
        "clerk_id": clerk_id,
        "email_verified": verified and not synthetic,
        "synthetic_phone_email": synthetic,
        "phone": phone,
        "name": "Test",
        "sid": "sess_test",
        "unsafe_metadata": {},
    }


def test_matching_verified_email_allows_auto_verify():
    decision = cal.resolve_link_identity(
        _clerk(email="owner@example.com", verified=True),
        body_email="owner@example.com",
    )
    assert decision.account_email == "owner@example.com"
    assert decision.remapped is False
    policy = cal.assert_session_email_ownership(
        decision, {"email": "owner@example.com", "emailVerified": False}
    )
    assert policy["allow_auto_verify"] is True
    assert policy.get("force_otp") is False


def test_mismatched_body_email_rejected():
    with pytest.raises(HTTPException) as exc:
        cal.resolve_link_identity(
            _clerk(email="owner@example.com"),
            body_email="attacker@example.com",
        )
    assert exc.value.status_code == 400


def test_unverified_email_forces_otp_path():
    decision = cal.resolve_link_identity(
        _clerk(email="new@example.com", verified=False),
    )
    policy = cal.assert_session_email_ownership(
        decision, {"email": "new@example.com", "emailVerified": False}
    )
    assert policy["allow_auto_verify"] is False
    assert policy.get("force_otp") is False  # OTP via _issue_app_token_or_verification


def test_existing_account_takeover_via_guest_remap_blocked():
    """Phone match must NOT open JWT for a different allowlisted inbox."""
    allow = {
        "email": "victim@example.com",
        "phone": "+351920197514",
        "name": "Victim",
    }

    def fake_match(*, email: str = "", phone: str = ""):
        digits = "".join(ch for ch in phone if ch.isdigit())
        if digits.endswith("920197514") or email.lower() == "victim@example.com":
            return allow
        return None

    synthetic = "351920197514@phone.users.samphone.cloud"
    with patch("wholesale.match_temporary_clerk_b2c", side_effect=fake_match):
        decision = cal.resolve_link_identity(
            _clerk(
                email=synthetic,
                clerk_id="user_attacker",
                verified=False,
                synthetic=True,
                phone="+351920197514",
            ),
            body_phone="+351920197514",
        )
    assert decision.guest_b2c is True
    assert decision.remapped is False
    assert decision.account_email == synthetic
    # Even if an existing victim row is already verified, ownership gate refuses JWT.
    with pytest.raises(HTTPException) as exc:
        cal.assert_session_email_ownership(
            decision,
            {"email": "victim@example.com", "emailVerified": True},
        )
    assert exc.value.status_code == 403


def test_duplicate_clerk_identity_blocked():
    d1 = cal.resolve_link_identity(_clerk(email="a@example.com", clerk_id="user_dup"))
    cal.bind_clerk_identity(d1)
    d2 = cal.resolve_link_identity(
        _clerk(email="b@example.com", clerk_id="user_dup"),
    )
    with pytest.raises(HTTPException) as exc:
        cal.assert_bindings_allow(d2, None)
    assert exc.value.status_code == 403


def test_concurrent_account_linking_blocked():
    d = cal.resolve_link_identity(_clerk(email="race@example.com", clerk_id="user_race"))
    cal.acquire_link_lock(d.clerk_id, d.account_email)
    try:
        with pytest.raises(HTTPException) as exc:
            cal.acquire_link_lock(d.clerk_id, d.account_email)
        assert exc.value.status_code == 409
    finally:
        cal.release_link_lock(d.clerk_id, d.account_email)

    # Parallel contenders: only one lock holder.
    results: list[str] = []

    def attempt():
        try:
            cal.acquire_link_lock("user_parallel", "parallel@example.com")
            results.append("got")
            return "got"
        except HTTPException as exc:
            results.append(f"err{exc.status_code}")
            return f"err{exc.status_code}"

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: attempt(), range(4)))
    assert results.count("got") == 1
    assert results.count("err409") == 3
    cal.release_link_lock("user_parallel", "parallel@example.com")


def test_guest_account_conversion_preserves_wholesale():
    decision = cal.resolve_link_identity(
        _clerk(email="dealer@example.com", phone="+351920197514"),
    )
    # Force guest hint
    decision = cal.LinkDecision(
        account_email=decision.account_email,
        clerk_id=decision.clerk_id,
        clerk_email=decision.clerk_email,
        email_verified_by_clerk=decision.email_verified_by_clerk,
        synthetic_phone_email=False,
        guest_b2c=True,
        guest_display_name="Guest",
        guest_phone="+351920197514",
        remapped=False,
        reason="test",
    )
    existing = {
        "email": "dealer@example.com",
        "accountType": "b2b",
        "wholesaleStatus": "approved",
        "isWholesale": True,
        "businessName": "Dealer Lda",
        "vatNumber": "PT123",
        "role": "customer",
    }
    updates = cal.guest_updates_for_existing(existing, decision)
    assert updates == {}


def test_guest_new_b2c_hint_same_email_ok():
    allow = {"email": "shopper@example.com", "phone": "+351920306889", "name": "STS"}

    def fake_match(*, email: str = "", phone: str = ""):
        if email.lower() == "shopper@example.com":
            return allow
        return None

    with patch("wholesale.match_temporary_clerk_b2c", side_effect=fake_match):
        decision = cal.resolve_link_identity(
            _clerk(email="shopper@example.com", clerk_id="user_shopper", verified=True),
        )
    assert decision.guest_b2c is True
    assert decision.account_email == "shopper@example.com"
    assert decision.remapped is False
    updates = cal.guest_updates_for_existing(
        {"email": "shopper@example.com", "accountType": "b2c", "role": "customer"},
        decision,
    )
    assert updates.get("accountType") == "b2c"


def test_email_change_after_linking_blocked():
    d1 = cal.resolve_link_identity(_clerk(email="stable@example.com", clerk_id="user_stable"))
    cal.bind_clerk_identity(d1)
    # Same Clerk id presenting a different primary email after "change".
    d2 = cal.resolve_link_identity(
        _clerk(email="changed@example.com", clerk_id="user_stable", verified=True),
    )
    with pytest.raises(HTTPException) as exc:
        cal.assert_bindings_allow(d2, {"email": "changed@example.com"})
    assert exc.value.status_code == 403


def test_synthetic_phone_never_auto_verifies():
    decision = cal.resolve_link_identity(
        _clerk(
            email="351900000000@phone.users.samphone.cloud",
            clerk_id="user_phone",
            verified=True,  # even if flag wrongly set
            synthetic=True,
            phone="+351900000000",
        ),
    )
    policy = cal.assert_session_email_ownership(
        decision,
        {
            "email": "351900000000@phone.users.samphone.cloud",
            "emailVerified": True,
        },
    )
    assert policy["allow_auto_verify"] is False
    assert policy["force_otp"] is True


def test_body_phone_cannot_select_allowlist():
    allow = {"email": "shopper@example.com", "phone": "+15550001111", "name": "S"}

    def fake_match(*, email: str = "", phone: str = ""):
        digits = "".join(ch for ch in phone if ch.isdigit())
        if digits == "15550001111":
            return allow
        return None

    with patch("wholesale.match_temporary_clerk_b2c", side_effect=fake_match):
        # No verified Clerk phone → no guest match even with body_phone.
        decision = cal.resolve_link_identity(
            _clerk(
                email="999@phone.users.samphone.cloud",
                clerk_id="user_x",
                synthetic=True,
                phone="",
            ),
            body_phone="+15550001111",
        )
    assert decision.guest_b2c is False


def test_silent_reassign_of_bound_email_blocked():
    d1 = cal.resolve_link_identity(_clerk(email="bound@example.com", clerk_id="user_a"))
    cal.bind_clerk_identity(d1)
    d2 = cal.resolve_link_identity(_clerk(email="bound@example.com", clerk_id="user_b"))
    with pytest.raises(HTTPException) as exc:
        cal.assert_bindings_allow(d2, {"email": "bound@example.com"})
    assert exc.value.status_code == 403
