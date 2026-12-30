"""Unit tests for admin upload image normalizer (Pillow optional)."""
from __future__ import annotations

import io

from product_image_process import process_product_upload_safe


def test_empty_bytes_skipped():
    assert process_product_upload_safe(b"") == {"processed": False}


def test_garbage_bytes_skipped():
    out = process_product_upload_safe(b"not-an-image")
    assert out.get("processed") is False


def test_normalize_rgb_when_pillow_available():
    try:
        from PIL import Image
    except ImportError:
        return  # environment without Pillow — skip assert of processed path

    buf = io.BytesIO()
    Image.new("RGB", (200, 100), (10, 20, 30)).save(buf, format="PNG")
    out = process_product_upload_safe(buf.getvalue(), preserve_crop=False)
    assert out["processed"] is True
    assert out["ext"] == ".jpg"
    assert len(out["data"]) > 100
    img = Image.open(io.BytesIO(out["data"]))
    assert img.size == (1080, 1080)
