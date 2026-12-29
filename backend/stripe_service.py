"""Stripe payment helpers — secret key stays server-side only.

Primary flow (Order and Pay):
  PaymentIntent + client-side Payment Element (web) / CardField (native).
  POST /api/payments/stripe/intent → client confirms → order with stripe_payment_intent_id.

Optional fallback:
  Hosted / Embedded Checkout via create_checkout_session (checkout-session endpoints).

Payment methods (Portugal):
  Card, MB WAY, Multibanco — enable in Stripe Dashboard → Payment methods.
  Register Payment Method Domains for Expo web / app hosts if wallets need them.

Ops checklist:
  - Live STRIPE_SECRET_KEY + STRIPE_PUBLISHABLE_KEY must match EXPO_PUBLIC_STRIPE_PUBLISHABLE_KEY.
  - Dashboard: enable Card, MB WAY, Multibanco for PT.
  - Dashboard → Settings → Payment method domains: samphone.cloud, localhost (dev), etc.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any, Optional

import stripe

logger = logging.getLogger(__name__)

stripe.api_key = os.environ.get("STRIPE_SECRET_KEY", "")

STRIPE_PUBLISHABLE_KEY = os.environ.get("STRIPE_PUBLISHABLE_KEY", "")

# Payment Method Domain for Elements / wallets on our hosts.
DEFAULT_PAYMENT_METHOD_DOMAIN_ID = "pmd_1U589OIFNHslwSxOXZgp01zy"  # samphone.cloud
_STRIPE_SYSTEM_PMD_DOMAINS = frozenset({"checkout.stripe.com", "js.stripe.com"})

CHECKOUT_PAYMENT_METHOD_TYPES = ("card", "mb_way", "multibanco")
PAID_APP_METHODS = frozenset({"card", "mbway", "mb_way", "multibanco", "bank"})
OFFLINE_UNPAID_METHODS = frozenset({"delivery", "cod", "store", "pay_in_store", "cash"})
B2B_CASH_PAYMENT_METHODS = frozenset({"cash"})
STORE_PICKUP_PAYMENT_METHODS = frozenset({"store", "pay_in_store"})
STORE_PICKUP_SHIPPING_METHODS = frozenset({"pickup", "store_pickup", "recolha", "levantamento"})
AWAITING_PAYMENT = "awaiting_payment"
# Multibanco / MB WAY may settle asynchronously.
PAID_INTENT_STATUSES = frozenset({"succeeded", "processing"})
REJECTED_INTENT_STATUSES = frozenset(
    {
        "requires_payment_method",
        "canceled",
        "requires_action",
        "requires_confirmation",
        "requires_capture",
    }
)


def stripe_enabled() -> bool:
    return bool(stripe.api_key and STRIPE_PUBLISHABLE_KEY)


def get_publishable_key() -> str:
    return STRIPE_PUBLISHABLE_KEY


def public_api_base() -> str:
    return (
        os.environ.get("PUBLIC_API_URL", "").strip()
        or os.environ.get("API_PUBLIC_URL", "").strip()
        or "https://samphone.cloud"
    ).rstrip("/")


def _allowed_redirect_hosts() -> set[str]:
    hosts: set[str] = set()
    for key in (
        "PUBLIC_API_URL",
        "API_PUBLIC_URL",
        "PUBLIC_SITE_URL",
        "SITE_URL",
        "WC_SITE_URL",
        "STRIPE_ALLOWED_RETURN_ORIGINS",
    ):
        raw = (os.environ.get(key) or "").strip()
        if not raw:
            continue
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            if "://" not in part:
                part = "https://" + part
            try:
                from urllib.parse import urlparse

                host = (urlparse(part).hostname or "").lower()
                if host:
                    hosts.add(host)
            except Exception:
                continue
    # Always allow first-party Samphone hosts.
    hosts.update(
        {
            "samphone.eu",
            "www.samphone.eu",
            "samphone.cloud",
            "www.samphone.cloud",
            "samphone.pt",
            "www.samphone.pt",
        }
    )
    return hosts


def assert_safe_stripe_return_url(url: str, *, field: str = "return_url") -> str:
    """Fail closed: only https URLs on allowlisted Samphone (or configured) hosts."""
    raw = (url or "").strip()
    if not raw:
        return ""
    from urllib.parse import urlparse

    try:
        parsed = urlparse(raw)
    except Exception as exc:
        raise ValueError(f"Invalid {field}") from exc
    if parsed.scheme.lower() != "https":
        raise ValueError(f"{field} must use https")
    host = (parsed.hostname or "").lower()
    if not host or host not in _allowed_redirect_hosts():
        raise ValueError(f"{field} host is not allowlisted")
    if parsed.username or parsed.password:
        raise ValueError(f"{field} must not include credentials")
    return raw


def is_stripe_paid_method(method: str) -> bool:
    return (method or "").strip().lower() in PAID_APP_METHODS


def normalize_order_payment_method(method: str) -> str:
    return (method or "").strip().lower()


def is_offline_unpaid_method(method: str) -> bool:
    return normalize_order_payment_method(method) in OFFLINE_UNPAID_METHODS


def classify_checkout_payment_method(method: str) -> str:
    """Return 'stripe', 'offline', or '' for unsupported / empty methods."""
    normalized = normalize_order_payment_method(method)
    if normalized in PAID_APP_METHODS:
        return "stripe"
    if normalized in OFFLINE_UNPAID_METHODS:
        return "offline"
    return ""


def store_payment_allowed_for_shipping(payment_method: str, shipping_method: str) -> bool:
    """Cash/store unpaid methods are only valid for free store pickup."""
    pay = normalize_order_payment_method(payment_method)
    if pay not in STORE_PICKUP_PAYMENT_METHODS:
        return True
    ship = (shipping_method or "").strip().lower()
    return ship in STORE_PICKUP_SHIPPING_METHODS


def is_b2b_cash_method(payment_method: str) -> bool:
    return normalize_order_payment_method(payment_method) in B2B_CASH_PAYMENT_METHODS


def _amount_cents(amount_eur: float) -> int:
    return max(50, int(round(float(amount_eur) * 100)))


def _meta(email: str, metadata: dict[str, str] | None) -> dict[str, str]:
    meta = {k: str(v) for k, v in (metadata or {}).items() if v is not None}
    if email:
        meta["customer_email"] = email
    return meta


def _normalize_preferred_method(method: str) -> str:
    """Map app payment_method → Stripe preference bucket."""
    m = (method or "").strip().lower()
    if m in {"mbway", "mb_way"}:
        return "mb_way"
    if m in {"bank", "multibanco", "mb"}:
        return "multibanco"
    if m in {"", "card", "auto", "element", "elements", "payment_element"}:
        return "card"
    return m


def _intent_create_params(
    *,
    cents: int,
    email: str,
    metadata: dict[str, str],
    preferred: str,
) -> dict[str, Any]:
    """
    Build PaymentIntent.create kwargs for Payment Element / CardField.

    - card / unset → automatic methods with redirects (shows PT methods when eligible)
    - mbway → ["mb_way","card"]
    - bank/multibanco → ["multibanco","card"]
    """
    params: dict[str, Any] = {
        "amount": cents,
        "currency": "eur",
        "receipt_email": email or None,
        "metadata": metadata,
    }

    if preferred == "mb_way":
        params["payment_method_types"] = ["mb_way", "card"]
    elif preferred == "multibanco":
        params["payment_method_types"] = ["multibanco", "card"]
    else:
        # Payment Element: let Dashboard methods + redirects surface MB WAY / Multibanco.
        params["automatic_payment_methods"] = {
            "enabled": True,
            "allow_redirects": "always",
        }

    return params


def create_payment_intent(
    amount_eur: float,
    *,
    email: str = "",
    metadata: dict[str, str] | None = None,
    payment_method: str = "",
) -> dict[str, Any]:
    """
    PaymentIntent for Payment Element (web) / CardField (native).

    Returns client_secret for client-side confirmPayment / confirm.
    """
    if not stripe.api_key:
        raise RuntimeError("STRIPE_SECRET_KEY is not configured")

    preferred = _normalize_preferred_method(payment_method)
    cents = _amount_cents(amount_eur)
    meta = _meta(email, metadata)
    params = _intent_create_params(cents=cents, email=email, metadata=meta, preferred=preferred)

    try:
        intent = stripe.PaymentIntent.create(**params)
    except stripe.InvalidRequestError as exc:
        logger.warning(
            "PaymentIntent create with preferred=%s failed (%s); retrying Payment Element defaults",
            preferred,
            exc,
        )
        # Fallback: explicit PT types (compatible with Payment Element).
        fallback = {
            "amount": cents,
            "currency": "eur",
            "receipt_email": email or None,
            "metadata": meta,
            "payment_method_types": list(CHECKOUT_PAYMENT_METHOD_TYPES),
        }
        try:
            intent = stripe.PaymentIntent.create(**fallback)
        except stripe.InvalidRequestError:
            # Last resort: card-only automatic (no redirects).
            intent = stripe.PaymentIntent.create(
                amount=cents,
                currency="eur",
                receipt_email=email or None,
                metadata=meta,
                automatic_payment_methods={"enabled": True, "allow_redirects": "never"},
            )

    # Optional MB WAY expiry when Stripe account supports it (best-effort, non-fatal).
    if preferred == "mb_way" and intent.id:
        try:
            intent = stripe.PaymentIntent.modify(
                intent.id,
                payment_method_options={"mb_way": {"requested_expiry": 5}},
            )
        except stripe.InvalidRequestError:
            pass

    used_types = list(getattr(intent, "payment_method_types", None) or [])
    return {
        "payment_intent_id": intent.id,
        "client_secret": intent.client_secret,
        "clientSecret": intent.client_secret,
        "amount": intent.amount,
        "currency": intent.currency or "eur",
        "payment_method": preferred if preferred in {"card", "mb_way", "multibanco"} else "card",
        "payment_method_types": used_types,
        "status": intent.status,
        "mode": "payment_intent",
    }


def _line_items(amount_cents: int) -> list[dict[str, Any]]:
    return [
        {
            "quantity": 1,
            "price_data": {
                "currency": "eur",
                "unit_amount": amount_cents,
                "product_data": {"name": "Samphone order"},
            },
        }
    ]


def _checkout_locale() -> str:
    return (os.environ.get("STRIPE_CHECKOUT_LOCALE", "pt") or "pt").strip() or "pt"


def _forced_payment_method_types() -> Optional[list[str]]:
    """
    Optional override for Checkout Sessions.
    Empty / 'dynamic' = use Dashboard dynamic methods (recommended).
    Example: STRIPE_CHECKOUT_PAYMENT_METHOD_TYPES=card,mb_way,multibanco
    """
    raw = (os.environ.get("STRIPE_CHECKOUT_PAYMENT_METHOD_TYPES", "dynamic") or "dynamic").strip()
    if not raw or raw.lower() in {"dynamic", "dashboard", "auto", "*"}:
        return None
    types = [t.strip() for t in raw.split(",") if t.strip()]
    return types or None


def payment_method_domain_id() -> str:
    return (
        os.environ.get("STRIPE_PAYMENT_METHOD_DOMAIN_ID", "").strip()
        or DEFAULT_PAYMENT_METHOD_DOMAIN_ID
    )


def ensure_checkout_payment_method_domains() -> dict[str, Any]:
    """
    Keep the configured Payment Method Domain (+ Stripe hosted domains) enabled.

    Wallet methods on Elements need the page host registered and enabled.
    """
    if not stripe.api_key:
        return {}

    primary_id = payment_method_domain_id()
    info: dict[str, Any] = {
        "payment_method_domain_id": primary_id,
        "domain_name": "",
        "enabled": False,
    }

    try:
        primary = stripe.PaymentMethodDomain.modify(primary_id, enabled=True)
        try:
            primary = stripe.PaymentMethodDomain.validate(primary_id)
        except Exception as exc:
            logger.info("Payment method domain validate skipped (%s): %s", primary_id, exc)
        info["domain_name"] = getattr(primary, "domain_name", "") or ""
        info["enabled"] = bool(getattr(primary, "enabled", False))
    except Exception as exc:
        logger.warning("Could not enable payment method domain %s: %s", primary_id, exc)

    try:
        for domain in stripe.PaymentMethodDomain.list(limit=100).auto_paging_iter():
            name = (getattr(domain, "domain_name", "") or "").strip().lower()
            if name in _STRIPE_SYSTEM_PMD_DOMAINS and not getattr(domain, "enabled", False):
                stripe.PaymentMethodDomain.modify(domain.id, enabled=True)
                logger.info("Re-enabled Stripe system payment method domain %s (%s)", domain.id, name)
    except Exception as exc:
        logger.warning("Could not sync Stripe system payment method domains: %s", exc)

    return info


def _base_checkout_params(
    *,
    email: str,
    metadata: dict[str, str],
    cents: int,
) -> dict[str, Any]:
    """Shared Checkout Session fields that help PT methods surface."""
    return {
        "mode": "payment",
        "customer_email": email or None,
        "metadata": metadata,
        # Copy owner metadata onto the PaymentIntent. Session metadata alone is not
        # enough when the client later submits the pi_ id.
        "payment_intent_data": {"metadata": metadata},
        "line_items": _line_items(cents),
        "locale": _checkout_locale(),
        # Helps MB WAY (phone) and PT local methods.
        "phone_number_collection": {"enabled": True},
        "billing_address_collection": "required",
    }


def _create_session(
    params: dict[str, Any],
    *,
    stripe_version: str | None = None,
) -> tuple[Any, list[str], str]:
    """
    Create Checkout Session.
    Prefer Dashboard dynamic methods (no payment_method_types). Stripe then shows
    enabled methods that the shopper is eligible for (PT → MB WAY / Multibanco).
    """
    create_kwargs: dict[str, Any] = {}
    if stripe_version:
        create_kwargs["stripe_version"] = stripe_version

    forced = _forced_payment_method_types()
    warning = ""

    if forced is None:
        try:
            session = stripe.checkout.Session.create(**params, **create_kwargs)
            types = list(session.payment_method_types or [])
            return session, types, warning
        except stripe.InvalidRequestError as exc:
            logger.warning("Dynamic Checkout methods failed (%s); falling back to explicit types", exc)
            warning = str(exc)
            forced = list(CHECKOUT_PAYMENT_METHOD_TYPES)

    # Explicit types fallback / override
    try:
        session = stripe.checkout.Session.create(
            **params,
            payment_method_types=forced,
            **create_kwargs,
        )
        return session, list(session.payment_method_types or forced), warning
    except stripe.InvalidRequestError as exc:
        logger.warning("Checkout with %s failed (%s); retrying card-only", forced, exc)
        session = stripe.checkout.Session.create(
            **params,
            payment_method_types=["card"],
            **create_kwargs,
        )
        return (
            session,
            list(session.payment_method_types or ["card"]),
            "Checkout fell back to cards only. Check Stripe Dashboard payment methods.",
        )


def _pay_page_url(session_id: str) -> str:
    """Branded checkout page on our domain (not checkout.stripe.com)."""
    return f"{public_api_base()}/pay?session_id={session_id}"


def create_checkout_session(
    amount_eur: float,
    *,
    email: str = "",
    metadata: dict[str, str] | None = None,
    success_url: str = "",
    cancel_url: str = "",
    return_url: str = "",
    ui_mode: str = "hosted",
) -> dict[str, Any]:
    """
    Create a Checkout Session.

    - ui_mode=hosted (default): classic Stripe page at checkout.stripe.com.
    - ui_mode=embedded / branded: Embedded Checkout on samphone.cloud/pay.
    - ui_mode=elements: returns clientSecret only (no URL) for native/in-app Elements.
    """
    if not stripe.api_key:
        raise RuntimeError("STRIPE_SECRET_KEY is not configured")

    raw_mode = (ui_mode or "hosted").strip().lower()
    if raw_mode in {"embedded", "branded", "samphone"}:
        mode = "embedded"
    elif raw_mode in {"element", "elements", "custom"}:
        mode = "elements"
    else:
        # Default / hosted / stripe_hosted → checkout.stripe.com
        mode = "stripe_hosted"

    pmd = ensure_checkout_payment_method_domains()
    base = public_api_base()
    cents = _amount_cents(amount_eur)
    meta = _meta(email, metadata)
    shared = _base_checkout_params(email=email, metadata=meta, cents=cents)
    pmd_id = pmd.get("payment_method_domain_id") or payment_method_domain_id()
    pmd_name = pmd.get("domain_name") or ""

    if mode in {"embedded", "elements"}:
        try:
            ret = assert_safe_stripe_return_url(
                (return_url or success_url or "").strip(), field="return_url"
            ) or (f"{base}/api/payments/stripe/return?session_id={{CHECKOUT_SESSION_ID}}")
        except ValueError as exc:
            raise RuntimeError(str(exc)) from exc
        dahlia = os.environ.get("STRIPE_API_VERSION", "2026-03-25.dahlia").strip() or "2026-03-25.dahlia"
        last_exc: Exception | None = None
        session = None
        used_types: list[str] = []
        warning = ""
        mode_used = "embedded"
        attempts = (("embedded", None), ("elements", dahlia)) if mode == "embedded" else (("elements", dahlia), ("embedded", None))
        for attempt_mode, version in attempts:
            params = {
                **shared,
                "ui_mode": attempt_mode,
                "return_url": ret,
            }
            try:
                session, used_types, warning = _create_session(params, stripe_version=version)
                mode_used = attempt_mode
                break
            except Exception as exc:
                last_exc = exc
                logger.warning("Checkout ui_mode=%s failed: %s", attempt_mode, exc)
        if session is None:
            raise last_exc or RuntimeError("Checkout session creation failed")
        secret = session.client_secret
        pay_url = _pay_page_url(session.id) if mode == "embedded" else None
        return {
            "checkout_session_id": session.id,
            "sessionId": session.id,
            "session_id": session.id,
            "clientSecret": secret,
            "client_secret": secret,
            "url": pay_url,
            "checkoutUrl": pay_url,
            "checkout_url": pay_url,
            "amount": cents,
            "currency": "eur",
            "mode": "checkout" if mode == "embedded" else "elements",
            "ui_mode": mode_used,
            "payment_method_types": used_types,
            "payment_method_domain_id": pmd_id,
            "payment_method_domain": pmd_name or "samphone.cloud",
            "warning": warning,
            "note": (
                "Embedded Checkout on samphone.cloud/pay. "
                "MB WAY / Multibanco for PT-eligible shoppers."
            ),
        }

    # Classic Stripe-hosted page → checkout.stripe.com
    try:
        success = assert_safe_stripe_return_url(
            (success_url or "").strip(), field="success_url"
        ) or (f"{base}/api/payments/stripe/return?session_id={{CHECKOUT_SESSION_ID}}")
        cancel = assert_safe_stripe_return_url(
            (cancel_url or "").strip(), field="cancel_url"
        ) or f"{base}/api/payments/stripe/return?canceled=1"
    except ValueError as exc:
        raise RuntimeError(str(exc)) from exc
    params = {
        **shared,
        "success_url": success,
        "cancel_url": cancel,
    }
    session, used_types, warning = _create_session(params)
    url = session.url
    return {
        "checkout_session_id": session.id,
        "sessionId": session.id,
        "session_id": session.id,
        "url": url,
        "checkoutUrl": url,
        "checkout_url": url,
        "amount": cents,
        "currency": "eur",
        "mode": "checkout",
        "ui_mode": "hosted",
        "payment_method_types": used_types,
        "payment_method_domain_id": pmd_id,
        "payment_method_domain": pmd_name,
        "warning": warning,
        "note": (
            "MB WAY and Multibanco appear for Portugal-eligible shoppers (EUR). "
            "Apple Pay and Link are card wallets."
        ),
    }


_DELAYED_SETTLEMENT_METHODS = frozenset({"mb_way", "multibanco"})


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
    """Bind a Stripe object to the signed-in shopper. Metadata is written by the server."""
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
    """Card must be succeeded. MB WAY and Multibanco may still be processing."""
    status = str(getattr(intent, "status", "") or "").strip().lower()
    if status == "succeeded":
        return True
    if status == "processing" and status in PAID_INTENT_STATUSES:
        return _resolved_payment_method(intent) in _DELAYED_SETTLEMENT_METHODS
    return False


def _amount_refunded(intent: Any) -> int:
    """Full or partial refunds both count. A refunded PaymentIntent stays succeeded."""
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


def verify_payment_intent(
    payment_intent_id: str,
    expected_amount_eur: float,
    *,
    owner_email: str = "",
    owner_user_id: str = "",
) -> bool:
    return verify_stripe_payment(
        payment_intent_id,
        expected_amount_eur,
        owner_email=owner_email,
        owner_user_id=owner_user_id,
    )


def refund_payment_intent(
    payment_intent_id: str,
    *,
    reason: str = "requested_by_customer",
) -> dict[str, Any]:
    """Refund a PaymentIntent (or cancel it if it was never captured)."""
    if not stripe.api_key:
        raise RuntimeError("STRIPE_SECRET_KEY is not configured")
    raw = (payment_intent_id or "").strip()
    if not raw:
        raise ValueError("missing payment_intent_id")

    if raw.startswith("cs_"):
        session = stripe.checkout.Session.retrieve(raw)
        pi = getattr(session, "payment_intent", None)
        raw = str(pi or "").strip()
        if not raw:
            raise ValueError("checkout session has no payment intent")

    intent = stripe.PaymentIntent.retrieve(raw)
    status = (intent.status or "").strip().lower()
    amount = int(getattr(intent, "amount", 0) or 0)
    refunded = int(getattr(intent, "amount_refunded", 0) or 0)
    if refunded and amount and refunded >= amount:
        return {
            "ok": True,
            "status": "already_refunded",
            "payment_intent_id": raw,
        }
    if status in {"canceled", "cancelled"}:
        return {
            "ok": True,
            "status": "already_canceled",
            "payment_intent_id": raw,
        }

    try:
        refund = stripe.Refund.create(payment_intent=raw, reason=reason)
        return {
            "ok": True,
            "refund_id": refund.id,
            "status": refund.status,
            "payment_intent_id": raw,
        }
    except stripe.InvalidRequestError as exc:
        msg = str(exc).lower()
        if "already been refunded" in msg or "has already been refunded" in msg:
            return {
                "ok": True,
                "status": "already_refunded",
                "payment_intent_id": raw,
            }
        if status in {"processing", "requires_capture", "requires_confirmation", "requires_action"}:
            canceled = stripe.PaymentIntent.cancel(raw)
            return {
                "ok": True,
                "status": "canceled_intent",
                "payment_intent_id": raw,
                "intent_status": getattr(canceled, "status", None),
            }
        raise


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


def verify_stripe_payment(
    payment_id: str,
    expected_amount_eur: float,
    *,
    owner_email: str = "",
    owner_user_id: str = "",
) -> bool:
    """
    True when this shopper's PaymentIntent or Checkout Session covers the EUR amount.

    Card must be succeeded. MB WAY and Multibanco may be processing.
    Metadata user id (or email, when no user id was stored) must match the caller.
    Any amount_refunded above zero is rejected. A Checkout Session must resolve to a pi_.
    """
    return resolve_canonical_payment(
        payment_id,
        expected_amount_eur,
        owner_email=owner_email,
        owner_user_id=owner_user_id,
    ).ok


def get_checkout_session(
    session_id: str,
    owner_user_id: str = "",
) -> Optional[dict[str, Any]]:
    """Session status for the owning user only — never returns client_secret."""
    raw = (session_id or "").strip()
    if not raw or not stripe.api_key:
        return None
    session = stripe.checkout.Session.retrieve(
        raw,
        expand=["payment_intent"],
    )
    want = (owner_user_id or "").strip()
    if want:
        meta = getattr(session, "metadata", None) or {}
        owner = _meta_value(meta, "user_id") or _meta_value(meta, "owner_user_id")
        if owner and owner != want:
            return None
        if not owner:
            # Fail closed when ownership was requested but metadata has no owner.
            return None
    pi = session.payment_intent
    pi_id = None
    pi_status = None
    if isinstance(pi, str):
        pi_id = pi
    elif pi is not None:
        pi_id = getattr(pi, "id", None)
        pi_status = getattr(pi, "status", None)
    return {
        "checkout_session_id": session.id,
        "sessionId": session.id,
        "session_id": session.id,
        "status": session.status,
        "payment_status": session.payment_status,
        "amount": session.amount_total,
        "currency": session.currency,
        "payment_intent": pi_id,
        "payment_intent_id": pi_id,
        "payment_intent_status": pi_status,
        "url": session.url or _pay_page_url(session.id),
        # Intentionally omit client_secret — polling must not re-issue secrets.
        "payment_method_types": list(session.payment_method_types or []),
    }


def render_pay_page_html(session_id: str) -> str:
    """HTML for Embedded Checkout on our branded domain."""
    raw = (session_id or "").strip()
    if not raw or not stripe.api_key:
        raise ValueError("Missing checkout session")
    session = stripe.checkout.Session.retrieve(raw)
    secret = getattr(session, "client_secret", None)
    if not secret:
        raise ValueError("Checkout session has no client secret (use Embedded Checkout)")
    if (session.status or "") not in {"open", "complete"}:
        raise ValueError(f"Checkout session is {session.status or 'unavailable'}")
    pk = get_publishable_key()
    if not pk:
        raise RuntimeError("STRIPE_PUBLISHABLE_KEY is not configured")
    # Escape for embedding in JS string literals
    safe_pk = pk.replace("\\", "\\\\").replace("'", "\\'")
    safe_secret = str(secret).replace("\\", "\\\\").replace("'", "\\'")
    return f"""<!doctype html>
