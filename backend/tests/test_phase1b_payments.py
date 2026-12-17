"""Phase 1B failure-boundary tests.

Uses an in-memory transactional database. No production connection, no live charge.
"""

from __future__ import annotations

import copy
import threading
from datetime import datetime
from pathlib import Path

import pytest
import stripe
from pymysql.err import IntegrityError

from payment_integrity import (
    DuplicatePaymentError,
    EffectResult,
    PaymentIdError,
    StockStepFailed,
    app_decrement_key,
    apply_catalog_effect,
    claim_webhook_event_row,
    commit_new_order,
    insert_order_row,
    mark_webhook_event_row,
    process_stripe_webhook,
    read_effect_row,
    recover_order_stock,
    set_order_status_row,
    split_payment_ids,
    stripe_restore_key,
    woo_decrement_key,
)
import stripe_service


class _Bag:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class FakeCursor:
    def __init__(self, db: "FakeDB"):
        self.db = db
        self.rowcount = 0
        self._row = None

    def execute(self, sql, params=None):
        self.rowcount, self._row = self.db.execute(sql, params)

    def fetchone(self):
        return self._row

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class FakeDB:
    """One database. begin/commit/rollback are the transaction boundary."""

    def __init__(self):
        self._lock = threading.Lock()
        self._in_txn = False
        self._snapshot = None
        self._autocommit = True
        self.orders = {}
        self.effects = {}
        self.events = {}
        self.stock = {}

    def autocommit(self, value: bool) -> None:
        self._autocommit = bool(value)

    def get_autocommit(self) -> bool:
        return self._autocommit

    def begin(self) -> None:
        if self._in_txn:
            return
        self._lock.acquire()
        self._in_txn = True
        self._snapshot = {
            "orders": copy.deepcopy(self.orders),
            "effects": copy.deepcopy(self.effects),
            "events": copy.deepcopy(self.events),
            "stock": copy.deepcopy(self.stock),
        }

    def commit(self) -> None:
        if not self._in_txn:
            return
        self._snapshot = None
        self._in_txn = False
        self._lock.release()

    def rollback(self) -> None:
        if not self._in_txn:
            return
        self.orders = self._snapshot["orders"]
        self.effects = self._snapshot["effects"]
        self.events = self._snapshot["events"]
        self.stock = self._snapshot["stock"]
        self._snapshot = None
        self._in_txn = False
        self._lock.release()

    def cursor(self):
        return FakeCursor(self)

    def seed_stock(self, wc_id: int, qty: int) -> None:
        self.stock[int(wc_id)] = str(qty)

    def execute(self, sql, params=None):
        if self._in_txn:
            return self._apply(sql, params)
        with self._lock:
            return self._apply(sql, params)

    def _apply(self, sql, params):
        text = " ".join(str(sql).split()).lower()
        params = params or ()
        if "insert into orders" in text:
            return self._insert_order(params)
        if "insert into samphone_stock_effects" in text:
            return self._insert_effect(params)
        if "insert into processed_webhook_events" in text:
            return self._insert_event(params)
        if "from samphone_stock_effects" in text:
            return self._select_effect(params)
        if "from processed_webhook_events" in text:
            return self._select_event(params)
        if text.startswith("update orders set status"):
            return self._update_order(params)
        if "update processed_webhook_events" in text:
            return self._update_event(params, text=text)
        if "as signed) -" in text:
            return self._add_stock(params, sign=-1, guarded=True)
        if "as signed) +" in text:
            return self._add_stock(params, sign=1, guarded=False)
        raise AssertionError(f"unexpected sql: {text[:180]}")

    def _insert_order(self, order):
        pi = order.get("stripe_payment_intent_id")
        if pi:
            for row in self.orders.values():
                if row.get("stripe_payment_intent_id") == pi:
                    raise IntegrityError(1062, "Duplicate entry")
        if order["id"] in self.orders:
            raise IntegrityError(1062, "Duplicate entry")
        self.orders[order["id"]] = dict(order)
        return 1, None

    def _insert_effect(self, params):
        key, direction, lines_json, note = params
        if key in self.effects:
            raise IntegrityError(1062, "Duplicate entry")
        self.effects[key] = {
            "effect_key": key,
            "direction": direction,
            "status": "applied",
            "lines_json": lines_json,
            "quantity_note": note,
        }
        return 1, None

    def _insert_event(self, params):
        # Phase 1B: (provider, event_key, event_type, order_ref)
        # Phase 2:  (provider, event_key, event_type, canonical_object_id,
        #            stripe_created, order_ref, attempt_count) — attempt via VALUES
        if len(params) >= 6:
            provider, event_key, event_type = params[0], params[1], params[2]
            canonical_object_id = params[3]
            stripe_created = params[4]
            order_ref = params[5]
            attempt_count = params[6] if len(params) > 6 else 1
        else:
            provider, event_key, event_type, order_ref = params
            canonical_object_id = None
            stripe_created = None
            attempt_count = 1
        token = (provider, event_key)
        if token in self.events:
            raise IntegrityError(1062, "Duplicate entry")
        self.events[token] = {
            "provider": provider,
            "event_key": event_key,
            "event_type": event_type,
            "status": "processing",
            "order_ref": order_ref,
            "canonical_object_id": canonical_object_id,
            "stripe_created": stripe_created,
            "attempt_count": attempt_count,
            "updated_at": datetime.utcnow(),
        }
        return 1, None

    def _select_effect(self, params):
        row = self.effects.get(params[0])
        return (1, dict(row)) if row else (0, None)

    def _select_event(self, params):
        row = self.events.get((params[0], params[1]))
        return (1, dict(row)) if row else (0, None)

    def _update_order(self, params):
        status, order_id = params
        row = self.orders.get(order_id)
        if not row:
            return 0, None
        row["status"] = status
        return 1, None

    def _update_event(self, params, text: str = ""):
        # Reclaim lease: SET attempt_count... status='processing' (event_type, provider, event_key)
        if "attempt_count" in text and len(params) == 3:
            event_type, provider, event_key = params
            row = self.events.get((provider, event_key))
            if not row:
                return 0, None
            row["attempt_count"] = int(row.get("attempt_count") or 0) + 1
            if event_type:
                row["event_type"] = event_type
            row["status"] = "processing"
            row["last_error"] = ""
            row["updated_at"] = datetime.utcnow()
            return 1, None
        # Fallback reclaim: SET status='processing' (provider, event_key)
        if len(params) == 2 and "status" in text:
            provider, event_key = params
            row = self.events.get((provider, event_key))
            if not row:
                return 0, None
            row["status"] = "processing"
            row["updated_at"] = datetime.utcnow()
            return 1, None
        # Phase 2 mark: (status, order_ref, detail, result_json, last_error, provider, event_key)
        if len(params) >= 7:
            status, order_ref, detail, result_json, last_error, provider, event_key = params[:7]
        else:
            # Phase 1B mark: (status, order_ref, provider, event_key)
            status, order_ref, provider, event_key = params
            detail = ""
            result_json = None
            last_error = ""
        row = self.events.get((provider, event_key))
        if not row:
            return 0, None
        row["status"] = status
        row["updated_at"] = datetime.utcnow()
        if order_ref:
            row["order_ref"] = order_ref
        if detail:
            row["detail"] = detail
        if result_json is not None:
            row["result_json"] = result_json
        if last_error:
            row["last_error"] = last_error
        return 1, None

    def _add_stock(self, params, *, sign: int, guarded: bool):
        if guarded:
            qty, post_id, minimum = params
            current = int(self.stock.get(int(post_id), "0")) if int(post_id) in self.stock else None
            if current is None or current < int(minimum):
                return 0, None
            self.stock[int(post_id)] = str(current + (sign * int(qty)))
            return 1, None
        qty, post_id = params
        if int(post_id) not in self.stock:
            return 0, None
        current = int(self.stock[int(post_id)])
        self.stock[int(post_id)] = str(current + (sign * int(qty)))
        return 1, None


