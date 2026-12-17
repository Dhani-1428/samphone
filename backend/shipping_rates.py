"""Server-side shipping quote used for order charge totals.

Mirrors customer-facing rates in artifacts/samphone/src/lib/shipping-rates.ts
for Spain / Portugal. International falls back to a conservative paid rate
when the DPD rate card module is unavailable.
"""
from __future__ import annotations

from typing import Any, Optional

SPAIN_PUBLIC_SHIPPING = 4.99
SPAIN_SHOP_SHIPPING = 5.99
PORTUGAL_PUBLIC_SHIPPING = 2.99
PORTUGAL_SHOP_SHIPPING = 5.99
FREE_SHIP_THRESHOLD_SPAIN = 500.0
FREE_SHIP_THRESHOLD_OTHER = 1000.0
INTL_PUBLIC_FALLBACK = 12.99
INTL_SHOP_FALLBACK = 18.99

_SPAIN = frozenset({"es", "esp", "spain", "espana", "españa", "espanha", "es-es"})
_PORTUGAL = frozenset({"pt", "prt", "portugal", "portuguesa", "pt-pt"})


def _norm_country(country: Optional[str]) -> str:
    return (country or "").strip().lower().replace("_", " ").replace("/", " ")


def _zone(country: Optional[str]) -> str:
    key = _norm_country(country)
    if not key:
        return "portugal"
    if key in _SPAIN or key.startswith("spain") or key.startswith("espan"):
        return "spain"
    if key in _PORTUGAL or key.startswith("portugal"):
        return "portugal"
    return "international"


def _is_shop(user: Optional[dict[str, Any]]) -> bool:
    if not user:
        return False
    if str(user.get("role") or "").lower() == "admin":
        return True
    if user.get("isWholesale") is True and str(user.get("wholesaleStatus") or "").lower() == "approved":
        return True
    if str(user.get("accountType") or "").lower() == "b2b" and str(user.get("wholesaleStatus") or "").lower() == "approved":
        return True
    return False


def quote_shipping(
    *,
    country: str = "",
    subtotal: float = 0.0,
    user: Optional[dict[str, Any]] = None,
    shipping_method: str = "",
) -> float:
    """Return shipping cost in EUR as a float (not a rates envelope)."""
    method = (shipping_method or "").strip().lower()
    if method in {"pickup", "store_pickup", "recolha", "levantamento"}:
        return 0.0

    zone = _zone(country)
    shop = _is_shop(user)
    if zone == "spain":
        base = SPAIN_SHOP_SHIPPING if shop else SPAIN_PUBLIC_SHIPPING
        threshold = FREE_SHIP_THRESHOLD_SPAIN
    elif zone == "portugal":
        base = PORTUGAL_SHOP_SHIPPING if shop else PORTUGAL_PUBLIC_SHIPPING
        threshold = FREE_SHIP_THRESHOLD_OTHER
    else:
        try:
            from dpd_intl_rates import dpd_intl_rate  # optional

            intl = dpd_intl_rate(country)
            base = float(intl.get("kg10" if shop else "kg1") or 0) or (
                INTL_SHOP_FALLBACK if shop else INTL_PUBLIC_FALLBACK
            )
        except Exception:
            base = INTL_SHOP_FALLBACK if shop else INTL_PUBLIC_FALLBACK
        threshold = FREE_SHIP_THRESHOLD_OTHER

    goods = float(subtotal or 0)
    if goods >= threshold:
        return 0.0
    return round(float(base), 2)
