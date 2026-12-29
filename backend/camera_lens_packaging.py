"""Packed retail camera lenses vs bare repair-part lens glass."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

_MAP_PATH = Path(__file__).resolve().parent / "data" / "camera_lens_packaging.json"
_LENS_TITLE_RE = re.compile(
    r"\b(?:camera|c[aâ]mara|c[aâ]mera)\s*lens\b|"
    r"\blente\s*c[aâ]mara\b|\blens\s*ring\b|\bcamera\s*glass\b|\blens\s*glass\b",
    re.I,
)
_INTERNAL_CAMERA_RE = re.compile(
    r"front\s*camera|rear\s*camera|back\s*camera|camera\s*module",
    re.I,
)


def unwrap_image_url(url: str | None) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    if "src=" in raw:
        src = (parse_qs(urlparse(raw).query).get("src") or [""])[0].strip()
        if src:
            return src
    return raw


def image_key(url: str | None) -> str:
    raw = unwrap_image_url(url)
    if not raw:
        return ""
    path = urlparse(raw).path or raw
    for marker in ("/wp-content/uploads/", "/uploads/", "/media/"):
        idx = path.find(marker)
        if idx >= 0:
            return path[idx:]
    return path


@lru_cache(maxsize=1)
def _load_map() -> dict[str, Any]:
    try:
        data = json.loads(_MAP_PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return {"by_wc_id": {}, "by_image": {}}
    if not isinstance(data, dict):
        return {"by_wc_id": {}, "by_image": {}}
    return data


def is_camera_lens_title(title: str | None) -> bool:
    name = title or ""
    if _INTERNAL_CAMERA_RE.search(name):
        return False
    return bool(_LENS_TITLE_RE.search(name))


def packed_camera_lens(wc_id: int | str | None = None, image: str | None = None) -> bool | None:
    """True when the SKU photo is retail packaging, False when it is bare glass."""
    data = _load_map()
    by_id = data.get("by_wc_id") or {}
    if wc_id is not None and str(wc_id).strip():
        key = str(int(wc_id)) if str(wc_id).strip().isdigit() else str(wc_id).strip()
        if key in by_id:
            return bool(by_id[key])
    img = unwrap_image_url(image)
    by_image = data.get("by_image") or {}
    if img and img in by_image:
        return bool(by_image[img])
    key = image_key(image)
    if key:
        for stored, packed in by_image.items():
            if image_key(stored) == key:
                return bool(packed)
    return None
