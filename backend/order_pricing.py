"""Server-side cart/order price recalculation — never trust client amounts."""
from __future__ import annotations

from typing import Any, Callable, Optional

from wholesale import enrich_product_pricing, sanitize_product

PORTUGAL_VAT_RATE = 0.23

_PORTUGAL_ALIASES = frozenset(
    {
        "portugal",
        "pt",
        "prt",
        "portuguese republic",
        "republica portuguesa",
        "república portuguesa",
    }
)


def _normalize_country_key(country: str | None) -> str:
    return " ".join(str(country or "").strip().lower().replace("-", " ").split())


def is_portugal_country(country: str | None) -> bool:
    key = _normalize_country_key(country)
    if not key:
        return False
    if key in _PORTUGAL_ALIASES:
        return True
    return key.startswith("portugal")


def prices_exclude_vat(
    *,
    account_country: str | None = None,
    delivery_country: str | None = None,
) -> bool:
    """
    Match storefront VAT shelf rules:
    - Portugal account → VAT included
    - Missing account country → VAT included (default shop)
    - Non-PT account → exclude VAT on all catalog prices (phones kept gross)
    Delivery country is ignored for the exclude decision.
    """
    account = (account_country or "").strip()
    if not account:
        return False
    return not is_portugal_country(account)


_NEVER_GROSS_VAT_NEEDLES = (
    "camera lens",
    "lens complete",
    "lens 3",
    "3-in-1",
    "3 in 1",
    "tempered",
    "protector",
    "full glue",
    "privacy glass",
    "cover",
    "case",
    "jelly",
    "capa",
    "charger",
    "cable",
    "cabo",
    "earphone",
    "headset",
    "lcd",
    "oled",
    "incell",
    "digitizer",
    "flex",
    "housing",
    "back glass",
    "rear glass",
)


def is_mobile_phone_product(raw_product: dict) -> bool:
    """Finished mobile phones/tablets keep gross price when other goods are ex-VAT."""
    title = str(raw_product.get("title") or raw_product.get("name") or "")
    group = str(
        raw_product.get("catalogGroup")
        or raw_product.get("catalog_group")
        or raw_product.get("category")
        or ""
    )
    leaf = str(
        raw_product.get("leaf_category")
        or raw_product.get("part_type")
        or raw_product.get("partType")
        or ""
    )
    hay = f"{group} {title} {leaf}".lower()
    # Lens / glass / accessory titles often include a phone model — never keep gross VAT.
    if any(part in hay for part in _NEVER_GROSS_VAT_NEEDLES):
        return False
    if "battery" in hay and "battery cover" not in hay:
        return False
    try:
        from category_groups import is_smartphone_product

        if is_smartphone_product(raw_product):
            return True
    except Exception:
        pass
    if any(
        needle in hay
        for needle in (
            "smartphone",
            "telemovel",
            "telemóvel",
            "mobile phone",
            "tablet",
        )
    ):
        return True
    return False


def apply_vat_display_price(
    unit: float,
    raw_product: dict,
    *,
    account_country: str | None = None,
    delivery_country: str | None = None,
) -> float:
    if not (unit > 0) or not prices_exclude_vat(
        account_country=account_country,
        delivery_country=delivery_country,
    ):
        return round(float(unit), 2)
    if is_mobile_phone_product(raw_product):
        return round(float(unit), 2)
    return round(float(unit) / (1 + PORTUGAL_VAT_RATE), 2)


async def resolve_product(
    product_id: str,
    *,
    fetch_woo: Optional[Callable] = None,
    fetch_memory: Optional[Callable] = None,
    fetch_mongo: Optional[Callable] = None,
) -> Optional[dict]:
    if fetch_woo:
        doc = await fetch_woo(product_id)
        if doc:
            return doc
    if fetch_memory:
        doc = fetch_memory(product_id)
        if doc:
            return doc
    if fetch_mongo:
        doc = await fetch_mongo(product_id)
        if doc:
            return doc
    return None


def _dealer_tier_for_user(user: Optional[dict]) -> str:
    """enrich_product_pricing expects a tier string, not the user dict."""
    if not user:
        return "standard"
    return str(user.get("dealerTier") or user.get("dealer_tier") or "standard")


def unit_price_for_user(
    raw_product: dict,
    user: Optional[dict],
    *,
    account_country: str | None = None,
    delivery_country: str | None = None,
) -> dict[str, Any]:
    """Return sanitized display fields + authoritative unit price for this viewer."""
    enriched = enrich_product_pricing(dict(raw_product), _dealer_tier_for_user(user))
    clean = sanitize_product(enriched, user)
    title = (
        str(clean.get("title") or clean.get("name") or raw_product.get("title") or raw_product.get("name") or "")
        .strip()
        or "Product"
    )
    image = ""
    if clean.get("image"):
        image = str(clean.get("image")).strip()
    elif isinstance(clean.get("images"), list) and clean["images"]:
        image = str(clean["images"][0] or "").strip()
    elif raw_product.get("image"):
        image = str(raw_product.get("image")).strip()
    acct = account_country
    if acct is None and user:
        acct = user.get("country") or user.get("shipping_country")
    delivery = delivery_country
    unit = apply_vat_display_price(
        float(clean.get("price") or 0),
        raw_product if isinstance(raw_product, dict) else clean,
        account_country=acct,
        delivery_country=delivery,
    )
    return {
        "product_id": str(clean.get("id") or raw_product.get("id") or ""),
        "title": title,
        "brand": str(clean.get("brand") or ""),
        "price": unit,
        "image": image,
    }


async def recalculate_line_items(
    items: list,
    user: Optional[dict],
    *,
    fetch_product,
    delivery_country: str | None = None,
    account_country: str | None = None,
) -> tuple[list[dict], float]:
    """
    Rebuild line items from DB prices for the authenticated user role.
    `items` may be pydantic models or dicts with product_id + quantity (+ optional title/image).
    """
    lines: list[dict] = []
    subtotal = 0.0
    acct = account_country
    if acct is None and user:
        acct = user.get("country") or user.get("shipping_country")
    for raw in items:
        if hasattr(raw, "model_dump"):
            data = raw.model_dump()
        elif hasattr(raw, "dict"):
            data = raw.dict()
        else:
            data = dict(raw)
        pid = str(data.get("product_id") or "").strip()
        qty = int(data.get("quantity") or 0)
        if not pid or qty < 1:
            raise ValueError("Each item needs product_id and quantity >= 1")
        product = await fetch_product(pid)
        if not product:
            raise ValueError(f"Product not found: {pid}")
        priced = unit_price_for_user(
            product,
            user,
            account_country=acct,
            delivery_country=delivery_country,
        )
        unit = priced["price"]
        line_total = round(unit * qty, 2)
        line = {
            "product_id": pid,
            "title": priced["title"] or str(data.get("title") or "").strip() or "Product",
            "brand": priced["brand"] or str(data.get("brand") or ""),
            "price": unit,
            "quantity": qty,
            "line_total": line_total,
            "image": priced["image"] or str(data.get("image") or "").strip(),
        }
        lines.append(line)
        subtotal += line_total
    return lines, round(subtotal, 2)