def _order(order_id="ord-1", pi="pi_1", method="card"):
    return {
        "id": order_id,
        "order_number": "SP100",
        "user_id": "user-a",
        "customer_email": "a@example.com",
        "customer_name": "A",
        "items": [{"product_id": "11", "quantity": 1}],
        "subtotal": 10.0,
        "full_name": "A Shopper",
        "phone": "910000000",
        "address": "Rua 1",
        "city": "Lisboa",
        "postal_code": "1000-001",
        "payment_method": method,
        "stripe_payment_intent_id": pi,
        "stripe_checkout_session_id": None,
        "language": "en",
        "status": "payment_claimed",
    }


def _lines(qty=1, wc_id=11):
    return [{"wc_id": wc_id, "quantity": qty}]


class World:
    def __init__(self, stock=5):
        self.app = FakeDB()
        self.catalog = FakeDB()
        self.catalog.seed_stock(11, stock)
        self.decrement_calls = 0

    def claim(self, order):
        insert_order_row(self.app, order)
        return order

    def apply_decrement(self, key, lines):
        self.decrement_calls += 1
        return apply_catalog_effect(
            self.catalog,
            effect_key=key,
            direction="decrement",
            lines=lines,
            meta_table="wp_postmeta",
        )

    def apply_restore(self, key, decrement_key):
        return apply_catalog_effect(
            self.catalog,
            effect_key=key,
            direction="restore",
            lines=[],
            meta_table="wp_postmeta",
            require_applied_key=decrement_key,
        )

    def set_status(self, order_id, status):
        set_order_status_row(self.app, order_id, status)

    def read_effect(self, key):
        return read_effect_row(self.catalog, key)

    def place(self, order, lines=None, **kwargs):
        return commit_new_order(
            order,
            lines if lines is not None else _lines(),
            claim=kwargs.get("claim", self.claim),
            apply_decrement=kwargs.get("apply_decrement", self.apply_decrement),
            set_status=kwargs.get("set_status", self.set_status),
        )

    def recover(self, order, lines=None):
        return recover_order_stock(
            order,
            lines if lines is not None else _lines(),
            apply_decrement=self.apply_decrement,
            apply_restore=self.apply_restore,
            set_status=self.set_status,
            read_effect=self.read_effect,
        )


