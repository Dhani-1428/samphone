"""Infer device model names from product titles when Woo model categories are missing."""
from __future__ import annotations

import re
from typing import Iterable, Optional

_SPACE = re.compile(r"\s+")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")

_IPHONE = re.compile(
    r"\b(?:i\s*phone|iphone)\s*"
    r"(se(?:\s*\(?\s*20\d{2}\s*\)?)?|xs\s*max|xs|xr|x|"
    r"\d{1,2}\s*pro\s*max|\d{1,2}\s*pro|\d{1,2}\s*plus|\d{1,2}\s*air|"
    r"\d{1,2}\s*mini|\d{1,2}\s*e|\d{1,2}e|\d{1,2})\b",
    re.I,
)
_IPAD = re.compile(
    r"\b(?:i\s*pad|ipad)\s*(pro|air|mini)?\s*(\d{1,2}(?:\.\d)?)?",
    re.I,
)
_GALAXY = re.compile(
    r"\b(?:samsung\s+)?galaxy\s*"
    r"(z\s*(?:fold|flip)\s*\d{0,2}|s\s*\d{1,2}\s*(?:ultra|plus|fe|\+|e)?|"
    r"a\s*\d{1,2}(?:s)?|m\s*\d{1,2}|note\s*\d{1,2})\b",
    re.I,
)
_PIXEL = re.compile(r"\bpixel\s*(\d{1,2})\s*(pro|a)?\b", re.I)
_REDMI = re.compile(r"\b(?:xiaomi\s+)?(redmi|poco)\s*(note\s*)?(\d{1,2}\w*)\b", re.I)


def normalize_model_key(name: str) -> str:
    raw = (name or "").strip().lower().replace("i phone", "iphone").replace("i pad", "ipad")
    return _NON_ALNUM.sub("", raw)


def _clean(text: str) -> str:
    return _SPACE.sub(" ", (text or "").strip())


def infer_device_model_from_title(title: str, brand: str = "") -> Optional[str]:
    """Return a canonical device model found in a product title, if any."""
    raw = _clean(title)
    if not raw:
        return None
    b = (brand or "").strip().lower()
    low = raw.lower()

    if b in {"", "apple", "iphone", "all"} or "iphone" in low or "i phone" in low or "ipad" in low:
        m = _IPHONE.search(raw)
        if m:
            src = _clean(m.group(1))
            src_low = src.lower().replace(" ", "").replace("(", "").replace(")", "")
            if src_low.startswith("se"):
                year = re.search(r"20\d{2}", src_low)
                return f"iPhone SE {year.group(0)}" if year else "iPhone SE"
            if src_low in {"x", "xs", "xr", "xsmax"}:
                return {"x": "iPhone X", "xs": "iPhone XS", "xr": "iPhone XR", "xsmax": "iPhone XS Max"}[src_low]
            if src_low.endswith("promax"):
                return f"iPhone {src_low[:-6]} Pro Max"
            if src_low.endswith("pro"):
                return f"iPhone {src_low[:-3]} Pro"
            if src_low.endswith("plus"):
                return f"iPhone {src_low[:-4]} Plus"
            if src_low.endswith("air"):
                return f"iPhone {src_low[:-3]} Air"
            if src_low.endswith("mini"):
                return f"iPhone {src_low[:-4]} Mini"
            if src_low.endswith("e") and src_low[:-1].isdigit():
                return f"iPhone {src_low[:-1]}E"
            if src_low.isdigit():
                return f"iPhone {src_low}"
        if b in {"apple", "iphone"} or "ipad" in low or "i pad" in low:
            m = _IPAD.search(raw)
            if m and (m.group(1) or m.group(2)):
                family = (m.group(1) or "").strip().title()
                gen = (m.group(2) or "").strip()
                label = "iPad"
                if family:
                    label += f" {family}"
                if gen:
                    label += f" {gen}"
                return label

    if b in {"", "samsung", "galaxy", "all"} or "galaxy" in low or "samsung" in low:
        m = _GALAXY.search(raw)
        if m:
            token = _clean(m.group(1))
            token = re.sub(r"\s+", " ", token)
            parts = token.split(" ")
            head = parts[0].upper() if parts[0][:1].lower() in {"s", "a", "m"} else parts[0].title()
            rest = " ".join(p.upper() if p.lower() in {"ultra", "plus", "fe"} else p.title() for p in parts[1:])
            return f"Galaxy {head}{(' ' + rest) if rest else ''}".replace("  ", " ").strip()

    if b in {"", "google pixel", "google", "pixel", "all"} or "pixel" in low:
        m = _PIXEL.search(raw)
        if m:
            extra = f" {m.group(2).title()}" if m.group(2) else ""
            return f"Pixel {m.group(1)}{extra}"

    if b in {"", "xiaomi", "redmi", "poco", "all"} or "redmi" in low or "poco" in low:
        m = _REDMI.search(raw)
        if m:
            family = m.group(1).title()
            note = " Note" if m.group(2) else ""
            return f"{family}{note} {m.group(3)}".replace("  ", " ")

    return None


def merge_inferred_models(
    existing: Iterable[dict],
    titles: Iterable[str],
    *,
    brand: str,
) -> list[dict]:
    """Add missing device models inferred from titles. Synthetic rows use wc_id 0."""
    items = [dict(row) for row in existing]
    seen = {normalize_model_key(str(row.get("name") or "")) for row in items}
    counts: dict[str, int] = {}
    labels: dict[str, str] = {}
    for title in titles:
        name = infer_device_model_from_title(str(title or ""), brand)
        if not name:
            continue
        key = normalize_model_key(name)
        if not key:
            continue
        counts[key] = counts.get(key, 0) + 1
        labels.setdefault(key, name)
    brand_label = (brand or "").strip() or "Other"
    if brand_label.lower() in {"iphone", "apple"}:
        brand_label = "Apple"
    for key, count in counts.items():
        if key in seen:
            continue
        seen.add(key)
        items.append(
            {
                "wc_id": 0,
                "name": labels[key],
                "slug": "",
                "brand": brand_label,
                "count": int(count),
                "parent": 0,
                "inferred": True,
            }
        )
    return items
