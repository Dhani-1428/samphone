"""Known PT model members missing from clone/seed — fill from Woo Store API."""
from __future__ import annotations

import json
import logging
import re
import urllib.request
from typing import Any, Optional
from uuid import NAMESPACE_URL, uuid5

logger = logging.getLogger(__name__)

# iPhone 17E (WC category 1959). 50652 never existed on PT.
MODEL_KNOWN_GAP_WC_IDS: dict[int, list[int]] = {
    1959: [
        50653,
        50654,
        50655,  # BACK COVER+FRAME Black/White/Soft Pink
        50670,  # CAMERA LENS PACK (Parts)
        50656,
        50657,
        50658,  # BACK COVER WITH FLEX
        50659,
        50660,
        50662,  # BACK COVER WITHOUT FLEX
    ],
}

_MODEL_NAME_TO_WC: dict[str, int] = {
    "iphone 17e": 1959,
    "iphone-17e": 1959,
    "iphone17e": 1959,
}

_PLACEHOLDER = "https://www.samphone.pt/wp-content/uploads/woocommerce-placeholder.png"
_cache: dict[int, dict[str, Any]] = {}


def resolve_gap_model_wc_id(
    model: Optional[str] = None,
    model_wc_id: Optional[int] = None,
) -> Optional[int]:
    if model_wc_id is not None:
        try:
            mid = int(model_wc_id)
        except (TypeError, ValueError):
            mid = None
        if mid in MODEL_KNOWN_GAP_WC_IDS:
            return mid
    raw = (model or "").strip().lower()
    if not raw:
        return None
    compact = re.sub(r"[^a-z0-9]+", "", raw)
    spaced = re.sub(r"[-_]+", " ", raw).strip()
    spaced = re.sub(r"\s+", " ", spaced)
    for key, wc in _MODEL_NAME_TO_WC.items():
        if key.replace("-", "") == compact or key.replace("-", " ") == spaced:
            return wc
    return None


def _fetch_pt_product(wc_id: int) -> Optional[dict[str, Any]]:
    if wc_id in _cache:
        return dict(_cache[wc_id])
    url = f"https://www.samphone.pt/wp-json/wc/store/v1/products/{int(wc_id)}"
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "SamphoneEU-GapFill/1.0", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        logger.debug("PT store gap fetch failed id=%s", wc_id, exc_info=True)
        return None
    title = (data.get("name") or "").strip()
    if not title:
        return None
    prices = data.get("prices") or {}
    raw_price = prices.get("price") or prices.get("regular_price") or "0"
    try:
        price = float(raw_price) / (10 ** int(prices.get("currency_minor_unit") or 2))
    except Exception:
        price = 0.0
    images = []
    for img in data.get("images") or []:
        src = (img.get("src") or "").strip()
        if src:
            images.append(src)
    if not images:
        images = [_PLACEHOLDER]
    try:
        from product_taxonomy import assign_taxonomy, api_category_for_top

        tax = assign_taxonomy(title=title)
        top = str(tax.get("top") or "parts")
        category = api_category_for_top(top)
        part_type = str(tax.get("sub") or "")
    except Exception:
        category = "Phone Parts"
        part_type = "housing"
    if re.search(r"camera\s+lens\s+pack", title, re.I):
        category = "Phone Parts"
        part_type = "cameras"
    doc = {
        "id": str(uuid5(NAMESPACE_URL, f"wc:{wc_id}")),
        "wc_id": int(wc_id),
        "title": title,
        "name": title,
        "category": category,
        "brand": "Apple",
        "subcategory": "Apple",
        "model": "iPhone 17E",
        "model_wc_id": 1959,
        "part_type": part_type,
        "leaf_category": "",
        "sku": str(data.get("sku") or ""),
        "price": price,
        "image": images[0],
        "images": images,
        "best_seller": False,
        "new_arrival": False,
        "rating": 0.0,
        "reviews": 0,
        "description": title,
        "specs": {"Condition": "New", "Brand": "Apple"},
        "variants": [],
        "in_stock": True,
        "stock_quantity": 9999,
        "stock_status": "instock",
        "retailPrice": price,
        "regularPrice": price,
    }
    _cache[wc_id] = dict(doc)
    return doc


def gap_products_for_model(
    *,
    model: Optional[str] = None,
    model_wc_id: Optional[int] = None,
    brand: Optional[str] = None,
    existing_wc_ids: Optional[set[int]] = None,
) -> list[dict[str, Any]]:
    mid = resolve_gap_model_wc_id(model=model, model_wc_id=model_wc_id)
    if mid is None:
        return []
    have = existing_wc_ids or set()
    out: list[dict[str, Any]] = []
    for wc_id in MODEL_KNOWN_GAP_WC_IDS.get(mid, []):
        if int(wc_id) in have:
            continue
        doc = _fetch_pt_product(int(wc_id))
        if not doc:
            continue
        if brand:
            doc["brand"] = brand
            doc["subcategory"] = brand
        # Keep model label from caller when we have one.
        if model and str(model).strip():
            label = re.sub(r"[-_]+", " ", str(model)).strip()
            label = re.sub(r"\s+", " ", label)
            if label:
                doc["model"] = label.title().replace("Iphone", "iPhone")
        doc["model_wc_id"] = int(mid)
        out.append(doc)
    return out


def merge_gap_products(
    products: list[dict[str, Any]],
    *,
    model: Optional[str] = None,
    model_wc_id: Optional[int] = None,
    brand: Optional[str] = None,
) -> list[dict[str, Any]]:
    if not (model_wc_id is not None or model):
        return products
    have: set[int] = set()
    for p in products:
        try:
            have.add(int(p.get("wc_id") or 0))
        except (TypeError, ValueError):
            pass
    have.discard(0)
    gaps = gap_products_for_model(
        model=model,
        model_wc_id=model_wc_id,
        brand=brand,
        existing_wc_ids=have,
    )
    if not gaps:
        return products
    return list(products) + gaps