def _intent(**kwargs):
    base = dict(
        id="pi_phase1b",
        status="succeeded",
        amount=1000,
        currency="eur",
        metadata={"user_id": "user-a", "customer_email": "a@example.com"},
        latest_charge=_Bag(payment_method_details=_Bag(type="card"), amount_refunded=0),
        payment_method=_Bag(type="card"),
        payment_method_types=["card"],
        amount_refunded=0,
    )
    base.update(kwargs)
    return _Bag(**base)


@pytest.fixture
def stripe_key():
    previous = stripe.api_key
    stripe.api_key = "sk_test_phase1b_not_a_live_key"
    try:
        yield
    finally:
        stripe.api_key = previous


def test_one_payment_cannot_create_two_orders():
    world = World()
    first = world.place(_order())
    assert first["status"] == "order_placed"
    assert world.catalog.stock[11] == "4"
    with pytest.raises(DuplicatePaymentError):
        world.place(_order(order_id="ord-2"))
    assert world.catalog.stock[11] == "4"
    assert len(world.app.orders) == 1
    assert world.decrement_calls == 1


def test_pi_and_cs_resolve_to_one_claim(monkeypatch, stripe_key):
    monkeypatch.setattr(stripe.PaymentIntent, "retrieve", lambda *args, **kwargs: _intent(id="pi_same"))

    def session(*args, **kwargs):
        return _Bag(
            currency="eur",
            amount_total=1000,
            metadata={"user_id": "user-a"},
            payment_status="paid",
            status="complete",
            payment_intent=_intent(id="pi_same"),
        )

    monkeypatch.setattr(stripe.checkout.Session, "retrieve", session)
    pi = stripe_service.resolve_canonical_payment("pi_same", 10.0, owner_email="a@example.com", owner_user_id="user-a")
    cs = stripe_service.resolve_canonical_payment("cs_same", 10.0, owner_email="a@example.com", owner_user_id="user-a")
    assert pi.ok and cs.ok
    assert pi.payment_intent_id == cs.payment_intent_id == "pi_same"
    world = World()
    world.place(_order(pi="pi_same", order_id="ord-pi"))
    with pytest.raises(DuplicatePaymentError):
        world.place(_order(pi=cs.payment_intent_id, order_id="ord-cs"))
    assert world.catalog.stock[11] == "4"
    assert world.decrement_calls == 1


