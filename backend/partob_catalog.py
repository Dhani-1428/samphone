"""
Partob.com catalogue index for authorized product-image matching.

Uses English product sitemaps (public) which already include image URLs:
  https://partob.com/sitemaps/products-{1..7}.xml

Only use when Samphone has commercial permission from Partob.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

logger = logging.getLogger(__name__)

PARTOB_ORIGIN = "https://partob.com"
SITEMAP_INDEX = f"{PARTOB_ORIGIN}/sitemap.xml"
USER_AGENT = "SamphoneImageFinder/1.0 (+https://www.samphone.eu; authorized image sync)"

_STOP = frozenset(
    {
        "a",
        "an",
        "the",
        "for",
        "with",
        "and",
        "or",
        "of",
        "to",
        "in",
        "on",
        "by",
        "from",
        "oem",
        "without",
        "logo",
        "replacement",
        "compatible",
        "original",
        "premium",
        "soft",
        "hard",
        "full",
        "glue",
        "removable",
        "ic",
        "fhd",
        "hz",
        "120hz",
        "mah",
        "battery",  # type tokens handled separately when scoring
        "adhesive",
        "black",
        "white",
        "gold",
        "blue",
        "red",
        "green",
        "pink",
        "purple",
        "grey",
        "gray",
        "titanium",
        "natural",
        "desert",
        "product",
        "parts",
        "part",
        "dd",
    }
)
# note: type words like battery/screen stay via _TYPE_TOKENS exception below

# Keep these as strong identity tokens even if short.
_TYPE_TOKENS = frozenset(
    {
        "battery",
        "batteries",
        "screen",
        "lcd",
        "oled",
        "incell",
        "digitizer",
        "display",
        "glass",
        "housing",
        "frame",
        "camera",
        "flex",
        "charging",
        "port",
        "speaker",
        "earpiece",
        "vibrator",
        "screwdriver",
        "solder",
        "tweezers",
        "cover",
        "case",
        "charger",
        "cable",
    }
)

_CACHE: dict[str, Any] | None = None
_CACHE_MTIME = 0.0


def _cache_path() -> Path:
    override = (os.environ.get("PARTOB_INDEX_PATH") or "").strip()
    if override:
        return Path(override)
    root = Path(__file__).resolve().parent
    return root / "_scrape" / "partob_product_images.json"


def _http_get(url: str, *, timeout: int = 60) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "*/*",
            "Referer": f"{PARTOB_ORIGIN}/",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def normalize_tokens(text: str) -> list[str]:
    raw = (text or "").lower().replace("_", "-")
    raw = re.sub(r"[^a-z0-9]+", " ", raw)
    out: list[str] = []
    for tok in raw.split():
        if len(tok) < 2:
            continue
        if tok in _STOP and tok not in _TYPE_TOKENS:
            continue
        # Drop pure capacity like 2580mah already split
        if re.fullmatch(r"\d{3,5}", tok):
            continue
        out.append(tok)
    return out


def title_from_slug(slug: str) -> str:
    s = (slug or "").strip().strip("/")
    s = re.sub(r"-+", " ", s)
    return s.strip()


def _english_product_sitemap_urls(index_xml: bytes) -> list[str]:
    root = ET.fromstring(index_xml)
    urls: list[str] = []
    for el in root.iter():
        if not el.tag.endswith("loc"):
            continue
        loc = (el.text or "").strip()
        if not loc:
            continue
        # English only: products-1.xml … products-7.xml (not products-pt / -es / -fr / -it / -de)
        if re.search(r"/sitemaps/products-\d+\.xml$", loc):
            urls.append(loc)
    return sorted(set(urls), key=lambda u: int(re.search(r"products-(\d+)", u).group(1)))  # type: ignore[union-attr]


def _parse_product_sitemap(xml: bytes) -> list[dict[str, str]]:
    root = ET.fromstring(xml)
    ns = {
        "sm": "http://www.sitemaps.org/schemas/sitemap/0.9",
        "image": "http://www.google.com/schemas/sitemap-image/1.1",
    }
    rows: list[dict[str, str]] = []
    for url in root.findall("sm:url", ns):
        loc = (url.findtext("sm:loc", default="", namespaces=ns) or "").strip()
        img = (url.findtext("image:image/image:loc", default="", namespaces=ns) or "").strip()
        if not loc or not img:
            continue
        if "/product/" not in loc:
            continue
        slug = loc.rstrip("/").rsplit("/", 1)[-1]
        title = title_from_slug(slug)
        rows.append(
            {
                "slug": slug,
                "url": loc,
                "title": title,
                "image_url": img.split("?", 1)[0],
            }
        )
    return rows


def build_index(*, force: bool = False) -> dict[str, Any]:
    """Download Partob EN product sitemaps and write a local JSON index."""
    path = _cache_path()
    if path.exists() and not force:
        age = time.time() - path.stat().st_mtime
        max_age = float(os.environ.get("PARTOB_INDEX_MAX_AGE_SEC") or 7 * 24 * 3600)
        if age < max_age:
            return load_index()

    started = time.time()
    index_xml = _http_get(SITEMAP_INDEX)
    smaps = _english_product_sitemap_urls(index_xml)
    if not smaps:
        raise RuntimeError("No English Partob product sitemaps found")

    products: list[dict[str, str]] = []
    seen: set[str] = set()
    for sm in smaps:
        try:
            xml = _http_get(sm, timeout=90)
            for row in _parse_product_sitemap(xml):
                key = row["slug"]
                if key in seen:
                    continue
                seen.add(key)
                products.append(row)
        except Exception as exc:
            logger.warning("Partob sitemap fetch failed %s: %s", sm, exc)

    payload = {
        "source": PARTOB_ORIGIN,
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sitemap_count": len(smaps),
        "product_count": len(products),
        "products": products,
        "ms": int((time.time() - started) * 1000),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    global _CACHE, _CACHE_MTIME
    _CACHE = payload
    _CACHE_MTIME = path.stat().st_mtime
    return payload


def load_index() -> dict[str, Any]:
    global _CACHE, _CACHE_MTIME
    path = _cache_path()
    if not path.exists():
        return build_index(force=True)
    mtime = path.stat().st_mtime
    if _CACHE is not None and _CACHE_MTIME == mtime:
        return _CACHE
    payload = json.loads(path.read_text(encoding="utf-8"))
    _CACHE = payload
    _CACHE_MTIME = mtime
    return payload


def index_status() -> dict[str, Any]:
    path = _cache_path()
    if not path.exists():
        return {
            "ok": True,
            "ready": False,
            "source": PARTOB_ORIGIN,
            "path": str(path),
            "product_count": 0,
            "message": "Index not built yet — run refresh",
        }
    try:
        data = load_index()
    except Exception as exc:
        return {"ok": False, "ready": False, "error": str(exc), "path": str(path)}
    return {
        "ok": True,
        "ready": True,
        "source": PARTOB_ORIGIN,
        "path": str(path),
        "product_count": int(data.get("product_count") or len(data.get("products") or [])),
        "built_at": data.get("built_at"),
        "sitemap_count": data.get("sitemap_count"),
    }


def _score_match(query_tokens: list[str], candidate_tokens: list[str]) -> float:
    if not query_tokens or not candidate_tokens:
        return 0.0
    q = set(query_tokens)
    c = set(candidate_tokens)
    inter = q & c
    if not inter:
        return 0.0
    type_hit = bool(inter & _TYPE_TOKENS) or bool(q & _TYPE_TOKENS and c & _TYPE_TOKENS)
    # Prefer candidates that share model-ish tokens (numbers / brand words).
    modelish = {
        t
        for t in inter
        if t.isdigit()
        or t
        in {
            "iphone",
            "samsung",
            "xiaomi",
            "huawei",
            "oppo",
            "vivo",
            "honor",
            "realme",
            "google",
            "pixel",
            "galaxy",
            "redmi",
            "poco",
        }
    }
    score = len(inter) / max(len(q), 1)
    score += 0.15 * len(modelish)
    if type_hit:
        score += 0.2
    # Soft penalty when candidate has many extra tokens (wrong variant).
    extra = len(c - q)
    if extra > 8:
        score -= 0.1
    # Penalize Pro / Max / Plus / Ultra mismatches so base models don't win variants.
    for marker in ("pro", "max", "plus", "ultra", "mini", "fe"):
        if marker in c and marker not in q:
            score -= 0.35
        if marker in q and marker not in c:
            score -= 0.2
    return score


def find_matches(
    *,
    title: str = "",
    sku: str = "",
    description: str = "",
    limit: int = 5,
    min_score: float = 0.42,
) -> list[dict[str, Any]]:
    """Return ranked Partob candidates for a Samphone product title/SKU/description."""
    data = load_index()
    products = data.get("products") or []
    # Title + description drive matching; SKU is a strong bonus when present in Partob media.
    q_tokens = normalize_tokens(f"{title} {description} {sku}")
    # Prefer title tokens when scoring identity (description can add noise).
    title_tokens = normalize_tokens(f"{title} {sku}")
    if not q_tokens:
        return []

    # Fast path: SKU appears in slug or image filename (e.g. AS118037).
    sku_l = (sku or "").strip().lower()
    scored: list[tuple[float, dict[str, Any]]] = []
    for row in products:
        slug = row.get("slug") or ""
        img = row.get("image_url") or ""
        cand_tokens = normalize_tokens(row.get("title") or slug)
        score = _score_match(q_tokens, cand_tokens)
        # Re-score with title-heavy query so description filler does not drown the match.
        if title_tokens:
            score = max(score, _score_match(title_tokens, cand_tokens))
        if sku_l and len(sku_l) >= 4 and (sku_l in slug.lower() or sku_l in img.lower()):
            score = max(score, 0.95)
        if score < min_score:
            continue
        scored.append(
            (
                score,
                {
                    "source": "partob",
                    "score": round(score, 4),
                    "title": row.get("title") or title_from_slug(slug),
                    "product_url": row.get("url"),
                    "image_url": img,
                    "slug": slug,
                },
            )
        )
    scored.sort(key=lambda x: (-x[0], x[1].get("title") or ""))
    return [item for _, item in scored[: max(1, min(limit, 20))]]


def download_image(image_url: str, *, timeout: int = 45) -> bytes:
    url = (image_url or "").strip()
    if not url.startswith(f"{PARTOB_ORIGIN}/media/"):
        raise ValueError("Only partob.com/media image URLs are allowed")
    try:
        return _http_get(url, timeout=timeout)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Partob image download HTTP {exc.code}") from exc
