"""Nearby DPD Pickup (Ponto) lookup via the public Geopost parcel-shop API.

Returns store numbers in the PT##### form required by business.dpd.pt
(`pickup_store_receiver.number`).
"""

from __future__ import annotations

import logging
import math
import re
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)

_PICKUP_API = "https://pickup.dpd.cz/api/GetParcelShopsByAddress"
_PONTO_ID_RE = re.compile(r"^PT\d{5}$", re.I)


def format_pt_postcode(raw: str) -> str:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 7:
        return f"{digits[:4]}-{digits[4:]}"
    return (raw or "").strip()


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def normalize_ponto_id(value: str) -> str:
    raw = (value or "").strip().upper()
    if _PONTO_ID_RE.match(raw):
        return raw
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 5:
        return f"PT{digits}"
    return raw


def is_valid_ponto_id(value: str) -> bool:
    return bool(_PONTO_ID_RE.match(normalize_ponto_id(value)))


def _street_line(item: dict[str, Any]) -> str:
    street = str(item.get("street") or "").strip()
    house = str(item.get("house_number") or "").strip()
    if street and house:
        return f"{street} {house}"
    return street or house


def _map_item(item: dict[str, Any], *, origin: Optional[tuple[float, float]] = None) -> dict[str, Any]:
    lat = item.get("latitude")
    lon = item.get("longitude")
    try:
        lat_f = float(lat) if lat is not None else None
        lon_f = float(lon) if lon is not None else None
    except (TypeError, ValueError):
        lat_f = lon_f = None
    distance_km: Optional[float] = None
    if origin and lat_f is not None and lon_f is not None:
        distance_km = round(haversine_km(origin[0], origin[1], lat_f, lon_f), 3)
    postcode = format_pt_postcode(str(item.get("postcode") or ""))
    return {
        "id": normalize_ponto_id(str(item.get("id") or "")),
        "name": str(item.get("company") or "").strip(),
        "street": _street_line(item),
        "house_number": str(item.get("house_number") or "").strip(),
        "city": str(item.get("city") or "").strip().title(),
        "postcode": postcode,
        "latitude": lat_f,
        "longitude": lon_f,
        "distance_km": distance_km,
        "network_type": str(item.get("pickup_network_type") or "").strip() or None,
    }


_PONTO_NOTE_RE = re.compile(r"\[DPD_PONTO\](\{.*?\})(?:\n|$)", re.S)


def encode_ponto_note(ponto: dict[str, Any], *, customer_address: str = "") -> str:
    """Compact machine-readable block for order.notes."""
    import json

    payload = {
        "id": normalize_ponto_id(str(ponto.get("id") or "")),
        "name": str(ponto.get("name") or "").strip()[:80],
        "street": str(ponto.get("street") or "").strip()[:80],
        "city": str(ponto.get("city") or "").strip()[:60],
        "postcode": format_pt_postcode(str(ponto.get("postcode") or "")),
    }
    lines = [f"[DPD_PONTO]{json.dumps(payload, ensure_ascii=False)}"]
    human = f"DPD Ponto {payload['id']}: {payload['name']}, {payload['street']}, {payload['postcode']} {payload['city']}".strip()
    lines.append(human)
    if customer_address.strip():
        lines.append(f"Customer address: {customer_address.strip()}")
    return "\n".join(lines)


def parse_ponto_from_notes(notes: str | None) -> Optional[dict[str, Any]]:
    import json

    text = notes or ""
    match = _PONTO_NOTE_RE.search(text)
    if not match:
        return None
    try:
        data = json.loads(match.group(1))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    pid = normalize_ponto_id(str(data.get("id") or ""))
    if not pid:
        return None
    return {
        "id": pid,
        "name": str(data.get("name") or "").strip(),
        "street": str(data.get("street") or "").strip(),
        "city": str(data.get("city") or "").strip(),
        "postcode": format_pt_postcode(str(data.get("postcode") or "")),
    }


async def search_pickup_points(
    *,
    address: str = "",
    postal_code: str = "",
    city: str = "",
    country: str = "PT",
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Return nearby DPD Pontos ordered by the provider (nearest first)."""
    parts = [p.strip() for p in (address, postal_code, city, country) if p and str(p).strip()]
    query = ", ".join(parts) if parts else (postal_code or city or address or "").strip()
    if not query:
        return []
    want = max(1, min(int(limit or 10), 20))
    params = {"address": query, "limit": want, "lang": "pt"}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(25.0, connect=10.0)) as client:
            response = await client.get(_PICKUP_API, params=params)
            response.raise_for_status()
            payload = response.json()
    except Exception:
        logger.exception("DPD pickup point search failed for %r", query)
        raise

    if not isinstance(payload, dict) or payload.get("status") != "ok":
        message = ""
        if isinstance(payload, dict):
            message = str(payload.get("message") or "")
        raise RuntimeError(message or "DPD pickup search failed")

    items = ((payload.get("data") or {}) if isinstance(payload.get("data"), dict) else {}).get("items")
    if not isinstance(items, list):
        return []

    mapped: list[dict[str, Any]] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        row = _map_item(raw)
        if not row["id"] or not is_valid_ponto_id(row["id"]):
            # Keep non-PT ids if provider returns them for other countries.
            if not row["id"]:
                continue
        if not row["name"]:
            continue
        mapped.append(row)
    return mapped[:want]