def test_refunded_and_partial_refunds_are_rejected_before_claim(monkeypatch, stripe_key):
    world = World()

    def retrieve(*args, **kwargs):
        return _intent(amount_refunded=1, latest_charge=_Bag(amount_refunded=1, payment_method_details=_Bag(type="card")))

    monkeypatch.setattr(stripe.PaymentIntent, "retrieve", retrieve)
    partial = stripe_service.resolve_canonical_payment("pi_part", 10.0, owner_email="a@example.com", owner_user_id="user-a")
    assert partial.ok is False and partial.reason == "refunded"
    monkeypatch.setattr(
        stripe.PaymentIntent,
        "retrieve",
        lambda *args, **kwargs: _intent(amount_refunded=1000, latest_charge=_Bag(amount_refunded=1000, payment_method_details=_Bag(type="card"))),
    )
    full = stripe_service.resolve_canonical_payment("pi_full", 10.0, owner_email="a@example.com", owner_user_id="user-a")
    assert full.ok is False and full.reason == "refunded"
    assert world.decrement_calls == 0
    assert world.app.orders == {}


def test_checkout_session_without_payment_intent_is_rejected(monkeypatch, stripe_key):
    monkeypatch.setattr(
        stripe.checkout.Session,
        "retrieve",
        lambda *args, **kwargs: _Bag(
            currency="eur",
            amount_total=1000,
            metadata={"user_id": "user-a"},
            payment_status="paid",
            status="complete",
            payment_intent=None,
        ),
    )
    resolved = stripe_service.resolve_canonical_payment(
        "cs_nopi", 10.0, owner_email="a@example.com", owner_user_id="user-a"
    )
    assert resolved.ok is False
    assert resolved.reason == "missing_intent"


