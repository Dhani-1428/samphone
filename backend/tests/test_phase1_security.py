"""Phase 1 regression tests. No network, no database, no live payments."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import inspect

import pytest
import stripe
from fastapi import HTTPException

from security_hardening import (
    GENERIC_AUTH_FAILURE,
    admin_password_ok,
    assert_admin_lockout,
    clear_admin_lockout,
    credentials_match,
    record_admin_failure,
    reject_public_clerk_bootstrap,
    verify_woo_webhook_signature,
)
from services.shipment_service import require_shipment_access, user_can_access_order
import stripe_service


class _Orders:
    def __init__(self, rows: dict):
        self.rows = rows

    def get_admin_order(self, order_id: str):
        return self.rows.get(order_id)


class _Bag:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


def test_admin_failure_message_is_generic():
    assert GENERIC_AUTH_FAILURE == "Incorrect email or password"
    assert "@" not in GENERIC_AUTH_FAILURE
    assert admin_password_ok("nobody@example.com", "wrong-password", "admin@example.com", "correct-password") is False
    assert admin_password_ok("admin@example.com", "wrong-password", "admin@example.com", "correct-password") is False
    assert admin_password_ok("admin@example.com", "correct-password", "admin@example.com", "correct-password") is True
    assert admin_password_ok("admin@example.com", "correct-password", "admin@example.com", "") is False


def test_credentials_match_rejects_different_lengths():
    assert credentials_match("short", "much-longer-secret") is False
    assert credentials_match("same-secret", "same-secret") is True
    assert credentials_match("same-secret", "same-secres") is False


def test_admin_inbox_locks_after_five_failures():
    email = "phase1-lock@example.com"
    clear_admin_lockout(email)
    try:
        for _ in range(4):
            record_admin_failure(email)
        assert_admin_lockout(email)
        record_admin_failure(email)
        with pytest.raises(HTTPException) as exc:
            assert_admin_lockout(email)
        assert exc.value.status_code == 429
    finally:
        clear_admin_lockout(email)


def test_public_clerk_bootstrap_does_not_create_a_user():
    with pytest.raises(HTTPException) as short:
        reject_public_clerk_bootstrap("shopper@example.com", "short")
    assert short.value.status_code == 400
    with pytest.raises(HTTPException) as closed:
        reject_public_clerk_bootstrap("shopper@example.com", "long-enough-password")
    assert closed.value.status_code == 403
    assert "Forgot password" in str(closed.value.detail)
    assert "created" not in str(closed.value.detail).lower()


def test_woo_webhook_fails_closed():
    body = b'{"id":1,"status":"processing"}'
    with pytest.raises(HTTPException) as missing:
        verify_woo_webhook_signature(body, "", "")
    assert missing.value.status_code == 503
    secret = "phase1-woo-test-secret"
    with pytest.raises(HTTPException) as bad:
        verify_woo_webhook_signature(body, "not-a-signature", secret)
    assert bad.value.status_code == 401
    good = base64.b64encode(hmac.new(secret.encode("utf-8"), body, hashlib.sha256).digest()).decode("ascii")
    verify_woo_webhook_signature(body, good, secret)


def test_shipment_owner_cannot_read_another_customers_order():
    order = {
        "id": "ord-1",
        "user_id": "user-a",
        "customer_email": "a@example.com",
        "status": "order_placed",
    }
    db = _Orders({"ord-1": order})

    async def _run():
        with pytest.raises(HTTPException) as exc:
            await require_shipment_access(
                "ord-1",
                {"id": "user-b", "email": "b@example.com", "role": "customer"},
                write=False,
                missing_detail="Shipment not found",
                app_db=db,
            )
        assert exc.value.status_code == 404
        owned = await require_shipment_access(
            "ord-1",
            {"id": "user-a", "email": "a@example.com", "role": "customer"},
            write=False,
            missing_detail="Shipment not found",
            app_db=db,
        )
        assert owned["id"] == "ord-1"
        with pytest.raises(HTTPException) as cancelled:
            await require_shipment_access(
                "ord-1",
                {"id": "user-a", "email": "a@example.com", "role": "customer"},
                write=True,
                missing_detail="Order not found",
                app_db=_Orders({"ord-1": {**order, "status": "cancelled"}}),
            )
        assert cancelled.value.status_code == 404
        admin = await require_shipment_access(
            "ord-1",
            {"id": "admin-1", "email": "admin@example.com", "role": "admin"},
            write=True,
            missing_detail="Order not found",
            app_db=_Orders({"ord-1": {**order, "status": "cancelled"}}),
        )
        assert admin["user_id"] == "user-a"

    asyncio.run(_run())


def test_woo_guest_order_matches_email_not_customer_zero():
    woo = {"id": "wc-9", "user_id": "0", "customer_email": "a@example.com", "status": "order_placed"}
    assert user_can_access_order(woo, {"id": "app-1", "email": "a@example.com", "role": "customer"})
    assert not user_can_access_order(woo, {"id": "0", "email": "other@example.com", "role": "customer"})
    assert not user_can_access_order(woo, {"id": "app-2", "email": "b@example.com", "role": "customer"})


def _intent(**kwargs):
    base = dict(
        id="pi_phase1",
        status="succeeded",
        amount=1000,
        currency="eur",
        metadata={"user_id": "user-a", "customer_email": "a@example.com"},
        latest_charge=_Bag(payment_method_details=_Bag(type="card")),
        payment_method=_Bag(type="card"),
        payment_method_types=["card"],
    )
    base.update(kwargs)
    return _Bag(**base)


@pytest.fixture
def stripe_key():
    previous = stripe.api_key
    stripe.api_key = "sk_test_phase1_not_a_live_key"
    try:
        yield
    finally:
        stripe.api_key = previous


def test_card_payment_requires_owner_and_succeeded(monkeypatch, stripe_key):
    monkeypatch.setattr(stripe.PaymentIntent, "retrieve", lambda *args, **kwargs: _intent())
    assert stripe_service.verify_stripe_payment("pi_card", 10.0, owner_email="a@example.com", owner_user_id="user-a")
    assert not stripe_service.verify_stripe_payment("pi_card", 10.0, owner_email="b@example.com", owner_user_id="user-b")
    monkeypatch.setattr(
        stripe.PaymentIntent,
        "retrieve",
        lambda *args, **kwargs: _intent(status="processing"),
    )
    assert not stripe_service.verify_stripe_payment("pi_card", 10.0, owner_email="a@example.com", owner_user_id="user-a")
    assert not stripe_service.verify_stripe_payment("pi_card", 10.0)


def test_mbway_and_multibanco_processing_require_owner(monkeypatch, stripe_key):
    monkeypatch.setattr(
        stripe.PaymentIntent,
        "retrieve",
        lambda *args, **kwargs: _intent(
            status="processing",
            latest_charge=_Bag(payment_method_details=_Bag(type="mb_way")),
            payment_method=_Bag(type="mb_way"),
            payment_method_types=["mb_way", "card"],
        ),
    )
    assert stripe_service.verify_stripe_payment("pi_mb", 10.0, owner_email="a@example.com", owner_user_id="user-a")
    assert not stripe_service.verify_stripe_payment("pi_mb", 10.0, owner_email="b@example.com", owner_user_id="user-b")
    monkeypatch.setattr(
        stripe.PaymentIntent,
        "retrieve",
        lambda *args, **kwargs: _intent(
            status="processing",
            latest_charge=_Bag(payment_method_details=_Bag(type="multibanco")),
            payment_method=_Bag(type="multibanco"),
            payment_method_types=["multibanco", "card"],
        ),
    )
    assert stripe_service.verify_stripe_payment("pi_mb_ref", 10.0, owner_email="a@example.com", owner_user_id="user-a")
    monkeypatch.setattr(
        stripe.PaymentIntent,
        "retrieve",
        lambda *args, **kwargs: _intent(
            status="processing",
            latest_charge=None,
            payment_method=None,
            payment_method_types=["card", "mb_way", "multibanco"],
        ),
    )
    assert not stripe_service.verify_stripe_payment(
        "pi_unknown", 10.0, owner_email="a@example.com", owner_user_id="user-a"
    )


def test_checkout_session_ownership_for_each_method(monkeypatch, stripe_key):
    def session(**kwargs):
        base = dict(
            currency="eur",
            amount_total=1000,
            metadata={"user_id": "user-a", "customer_email": "a@example.com"},
            payment_status="paid",
            status="complete",
            payment_intent=_intent(),
        )
        base.update(kwargs)
        return _Bag(**base)

    monkeypatch.setattr(stripe.checkout.Session, "retrieve", lambda *args, **kwargs: session())
    assert stripe_service.verify_stripe_payment("cs_card", 10.0, owner_email="a@example.com", owner_user_id="user-a")
    assert not stripe_service.verify_stripe_payment("cs_card", 10.0, owner_email="b@example.com", owner_user_id="user-b")

    monkeypatch.setattr(
        stripe.checkout.Session,
        "retrieve",
        lambda *args, **kwargs: session(payment_status="unpaid", status="complete", payment_intent=None),
    )
    assert not stripe_service.verify_stripe_payment("cs_open", 10.0, owner_email="a@example.com", owner_user_id="user-a")

    delayed = _intent(
        status="processing",
        latest_charge=_Bag(payment_method_details=_Bag(type="mb_way")),
        payment_method=_Bag(type="mb_way"),
    )
    monkeypatch.setattr(
        stripe.checkout.Session,
        "retrieve",
        lambda *args, **kwargs: session(payment_status="unpaid", payment_intent=delayed),
    )
    assert stripe_service.verify_stripe_payment("cs_mbway", 10.0, owner_email="a@example.com", owner_user_id="user-a")

    card_processing = _intent(status="processing")
    monkeypatch.setattr(
        stripe.checkout.Session,
        "retrieve",
        lambda *args, **kwargs: session(payment_status="unpaid", payment_intent=card_processing),
    )
    assert not stripe_service.verify_stripe_payment(
        "cs_card_processing", 10.0, owner_email="a@example.com", owner_user_id="user-a"
    )

    ref = _intent(
        status="succeeded",
        latest_charge=_Bag(payment_method_details=_Bag(type="multibanco")),
        payment_method=_Bag(type="multibanco"),
    )
    monkeypatch.setattr(
        stripe.checkout.Session,
        "retrieve",
        lambda *args, **kwargs: session(payment_status="paid", payment_intent=ref),
    )
    assert stripe_service.verify_stripe_payment("cs_ref", 10.0, owner_email="a@example.com", owner_user_id="user-a")
    monkeypatch.setattr(
        stripe.checkout.Session,
        "retrieve",
        lambda *args, **kwargs: session(currency="usd"),
    )
    assert not stripe_service.verify_stripe_payment("cs_usd", 10.0, owner_email="a@example.com", owner_user_id="user-a")


def test_email_metadata_does_not_override_a_different_user_id(monkeypatch, stripe_key):
    monkeypatch.setattr(
        stripe.PaymentIntent,
        "retrieve",
        lambda *args, **kwargs: _intent(metadata={"customer_email": "a@example.com"}),
    )
    assert stripe_service.verify_stripe_payment("pi_email", 10.0, owner_email="a@example.com", owner_user_id="user-a")
    monkeypatch.setattr(
        stripe.PaymentIntent,
        "retrieve",
        lambda *args, **kwargs: _intent(metadata={"user_id": "user-a", "customer_email": "b@example.com"}),
    )
    assert not stripe_service.verify_stripe_payment(
        "pi_mismatch", 10.0, owner_email="b@example.com", owner_user_id="user-b"
    )


def test_routes_keep_registration_and_apply_phase1_guards():
    import os

    # Let the suite import the app without a live environment file.
    # load_dotenv(override=True) still wins when a local .env is present.
    os.environ.setdefault("JWT_SECRET", "phase1-test-secret-not-used-for-login-32")
    os.environ.setdefault("JWT_ALGORITHM", "HS256")
    os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
    os.environ.setdefault("USE_MEMORY", "1")
    os.environ.setdefault("USE_APP_MYSQL", "0")
    os.environ.setdefault("USE_CATALOG_MYSQL", "0")
    os.environ.setdefault("USE_WOOCOMMERCE", "0")
    os.environ.setdefault("SYNC_CATALOG_ON_STARTUP", "0")

    import server

    admin_src = inspect.getsource(server.admin_login)
    login_src = inspect.getsource(server.login)
    bootstrap_src = inspect.getsource(server.clerk_bootstrap)
    stock_src = inspect.getsource(server.purchase_stock)
    woo_src = inspect.getsource(server.woocommerce_order_webhook)
    order_src = inspect.getsource(server.create_order)
    register_src = inspect.getsource(server.register)
    sync_src = inspect.getsource(server.clerk_sync)

    assert "Wrong admin email" not in admin_src
    assert "Incorrect admin password" not in admin_src
    assert "_assert_account_lock" in admin_src
    assert admin_src.index("_assert_account_lock") < admin_src.index("admin_password_ok")
    assert admin_src.index("admin_password_ok") < admin_src.index("clear_admin_lockout")
    assert "login_lockout.clear" not in admin_src
    admin_branch = login_src.split("if is_admin_email", 1)[1].split("elif guest_login", 1)[0]
    assert "_assert_account_lock" in admin_branch
    assert "clear" not in admin_branch

    assert "api.clerk.com" not in bootstrap_src
    assert "reject_public_clerk_bootstrap" in bootstrap_src
    assert "v1/users" not in bootstrap_src
    # Anti-enumeration: register must not leak "already registered" vs reserved inbox.
    assert "Unable to register with this email" in register_src
    assert "Email already registered" not in register_src
    assert "insert_user" in register_src
    assert "clerk_bootstrap" not in register_src
    assert "Verify Clerk session" in sync_src

    assert "get_current_admin" in stock_src
    assert "get_current_user" not in stock_src
    # Woo order webhook inlines HMAC verify (fail-closed when secret unset).
    assert "hmac.compare_digest" in woo_src
    assert "WooCommerce webhook secret is not configured" in woo_src
    assert "Invalid WooCommerce webhook signature" in woo_src
    assert "if secret:" not in woo_src
    assert "owner_email" in order_src
    assert "owner_user_id" in order_src
    assert "resolve_canonical_payment" in order_src
    assert "reserve_stripe_payment" in order_src

    from shipments_api import register_shipment_routes

    routes = inspect.getsource(register_shipment_routes)
    create = routes.split("async def create_shipment", 1)[1].split("async def close_day", 1)[0]
    close = routes.split("async def close_day", 1)[1].split("async def get_shipment", 1)[0]
    assert "require_shipment_access" in create
    assert routes.count("require_shipment_access") >= 3
    assert "get_current_admin" in close
    assert "require_shipment_access" not in close
