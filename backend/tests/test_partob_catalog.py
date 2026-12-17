import json
from pathlib import Path

import partob_catalog as pc


def test_normalize_and_title_from_slug():
    title = pc.title_from_slug("battery-for-iphone-13-pro-max-oem")
    assert "iphone" in title
    toks = pc.normalize_tokens("Battery iPhone 13 Pro Max")
    assert "iphone" in toks
    assert "13" in toks
    assert "battery" in toks


def test_find_matches_from_fixture(tmp_path: Path, monkeypatch):
    index = {
        "source": "https://partob.com",
        "product_count": 2,
        "products": [
            {
                "slug": "battery-for-iphone-13-pro-max-oem",
                "url": "https://partob.com/product/battery-for-iphone-13-pro-max-oem",
                "title": "battery for iphone 13 pro max oem",
                "image_url": "https://partob.com/media/2026/03/AS111_1.jpg",
            },
            {
                "slug": "screen-replacement-for-samsung-a54-oled",
                "url": "https://partob.com/product/screen-replacement-for-samsung-a54-oled",
                "title": "screen replacement for samsung a54 oled",
                "image_url": "https://partob.com/media/2026/03/AS222_1.jpg",
            },
        ],
    }
    path = tmp_path / "partob.json"
    path.write_text(json.dumps(index), encoding="utf-8")
    monkeypatch.setenv("PARTOB_INDEX_PATH", str(path))
    pc._CACHE = None
    pc._CACHE_MTIME = 0.0

    hits = pc.find_matches(title="Battery iPhone 13 Pro Max", limit=3)
    assert hits
    assert hits[0]["slug"].startswith("battery-for-iphone-13")
    assert "AS111" in hits[0]["image_url"]

    screen = pc.find_matches(title="Samsung A54 OLED Screen", limit=3)
    assert screen
    assert "samsung" in screen[0]["slug"]

    sku_hit = pc.find_matches(title="Random title", sku="AS222", limit=3)
    assert sku_hit
    assert sku_hit[0]["score"] >= 0.95

    desc_hit = pc.find_matches(
        title="iPhone 13 Pro Max cell",
        description="OEM battery replacement pack for Apple iPhone 13 Pro Max",
        limit=3,
    )
    assert desc_hit
    assert "battery" in desc_hit[0]["slug"]


def test_download_image_rejects_non_partob():
    try:
        pc.download_image("https://evil.example/x.jpg")
        assert False, "expected ValueError"
    except ValueError:
        pass
