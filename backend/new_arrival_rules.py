"""New Arrival membership: auto for non-parts, admin-only for parts."""
from __future__ import annotations

from typing import Any, Iterable, Optional

NEW_ARRIVAL_CAP = 200


def product_is_part(product: dict[str, Any] | None) -> bool:
    """True for repair parts. Accessories, tools, cards, phones, etc. are not parts."""
    if not product:
        return False
    top = str(product.get("taxonomy_top") or "").strip().lower()
    if top == "parts":
        return True
    if top == "accessories":
        return False
    category = str(product.get("category") or "").strip()
    if category == "Phone Parts":
        return True
    title = str(product.get("title") or product.get("name") or "").strip()
    if not title:
        return False
    try:
        from product_taxonomy import assign_taxonomy

        asg = assign_taxonomy(
            title=title,
            leaf=str(product.get("leaf_category") or ""),
            part_type=str(product.get("part_type") or ""),
            category=category,
        )
        return str(asg.get("top") or "") == "parts"
    except Exception:
        return category == "Phone Parts"


def product_admin_flagged_new(product: dict[str, Any] | None) -> bool:
    if not product:
        return False
    if product.get("new_arrival") is True:
        return True
    raw = str(product.get("samphone_new_arrival") or "").strip().lower()
    return raw in {"1", "true", "yes"}


def _sort_key(product: dict[str, Any]) -> tuple:
    created = str(product.get("created_at") or product.get("updated_at") or "")
    try:
        wc_id = int(product.get("wc_id") or 0)
    except (TypeError, ValueError):
        wc_id = 0
    return (created, wc_id)


def _dedupe_key(product: dict[str, Any]) -> str:
    wc = product.get("wc_id")
    if wc not in (None, "", 0, "0"):
        return f"wc:{wc}"
    return f"id:{product.get('id') or product.get('cloudId') or id(product)}"


def select_new_arrivals(
    *,
    newest_non_parts: Iterable[dict[str, Any]],
    flagged_parts: Iterable[dict[str, Any]],
    cap: int = NEW_ARRIVAL_CAP,
) -> list[dict[str, Any]]:
    """Newest non-parts fill the rail; admin-flagged parts are always kept."""
    limit = max(1, min(int(cap or NEW_ARRIVAL_CAP), NEW_ARRIVAL_CAP))
    flagged: list[dict[str, Any]] = []
    auto: list[dict[str, Any]] = []
    seen: set[str] = set()

    for product in flagged_parts:
        if not product or not product_is_part(product):
            continue
        key = _dedupe_key(product)
        if key in seen:
            continue
        seen.add(key)
        item = dict(product)
        item["new_arrival"] = True
        flagged.append(item)

    for product in newest_non_parts:
        if not product or product_is_part(product):
            continue
        key = _dedupe_key(product)
        if key in seen:
            continue
        seen.add(key)
        item = dict(product)
        item["new_arrival"] = True
        auto.append(item)

    flagged.sort(key=_sort_key, reverse=True)
    auto.sort(key=_sort_key, reverse=True)

    if len(flagged) >= limit:
        return flagged[:limit]

    room = limit - len(flagged)
    merged = flagged + auto[:room]
    merged.sort(key=_sort_key, reverse=True)
    return merged[:limit]


def collect_from_catalog_rows(
    rows: Iterable[dict[str, Any]],
    *,
    cap: int = NEW_ARRIVAL_CAP,
    flagged_ids: Optional[set[str]] = None,
) -> list[dict[str, Any]]:
    """Select from an in-memory catalog (seed / fallback)."""
    flagged_ids = flagged_ids or set()
    newest = sorted(rows, key=_sort_key, reverse=True)
    auto: list[dict[str, Any]] = []
    flagged: list[dict[str, Any]] = []
    for product in newest:
        pid = str(product.get("id") or "")
        wc = str(product.get("wc_id") or "")
        admin = product_admin_flagged_new(product) or pid in flagged_ids or wc in flagged_ids
        if product_is_part(product):
            if admin:
                flagged.append(product)
            continue
        auto.append(product)
        if len(auto) >= max(1, min(int(cap or NEW_ARRIVAL_CAP), NEW_ARRIVAL_CAP)) and not flagged_ids:
            # Keep scanning for flagged parts even after auto is full.
            pass
    return select_new_arrivals(newest_non_parts=auto, flagged_parts=flagged, cap=cap)
