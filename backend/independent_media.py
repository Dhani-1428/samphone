"""Independent media origin for EU/PT platform isolation.

Product and banner bytes are served from this platform's own storage.
Runtime shopping never fetches samphone.pt WordPress uploads.

No object-storage vendor is assumed. Default backend is local filesystem
under MEDIA_ROOT. A later operator can point MEDIA_ROOT at a mounted volume.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional
from urllib.parse import unquote, urlparse

logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent
PT_HOSTS = {"samphone.pt", "www.samphone.pt"}
UPLOAD_RE = re.compile(r"/wp-content/uploads/([^?&#]+)", re.I)
SAFE_REL_RE = re.compile(r"^[A-Za-z0-9._\-/]+$")

# 1x1 PNG placeholder generated locally; not fetched from either website.
_PLACEHOLDER_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf"
    b"\xc0\x00\x00\x00\x03\x00\x01\x00\x05\xfe\xd4\xef\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _truthy(name: str, default: str = "1") -> bool:
    return (os.environ.get(name) or default).strip().lower() in {"1", "true", "yes", "on"}


def media_independence_enabled() -> bool:
    return _truthy("PLATFORM_MEDIA_INDEPENDENT", "1")


def media_root() -> Path:
    raw = (os.environ.get("MEDIA_ROOT") or "").strip()
    path = Path(raw) if raw else (ROOT_DIR / "media")
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def media_public_origin() -> str:
    return (
        os.environ.get("MEDIA_PUBLIC_ORIGIN")
        or os.environ.get("PUBLIC_API_URL")
        or ""
    ).strip().rstrip("/")


def placeholder_relpath() -> str:
    return "placeholders/product.png"


def ensure_placeholder() -> Path:
    dest = media_root() / placeholder_relpath()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists() or dest.stat().st_size < 8:
        dest.write_bytes(_PLACEHOLDER_PNG)
    return dest


def public_media_url(relpath: str) -> str:
    rel = relpath.lstrip("/")
    origin = media_public_origin()
    path = f"/media/{rel}"
    return f"{origin}{path}" if origin else path


def placeholder_url() -> str:
    ensure_placeholder()
    return public_media_url(placeholder_relpath())


def _host(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except Exception:
        return ""


def extract_upload_relpath(url: str) -> str:
    raw = unquote((url or "").strip())
    match = UPLOAD_RE.search(raw)
    if not match:
        return ""
    rel = match.group(1).lstrip("/")
    if ".." in rel or rel.startswith("/") or not SAFE_REL_RE.match(rel):
        return ""
    return rel


def is_pt_hosted_url(url: str) -> bool:
    host = _host(url)
    return host in PT_HOSTS or bool(re.search(r"(?:^|//)(?:www\.)?samphone\.pt/", url or "", re.I))


def rewrite_media_url(url: str | None, *, missing_as_placeholder: bool = True) -> str:
    """Rewrite PT WordPress media to this platform. Never return a PT URL."""
    raw = (url or "").strip()
    if not raw:
        return ""
    if not media_independence_enabled():
        return raw
    if raw.startswith("/media/") or raw.startswith("/banners/") or raw.startswith("/uploads/"):
        origin = media_public_origin()
        return f"{origin}{raw}" if origin else raw
    host = _host(raw)
    origin_host = _host(media_public_origin()) if media_public_origin() else ""
    if host and origin_host and host == origin_host and "/media/" in raw:
        return raw
    if host in {"samphone.eu", "www.samphone.eu"} and "/banners/" in raw:
        return raw
    upload = extract_upload_relpath(raw)
    if upload and (is_pt_hosted_url(raw) or "wp-content/uploads/" in raw):
        rel = f"wp-content/uploads/{upload}"
        local = media_root() / rel
        if local.is_file():
            return public_media_url(rel)
        enqueue_missing_media(rel, source_url=raw)
        return public_media_url(rel)
    if is_pt_hosted_url(raw):
        return placeholder_url() if missing_as_placeholder else ""
    return raw


def rewrite_product_media(product: dict[str, Any] | None) -> dict[str, Any] | None:
    if not product or not media_independence_enabled():
        return product
    out = dict(product)
    images = []
    for item in out.get("images") or []:
        if isinstance(item, dict):
            src = rewrite_media_url(str(item.get("src") or ""))
            if src:
                images.append({**item, "src": src})
        else:
            src = rewrite_media_url(str(item or ""))
            if src:
                images.append(src)
    image = rewrite_media_url(str(out.get("image") or ""))
    if not image and images:
        first = images[0]
        image = first.get("src") if isinstance(first, dict) else str(first)
    if image and not images:
        images = [image]
    out["image"] = image
    out["images"] = images
    variants = []
    for variant in out.get("color_variants") or []:
        if not isinstance(variant, dict):
            continue
        row = dict(variant)
        if row.get("image"):
            row["image"] = rewrite_media_url(str(row.get("image") or ""))
        variants.append(row)
    if variants:
        out["color_variants"] = variants
    permalink = str(out.get("permalink") or "")
    if is_pt_hosted_url(permalink):
        platform = (os.environ.get("SYNC_PLATFORM_ID") or "eu").strip().lower()
        default_site = "https://www.samphone.pt"
        site = (
            os.environ.get("PUBLIC_SITE_URL")
            or os.environ.get("SITE_URL")
            or os.environ.get("VITE_SITE_URL")
            or default_site
        ).strip().rstrip("/")
        slug = str(out.get("slug") or out.get("wc_id") or "").strip()
        out["permalink"] = f"{site}/product/{slug}" if slug else site
    return out


def rewrite_banner_item(item: dict[str, Any]) -> dict[str, Any]:
    out = dict(item)
    for key in ("src", "image", "image_url", "url"):
        if out.get(key):
            rewritten = rewrite_media_url(str(out.get(key) or ""))
            if key == "url" and rewritten == placeholder_url() and not extract_upload_relpath(str(item.get(key) or "")):
                continue
            out[key] = rewritten
    return out


def resolve_media_file(relpath: str) -> Optional[Path]:
    rel = unquote((relpath or "").lstrip("/"))
    if not rel or ".." in rel or rel.startswith("/") or not SAFE_REL_RE.match(rel):
        return None
    root = media_root()
    candidate = (root / rel).resolve()
    if not str(candidate).startswith(str(root)):
        return None
    if candidate.is_file():
        return candidate
    return None


_MAX_MEDIA_BYTES = 8 * 1024 * 1024
_PT_MEDIA_ORIGIN = "https://www.samphone.pt"


def ensure_cached_media(relpath: str) -> Optional[Path]:
    """Serve a local file, filling the cache from the PT upload once if needed."""
    found = resolve_media_file(relpath)
    if found:
        return found
    rel = unquote((relpath or "").lstrip("/"))
    if not rel.startswith("wp-content/uploads/"):
        return None
    if ".." in rel or not SAFE_REL_RE.match(rel):
        return None
    source = f"{_PT_MEDIA_ORIGIN}/{rel}"
    req = urllib.request.Request(
        source,
        headers={
            "User-Agent": "SamphoneMediaCache/1.0",
            "Accept": "image/png,image/jpeg,image/*;q=0.8,*/*;q=0.5",
            "Referer": "https://www.samphone.pt/",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = resp.read(_MAX_MEDIA_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, ValueError):
        logger.info("media cache fill failed for %s", rel, exc_info=True)
        return None
    if not data or len(data) > _MAX_MEDIA_BYTES:
        return None
    try:
        store_media_bytes(rel, data)
    except ValueError:
        return None
    return resolve_media_file(rel)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def store_media_bytes(relpath: str, data: bytes, *, expected_sha256: str = "") -> dict[str, Any]:
    rel = (relpath or "").lstrip("/")
    if not rel or ".." in rel or not SAFE_REL_RE.match(rel):
        raise ValueError("invalid media path")
    if not data:
        raise ValueError("empty media payload")
    digest = hashlib.sha256(data).hexdigest()
    if expected_sha256 and expected_sha256.lower() != digest:
        raise ValueError("checksum mismatch")
    dest = (media_root() / rel).resolve()
    if not str(dest).startswith(str(media_root())):
        raise ValueError("invalid media path")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and sha256_file(dest) == digest:
        return {"ok": True, "duplicate": True, "path": rel, "sha256": digest, "bytes": dest.stat().st_size}
    dest.write_bytes(data)
    return {"ok": True, "duplicate": False, "path": rel, "sha256": digest, "bytes": len(data)}


_MISSING: dict[str, str] = {}


def enqueue_missing_media(relpath: str, *, source_url: str = "") -> None:
    rel = (relpath or "").lstrip("/")
    if not rel:
        return
    _MISSING[rel] = source_url
    try:
        from platform_sync_bus import enqueue_media_job

        enqueue_media_job(rel, source_url=source_url)
    except Exception:
        logger.debug("media job enqueue skipped for %s", rel, exc_info=True)


def pending_missing_media() -> dict[str, str]:
    return dict(_MISSING)


def independent_banner_urls() -> list[str]:
    files = [
        "hero-18-pro-max.webp",
        "hero-screens-desde-790.webp",
        "hero-glass-cable-offer.webp",
        "hero-iphone17-promo.webp",
        "hero-cases-promo.webp",
        "hero-oled-new-arrivals.webp",
    ]
    urls: list[str] = []
    root = media_root() / "banners"
    for name in files:
        if (root / name).is_file():
            urls.append(public_media_url(f"banners/{name}"))
    if urls:
        return urls
    # Fall back to the live EU hero set. SITE_URL may still be samphone.pt,
    # and rewrite_media_url turns PT banner URLs into placeholders.
    origin = (
        os.environ.get("PUBLIC_BANNER_ORIGIN")
        or "https://samphone.eu"
    ).strip().rstrip("/")
    return [f"{origin}/banners/{name}" for name in files]


def copy_local_file(src: Path, relpath: str) -> dict[str, Any]:
    data = src.read_bytes()
    return store_media_bytes(relpath, data)