def test_simultaneous_claims_of_one_payment_decrement_stock_once():
    world = World()
    barrier = threading.Barrier(2)
    results = []

    def worker(order_id):
        barrier.wait()
        try:
            world.place(_order(order_id=order_id))
            results.append("ok")
        except DuplicatePaymentError:
            results.append("duplicate")

    threads = [threading.Thread(target=worker, args=(f"ord-{i}",)) for i in (1, 2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == ["duplicate", "ok"]
    assert world.catalog.stock[11] == "4"
    assert len(world.app.orders) == 1


def test_crash_after_claim_before_stock_keeps_the_payment_and_recovers_once():
    world = World()

    def crash(key, lines):
        raise RuntimeError("crash before stock")

    with pytest.raises(StockStepFailed) as failed:
        world.place(_order(), apply_decrement=crash)
    assert failed.value.stock_applied is False
    assert world.catalog.stock[11] == "5"
    assert app_decrement_key("ord-1") not in world.catalog.effects
    with pytest.raises(DuplicatePaymentError):
        world.place(_order(order_id="ord-2"))
    saved = world.app.orders["ord-1"]
    assert saved["status"] == "payment_claimed"
    first = world.recover(saved)
    second = world.recover({**saved, "status": world.app.orders["ord-1"]["status"]})
    assert first["deducted"] is True
    assert second["deducted"] is False
    assert world.catalog.stock[11] == "4"
    assert world.decrement_calls == 1
    assert len(world.app.orders) == 1


def test_crash_after_stock_before_status_does_not_decrement_again():
    world = World()

    def crash_status(order_id, status):
        raise RuntimeError("crash before status update")

    with pytest.raises(StockStepFailed) as failed:
        world.place(_order(), set_status=crash_status)
    assert failed.value.stock_applied is True
    assert world.catalog.stock[11] == "4"
    assert world.app.orders["ord-1"]["status"] == "payment_claimed"
    calls_after_crash = world.decrement_calls
    recovered = world.recover(world.app.orders["ord-1"])
    assert recovered["deducted"] is False
    assert recovered["reason"] == "status_only"
    assert world.app.orders["ord-1"]["status"] == "order_placed"
    assert world.catalog.stock[11] == "4"
    assert world.decrement_calls == calls_after_crash


def test_cash_on_delivery_allows_many_null_payment_ids_and_rejects_session_as_claim():
    world = World(stock=5)
    world.place(_order(order_id="cod-1", pi=None, method="delivery"))
    world.place(_order(order_id="cod-2", pi=None, method="delivery"))
    assert world.app.orders["cod-1"]["stripe_payment_intent_id"] is None
    assert world.app.orders["cod-2"]["stripe_payment_intent_id"] is None
    assert world.catalog.stock[11] == "3"
    with pytest.raises(PaymentIdError):
        split_payment_ids({"stripe_payment_intent_id": "cs_should_not_claim"})


def test_concurrent_woo_deliveries_and_store_identity():
    catalog = FakeDB()
    catalog.seed_stock(11, 5)
    key_a = woo_decrement_key("www.samphone.pt", 900)
    key_b = woo_decrement_key("shop.example", 900)
    assert key_a != key_b
    assert "delivery" not in key_a

    barrier = threading.Barrier(2)
    results = []

    def deliver():
        barrier.wait()
        results.append(
            apply_catalog_effect(
                catalog,
                effect_key=key_a,
                direction="decrement",
                lines=_lines(),
                meta_table="wp_postmeta",
            )
        )

    threads = [threading.Thread(target=deliver) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert catalog.stock[11] == "4"
    assert sum(1 for item in results if item.applied) == 1
    assert sum(1 for item in results if item.duplicate) == 1

    other = apply_catalog_effect(
        catalog,
        effect_key=key_b,
        direction="decrement",
        lines=_lines(),
        meta_table="wp_postmeta",
    )
    assert other.applied is True
    assert catalog.stock[11] == "3"


def test_insufficient_stock_rolls_back_the_effect_row():
    catalog = FakeDB()
    catalog.seed_stock(11, 0)
    result = apply_catalog_effect(
        catalog,
        effect_key="app:decrement:ord-empty",
        direction="decrement",
        lines=_lines(),
        meta_table="wp_postmeta",
    )
    assert result.insufficient is True
    assert result.applied is False
    assert catalog.effects == {}
    assert catalog.stock[11] == "0"


def _stripe_world(stock=5):
    world = World(stock=stock)
    order = _order()
    world.place(order)
    order["status"] = world.app.orders["ord-1"]["status"]

    def find_order(payment_id):
        for row in world.app.orders.values():
            if row.get("stripe_payment_intent_id") == payment_id or row.get("stripe_checkout_session_id") == payment_id:
                return dict(row)
        return None

    def set_status(order_id, status):
        world.set_status(order_id, status)
        world.app.orders[order_id]["status"] = status

    def claim_event(**kwargs):
        return claim_webhook_event_row(world.app, **kwargs)

    def mark_event(**kwargs):
        mark_webhook_event_row(world.app, **kwargs)

    def run(event):
        return process_stripe_webhook(
            event,
            claim_event=claim_event,
            find_order=find_order,
            set_status=set_status,
            read_effect=world.read_effect,
            apply_restore=world.apply_restore,
            mark_event=mark_event,
        )

    return world, run


def _event(event_id, event_type, obj):
    return {"id": event_id, "type": event_type, "data": {"object": obj}}


def test_concurrent_duplicate_stripe_events_restore_once():
    world, run = _stripe_world()
    assert world.catalog.stock[11] == "4"
    barrier = threading.Barrier(2)
    results = []

    def worker():
        barrier.wait()
        results.append(
            run(_event("evt_same", "payment_intent.payment_failed", {"id": "pi_1"}))
        )

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert world.catalog.stock[11] == "5"
    assert sum(1 for item in results if item.get("restored")) == 1
    replay = run(_event("evt_same", "payment_intent.payment_failed", {"id": "pi_1"}))
    assert replay["duplicate"] is True
    assert world.catalog.stock[11] == "5"


def test_repeated_failure_and_full_refund_restore_once_partial_does_not():
    world, run = _stripe_world()
    failed = run(_event("evt_fail", "payment_intent.payment_failed", {"id": "pi_1"}))
    refunded = run(
        _event(
            "evt_refund",
            "charge.refunded",
            {"payment_intent": "pi_1", "amount": 1000, "amount_refunded": 1000},
        )
    )
    assert failed["restored"] is True
    assert refunded.get("duplicate_restore") is True
    assert world.catalog.stock[11] == "5"
    assert read_effect_row(world.catalog, stripe_restore_key("pi_1"))["status"] == "applied"

    world2, run2 = _stripe_world()
    before = world2.catalog.stock[11]
    partial = run2(
        _event(
            "evt_partial",
            "charge.refunded",
            {"payment_intent": "pi_1", "amount": 1000, "amount_refunded": 100},
        )
    )
    assert partial["partial_refund"] is True
    assert partial["restored"] is False
    assert world2.catalog.stock[11] == before
    assert stripe_restore_key("pi_1") not in world2.catalog.effects
    with pytest.raises(DuplicatePaymentError):
        world2.place(_order(order_id="ord-again"))


def test_restore_without_a_prior_deduction_does_not_create_stock():
    world = World(stock=5)
    insert_order_row(world.app, _order())

    def find_order(payment_id):
        return dict(world.app.orders["ord-1"])

    def run(event):
        return process_stripe_webhook(
            event,
            claim_event=lambda **kwargs: claim_webhook_event_row(world.app, **kwargs),
            find_order=find_order,
            set_status=world.set_status,
            read_effect=world.read_effect,
            apply_restore=world.apply_restore,
            mark_event=lambda **kwargs: mark_webhook_event_row(world.app, **kwargs),
        )

    result = run(_event("evt_early", "payment_intent.payment_failed", {"id": "pi_1"}))
    assert result["reason"] == "no_prior_decrement"
    assert result["restored"] is False
    assert world.catalog.stock[11] == "5"
    assert stripe_restore_key("pi_1") not in world.catalog.effects
    again = run(_event("evt_early_2", "charge.refunded", {"payment_intent": "pi_1", "amount": 1000, "amount_refunded": 1000}))
    assert again["restored"] is False
    assert world.catalog.stock[11] == "5"


def test_restore_attempted_twice_is_unique():
    catalog = FakeDB()
    catalog.seed_stock(11, 5)
    setup = apply_catalog_effect(
        catalog,
        effect_key=app_decrement_key("ord-1"),
        direction="decrement",
        lines=_lines(),
        meta_table="wp_postmeta",
    )
    assert setup.applied is True
    assert catalog.stock[11] == "4"
    key = stripe_restore_key("pi_1")
    # The caller asks to add 9. The applied decrement recorded 1, so only 1 may return.
    first = apply_catalog_effect(
        catalog,
        effect_key=key,
        direction="restore",
        lines=[{"wc_id": 11, "quantity": 9}],
        meta_table="wp_postmeta",
        require_applied_key=app_decrement_key("ord-1"),
    )
    second = apply_catalog_effect(
        catalog,
        effect_key=key,
        direction="restore",
        lines=[{"wc_id": 11, "quantity": 9}],
        meta_table="wp_postmeta",
        require_applied_key=app_decrement_key("ord-1"),
    )
    assert first.applied is True
    assert second.duplicate is True
    assert catalog.stock[11] == "5"


def test_stock_hold_recovery_retries_stock_without_a_second_payment():
    world = World(stock=0)
    held = world.place(_order())
    assert held["status"] == "stock_hold"
    assert world.catalog.effects == {}
    assert len(world.app.orders) == 1
    world.catalog.seed_stock(11, 2)
    first = world.recover(world.app.orders["ord-1"])
    assert first["deducted"] is True
    assert world.catalog.stock[11] == "1"
    second = world.recover(world.app.orders["ord-1"])
    assert second["deducted"] is False
    assert second["reason"] == "not_held"
    assert world.catalog.stock[11] == "1"
    with pytest.raises(DuplicatePaymentError):
        world.place(_order(order_id="ord-2"))
    assert len(world.app.orders) == 1


def test_terminal_order_with_a_late_decrement_restores_once_and_never_deducts():
    world = World(stock=5)
    insert_order_row(world.app, {**_order(), "status": "payment_failed"})
    apply_catalog_effect(
        world.catalog,
        effect_key=app_decrement_key("ord-1"),
        direction="decrement",
        lines=_lines(),
        meta_table="wp_postmeta",
    )
    assert world.catalog.stock[11] == "4"
    calls = world.decrement_calls
    first = world.recover(world.app.orders["ord-1"])
    second = world.recover(world.app.orders["ord-1"])
    assert first["restored"] is True
    assert first["deducted"] is False
    assert second["restored"] is False
    assert second["deducted"] is False
    assert world.catalog.stock[11] == "5"
    assert world.decrement_calls == calls


def test_migration_files_do_not_delete_orders_and_are_not_executed_here():
    root = Path(__file__).resolve().parents[1] / "migrations"
    text = "\n".join(path.read_text() for path in sorted(root.glob("phase1b_*.sql")))
    lowered = text.lower()
    assert "delete from orders" not in lowered
    assert "delete from users" not in lowered
    assert "uq_orders_canonical_pi" in lowered
    assert "uq_webhook_event" in lowered
    assert "samphone_stock_effects" in lowered
    assert "signal sqlstate" in lowered
    assert "no order rows were deleted" in lowered


def test_routes_keep_phase1_boundaries_and_ignore_woo_delivery_ids():
    import os

    os.environ.setdefault("JWT_SECRET", "phase1b-test-secret-not-used-for-login-32")
    os.environ.setdefault("JWT_ALGORITHM", "HS256")
    os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
    os.environ.setdefault("USE_MEMORY", "1")
    os.environ.setdefault("USE_APP_MYSQL", "0")
    os.environ.setdefault("USE_CATALOG_MYSQL", "0")
    os.environ.setdefault("USE_WOOCOMMERCE", "0")
    os.environ.setdefault("SYNC_CATALOG_ON_STARTUP", "0")
    import inspect
    import server

    order_src = inspect.getsource(server.create_order)
    woo_src = inspect.getsource(server.woocommerce_order_webhook)
    # retry_order_stock was removed; admin stock mutation is admin_update_stock only.
    assert not hasattr(server, "retry_order_stock")
    stock_src = inspect.getsource(server.admin_update_stock)
    assert "resolve_canonical_payment" in order_src
    assert "owner_email" in order_src
    assert "owner_user_id" in order_src
    assert "reserve_stripe_payment" in order_src
    # Replay protection: second use of the same PI is rejected (409).
    assert "This payment has already been used" in order_src
    assert "x-wc-webhook-delivery-id" not in woo_src.lower()
    assert "hmac.compare_digest" in woo_src
    assert "Invalid WooCommerce webhook signature" in woo_src
    assert "get_current_admin" in stock_src
    assert "insert_claimed_order" not in stock_src
