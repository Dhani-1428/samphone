"""
Normalize admin / image-finder product uploads to catalogue-safe JPEGs.

Contract (server.py admin upload + image_finder_api):
  - process_product_upload_safe(data, preserve_crop=False) -> dict
  - On success with processing: {"processed": True, "data": bytes, "ext": ".jpg"}
  - On skip / unavailable Pillow: {"processed": False} (caller keeps original bytes)

Does NOT rewrite remote PT CDN catalogue originals. Only transforms bytes that
are being written under uploads/products/.
"""
from __future__ import annotations

import io
import logging
from typing import Any

logger = logging.getLogger(__name__)

TARGET_SIZE = 1080
JPEG_QUALITY = 88


def process_product_upload_safe(data: bytes, *, preserve_crop: bool = False) -> dict[str, Any]:
    """
    Safely normalize an uploaded product image.

    Returns processed=False when Pillow is unavailable or the bytes cannot be
    decoded — never raises for ordinary bad images.
    """
    if not data:
        return {"processed": False}
    try:
        from PIL import Image, ImageOps
    except Exception as exc:  # pragma: no cover - environment without Pillow
        logger.warning("product_image_process: Pillow unavailable (%s); skipping normalize", exc)
        return {"processed": False}

    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            background = Image.new("RGB", rgba.size, (255, 255, 255))
            background.paste(rgba, mask=rgba.split()[-1])
            img = background
        else:
            img = img.convert("RGB")

        if preserve_crop:
            # Admin crop UI already framed a square; only resize to target.
            img = ImageOps.fit(img, (TARGET_SIZE, TARGET_SIZE), method=Image.Resampling.LANCZOS)
        else:
            # Letterbox onto white 1080×1080 (match existing catalogue squares).
            img = ImageOps.contain(img, (TARGET_SIZE, TARGET_SIZE), method=Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", (TARGET_SIZE, TARGET_SIZE), (255, 255, 255))
            ox = (TARGET_SIZE - img.width) // 2
            oy = (TARGET_SIZE - img.height) // 2
            canvas.paste(img, (ox, oy))
            img = canvas

        out = io.BytesIO()
        img.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
        return {"processed": True, "data": out.getvalue(), "ext": ".jpg"}
    except Exception as exc:
        logger.warning("product_image_process: normalize failed (%s); keeping original", exc)
        return {"processed": False}