<html lang="pt">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width,initial-scale=1"/>
  <title>Samphone Checkout</title>
  <script src="https://js.stripe.com/v3/"></script>
  <style>
    :root {{ color-scheme: light; }}
    body {{
      margin: 0;
      font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
      background: linear-gradient(165deg, #0b1c2c 0%, #12324a 45%, #0b1c2c 100%);
      min-height: 100vh;
      color: #102033;
    }}
    .wrap {{
      max-width: 520px;
      margin: 0 auto;
      padding: 28px 16px 48px;
    }}
    .brand {{
      color: #f3d27a;
      font-size: 1.35rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      text-align: center;
      margin-bottom: 8px;
    }}
    .sub {{
      color: rgba(255,255,255,0.72);
      text-align: center;
      font-size: 0.95rem;
      margin: 0 0 22px;
    }}
    #checkout {{
      background: #fff;
      border-radius: 16px;
      padding: 8px;
      box-shadow: 0 18px 50px rgba(0,0,0,0.28);
      min-height: 320px;
    }}
    .err {{
      background: #fff;
      color: #8a1f1f;
      border-radius: 12px;
      padding: 16px;
      text-align: center;
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="brand">SAMPHONE</div>
    <p class="sub">Pagamento seguro</p>
    <div id="checkout"></div>
  </div>
  <script>
    (async function () {{
      const el = document.getElementById('checkout');
      try {{
        const stripe = Stripe('{safe_pk}');
        const checkout = await stripe.initEmbeddedCheckout({{
          clientSecret: '{safe_secret}'
        }});
        checkout.mount('#checkout');
      }} catch (e) {{
        el.innerHTML = '<div class="err">Não foi possível carregar o checkout. Feche e tente novamente.</div>';
        console.error(e);
      }}
    }})();
  </script>
</body>
</html>"""


def webhook_secret_configured() -> bool:
    return bool((os.environ.get("STRIPE_WEBHOOK_SECRET") or "").strip())


def construct_webhook_event(payload: bytes, sig_header: str):
    """Verify Stripe-Signature and return the Event object."""
    secret = (os.environ.get("STRIPE_WEBHOOK_SECRET") or "").strip()
    if not secret:
        raise RuntimeError("STRIPE_WEBHOOK_SECRET is not configured")
    if not sig_header:
        raise ValueError("Missing Stripe-Signature header")
    return stripe.Webhook.construct_event(payload, sig_header, secret)


def _slack_ops(text: str) -> None:
    url = (os.environ.get("SLACK_OPS_WEBHOOK_URL") or "").strip()
    if not url:
        return
    try:
        import json
        import urllib.request

        req = urllib.request.Request(
            url,
            data=json.dumps({"text": text}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=10)
    except Exception as exc:
        logger.warning("Slack ops notify failed: %s", exc)


def handle_webhook_event(event: Any) -> dict[str, Any]:
    """
    Idempotent Stripe webhook (Phase 2).

    Durable uniqueness is ``processed_webhook_events.event_key`` (evt_…).
    Redis once-mark must never be the only replay guard.
    Stale events reconcile from live PaymentIntent amount_refunded when possible.

    QR shop payments (metadata.purpose=qr_shop_payment) are handled on a separate
    path that never touches orders or stock and never raises orphan Slack alerts.
    """
    from app_db import get_app_db
    from payment_integrity import process_stripe_webhook
    from qr_shop_payments import (
        PURPOSE as QR_PURPOSE,
        event_purpose,
        extract_payment_intent_id,
        process_qr_shop_webhook,
    )
    from services.catalog_service import get_catalog_service

    db = get_app_db()
    catalog = get_catalog_service()

    pi_id = extract_payment_intent_id(event)
    purpose = event_purpose(event)
    qr_row = db.find_qr_shop_payment_by_pi(pi_id) if pi_id.startswith("pi_") else None
    if purpose == QR_PURPOSE or qr_row:
        result = process_qr_shop_webhook(
            event,
            claim_event=db.claim_webhook_event,
            find_by_pi=db.find_qr_shop_payment_by_pi,
            update_status=db.update_qr_shop_payment_status,
            mark_event=db.mark_webhook_event,
        )
        logger.info(
            "Stripe QR %s pi=%s status=%s",
            result.get("type"),
            str(result.get("payment_intent_id") or "")[:24],
            result.get("status") or result.get("reason") or "",
        )
        return result

    def _fetch_pi(pi_id: str):
        raw = (pi_id or "").strip()
        if not raw.startswith("pi_") or not stripe.api_key:
            return {}
        intent = stripe.PaymentIntent.retrieve(raw)
        return {
            "id": str(getattr(intent, "id", raw) or raw),
            "status": str(getattr(intent, "status", "") or ""),
            "amount": int(getattr(intent, "amount", 0) or 0),
            "amount_refunded": int(getattr(intent, "amount_refunded", 0) or 0),
        }

    result = process_stripe_webhook(
        event,
        claim_event=db.claim_webhook_event,
        find_order=db.find_order_by_stripe_payment_id,
        set_status=lambda order_id, status: db.update_order_status_by_id(order_id, status),
        read_effect=catalog.read_stock_effect,
        apply_restore=catalog.apply_idempotent_restore,
        mark_event=db.mark_webhook_event,
        apply_payment_state=db.apply_payment_state,
        fetch_payment_intent=_fetch_pi,
    )
    if result.get("orphan"):
        pi_id = str(result.get("payment_intent_id") or "")
        msg = f":warning: Stripe paid but no app order — PI `{pi_id}`"
        logger.error(msg)
        _slack_ops(msg)
    elif result.get("order_id"):
        logger.info("Stripe %s matched order %s", result.get("type"), result.get("order_id"))
    return result
