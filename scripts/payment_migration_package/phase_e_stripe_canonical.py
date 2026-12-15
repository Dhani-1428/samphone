"""Phase E — canonical PaymentIntent resolution (self-contained for VPS inject).

Deployed alongside existing stripe_service.py without replacing VPS-only helpers.
create_order imports resolve_canonical_payment from this module.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any, Optional

import stripe

logger = logging.getLogger(__name__)

stripe.api_key = os.environ.get("STRIPE_SECRET_KEY", "") or stripe.api_key

_DELAYED_SETTLEMENT_METHODS = frozenset({"mb_way", "mbway", "multibanco"})
PAID_INTENT_STATUSES = frozenset({"succeeded", "processing"})


def _amount_cents(amount_eur: float) -> int:
    return int(round(float(amount_eur) * 100))


def _normalize_preferred_method(method: str) -> str:
    raw = (method or "").strip().lower().replace("-", "_")
    if raw in {"mbway", "mb_way"}:
        return "mb_way"
    if raw in {"bank", "multibanco"}:
        return "multibanco"
    if raw == "card":
        return "card"
    return raw


def _meta_value(meta: Any, key: str) -> str:
    if meta is None:
        return ""
    if isinstance(meta, dict):
        return str(meta.get(key) or "").strip()
    getter = getattr(meta, "get", None)
    if callable(getter):
        try:
            found = getter(key)
        except Exception:
            found = None
        if found:
            return str(found).strip()
    return str(getattr(meta, key, "") or "").strip()


def _payment_owner_matches(meta: Any, *, owner_email: str, owner_user_id: str) -> bool:
    want_uid = (owner_user_id or "").strip()
    want_email = (owner_email or "").strip().lower()
    if not want_uid and not want_email:
        return False
    uid = _meta_value(meta, "user_id")
    email = _meta_value(meta, "customer_email").lower()
    if uid:
        return bool(want_uid) and uid == want_uid
    if email and want_email:
        return email == want_email
    return False


def _detail_type(details: Any) -> str:
    if details is None:
        return ""
    if isinstance(details, dict):
        return str(details.get("type") or "")
    return str(getattr(details, "type", "") or "")


def _resolved_payment_method(intent: Any) -> str:
    charge = getattr(intent, "latest_charge", None)
    details = None
    if isinstance(charge, dict):
        details = charge.get("payment_method_details")
    elif charge is not None and not isinstance(charge, str):
        details = getattr(charge, "payment_method_details", None)
    kind = _detail_type(details)
    if not kind:
        pm = getattr(intent, "payment_method", None)
        if isinstance(pm, dict):
            kind = str(pm.get("type") or "")
        elif pm is not None and not isinstance(pm, str):
            kind = str(getattr(pm, "type", "") or "")
    if kind:
        return _normalize_preferred_method(kind)
    types = [str(item) for item in (getattr(intent, "payment_method_types", None) or [])]
    delayed = [item for item in types if item in _DELAYED_SETTLEMENT_METHODS]
    if len(types) == 1 and delayed:
        return delayed[0]
    return "card"


def _currency_ok(value: Any) -> bool:
    return str(value or "").strip().lower() == "eur"


def _intent_status_accepted(intent: Any) -> bool:
    status = str(getattr(intent, "status", "") or "").strip().lower()
    if status == "succeeded":
        return True
    if status == "processing" and status in PAID_INTENT_STATUSES:
        return _resolved_payment_method(intent) in _DELAYED_SETTLEMENT_METHODS
    return False


def _amount_refunded(intent: Any) -> int:
    direct = int(getattr(intent, "amount_refunded", 0) or 0)
    charge = getattr(intent, "latest_charge", None)
    charged = 0
    if isinstance(charge, dict):
        charged = int(charge.get("amount_refunded") or 0)
    elif charge is not None and not isinstance(charge, str):
        charged = int(getattr(charge, "amount_refunded", 0) or 0)
    return max(direct, charged)


def _intent_covers_payment(
    intent: Any,
    expected_cents: int,
    *,
    owner_email: str,
    owner_user_id: str,
) -> bool:
    if _amount_refunded(intent) > 0:
        return False
    amount = int(getattr(intent, "amount", 0) or 0)
    if amount != expected_cents or not _currency_ok(getattr(intent, "currency", "")):
        return False
    if not _payment_owner_matches(
        getattr(intent, "metadata", None),
        owner_email=owner_email,
        owner_user_id=owner_user_id,
    ):
        return False
    return _intent_status_accepted(intent)


@dataclass
class PaymentResolution:
    ok: bool
    payment_intent_id: str = ""
    checkout_session_id: Optional[str] = None
    reason: str = ""


def resolve_canonical_payment(
    payment_id: str,
    expected_amount_eur: float,
    *,
    owner_email: str = "",
    owner_user_id: str = "",
) -> PaymentResolution:
    """Resolve pi_ and cs_ to one PaymentIntent. Any amount_refunded above zero is rejected."""
    if not stripe.api_key:
        return PaymentResolution(False, reason="unavailable")
    raw = (payment_id or "").strip()
    if not raw:
        return PaymentResolution(False, reason="missing_intent")
    if not (owner_email or "").strip() and not (owner_user_id or "").strip():
        logger.info("Stripe verify rejected %s: missing owner", raw[:24])
        return PaymentResolution(False, reason="owner")
    expected = _amount_cents(expected_amount_eur)
    try:
        if raw.startswith("cs_"):
            session = stripe.checkout.Session.retrieve(raw, expand=["payment_intent"])
            if not _currency_ok(getattr(session, "currency", "")):
                return PaymentResolution(False, reason="amount", checkout_session_id=raw)
            amount = int(getattr(session, "amount_total", 0) or 0)
            if amount != expected:
                return PaymentResolution(False, reason="amount", checkout_session_id=raw)
            if not _payment_owner_matches(
                getattr(session, "metadata", None),
                owner_email=owner_email,
                owner_user_id=owner_user_id,
            ):
                logger.info("Stripe session %s owner mismatch", raw[:24])
                return PaymentResolution(False, reason="owner", checkout_session_id=raw)
            pi = getattr(session, "payment_intent", None)
            if isinstance(pi, str):
                if not pi.startswith("pi_"):
                    return PaymentResolution(False, reason="missing_intent", checkout_session_id=raw)
                pi = stripe.PaymentIntent.retrieve(pi, expand=["latest_charge", "payment_method"])
            if pi is None:
                return PaymentResolution(False, reason="missing_intent", checkout_session_id=raw)
            pi_id = str(getattr(pi, "id", "") or "")
            if not pi_id.startswith("pi_"):
                return PaymentResolution(False, reason="missing_intent", checkout_session_id=raw)
            if _amount_refunded(pi) > 0:
                return PaymentResolution(
                    False, reason="refunded", payment_intent_id=pi_id, checkout_session_id=raw
                )
            if int(getattr(pi, "amount", 0) or 0) != expected or not _currency_ok(getattr(pi, "currency", "")):
                return PaymentResolution(
                    False, reason="amount", payment_intent_id=pi_id, checkout_session_id=raw
                )
            if not _intent_status_accepted(pi):
                return PaymentResolution(
                    False, reason="status", payment_intent_id=pi_id, checkout_session_id=raw
                )
            return PaymentResolution(True, payment_intent_id=pi_id, checkout_session_id=raw, reason="ok")

        intent = stripe.PaymentIntent.retrieve(raw, expand=["latest_charge", "payment_method"])
        pi_id = str(getattr(intent, "id", "") or raw)
        if not pi_id.startswith("pi_"):
            pi_id = raw if raw.startswith("pi_") else ""
        if not pi_id.startswith("pi_"):
            return PaymentResolution(False, reason="missing_intent")
        if _amount_refunded(intent) > 0:
            return PaymentResolution(False, reason="refunded", payment_intent_id=pi_id)
        ok = _intent_covers_payment(
            intent,
            expected,
            owner_email=owner_email,
            owner_user_id=owner_user_id,
        )
        if not ok:
            logger.info(
                "Stripe intent %s rejected status=%s",
                pi_id[:24],
                str(getattr(intent, "status", "") or "")[:32],
            )
            return PaymentResolution(False, reason="status", payment_intent_id=pi_id)
        return PaymentResolution(True, payment_intent_id=pi_id, reason="ok")
    except Exception as exc:
        logger.warning("Stripe verify failed for %s: %s", raw[:20], exc)
        return PaymentResolution(False, reason="unavailable")
