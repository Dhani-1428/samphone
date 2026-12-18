"""Product detail data recovery: descriptions, attributes → specs, no invented copy."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from product_variants import parse_product_attributes_meta
from services.catalog_service import CatalogService
from woocommerce_classify import is_title_only_description


def _svc() -> CatalogService:
    svc = CatalogService.__new__(CatalogService)
    repo = MagicMock()
    repo.site_url.return_value = "https://example.test"
    svc.repo = repo
    return svc


def _base_row(**overrides):
    row = {
        "wc_id": 55699,
        "title": "Blue Light No Damage Film For Camera Lens Sticker",
        "slug": "blue-light-film",
        "sku": "SKU-55699",
        "price": "4.50",
        "regular_price": "4.50",
        "sale_price": "",
        "stock_status": "instock",
        "manage_stock": "no",
        "stock": "0",
        "image_urls": ["https://cdn.example/a.jpg"],
        "categories": [{"wc_id": 1, "name": "Screen Protectors", "slug": "screen"}],
        "attributes": [],
        "variations": [],
        "description": "",
        "short_description": "",
        "total_sales": "0",
        "wc_average_rating": "0",
        "wc_review_count": "0",
        "created_at": "2024-01-01",
        "updated_at": "2024-01-01",
        "product_type": "simple",
    }
    row.update(overrides)
    return row


def test_title_only_description_flag():
    assert is_title_only_description(
        "Blue Light No Damage Film For Camera Lens Sticker",
        "Blue Light No Damage Film For Camera Lens Sticker",
    )
    assert is_title_only_description("", "Anything")
    assert not is_title_only_description(
        "Professional replacement LCD assembly with digitizer for Samsung Galaxy models.",
        "LCD Samsung Galaxy",
    )


def test_parse_product_attributes_includes_visibility_and_options():
    raw = (
        'a:2:{s:5:"color";a:6:{s:4:"name";s:5:"Color";s:5:"value";s:14:"Black|White|Red";'
        's:8:"position";i:0;s:10:"is_visible";i:1;s:12:"is_variation";i:1;s:11:"is_taxonomy";i:0;}'
        's:7:"storage";a:6:{s:4:"name";s:7:"Storage";s:5:"value";s:11:"128GB|256GB";'
        's:8:"position";i:1;s:10:"is_visible";i:1;s:12:"is_variation";i:0;s:11:"is_taxonomy";i:0;}}'
    )
    attrs = parse_product_attributes_meta(raw)
    assert len(attrs) == 2
    by_name = {a["name"]: a for a in attrs}
    assert by_name["Color"]["options"] == ["Black", "White", "Red"]
    assert by_name["Color"]["variation"] is True
    assert by_name["Storage"]["options"] == ["128GB", "256GB"]
    assert by_name["Storage"]["visible"] is True


def test_empty_title_only_product_does_not_invent_description():
    svc = _svc()
    title = "Blue Light No Damage Film For Camera Lens Sticker"
    doc = svc._row_to_product(
        _base_row(title=title, description=title, short_description=title),
        {},
        include_description=True,
    )
    assert doc is not None
    assert doc["description"] == ""
    assert doc["has_catalog_description"] is False
    assert "Lisboa" not in (doc["description"] or "")
    assert doc["attributes"] == []
    # Identity specs only — no invented manufacturer fields.
    assert set(doc["specs"].keys()) <= {"Condition", "Brand", "SKU", "Type", "Model"}


def test_rich_description_preserved():
    svc = _svc()
    body = (
        "<p>Professional tempered glass with oleophobic coating. "
        "Compatible with Galaxy A54. Includes installation kit.</p>"
    )
    doc = svc._row_to_product(
        _base_row(
            wc_id=35518,
            title="Tempered Glass Galaxy A54",
            description=body,
            short_description="",
        ),
        {},
        include_description=True,
    )
    assert doc is not None
    assert doc["has_catalog_description"] is True
    assert "oleophobic" in doc["description"].lower()
    assert "Galaxy A54" in doc["description"] or "tempered" in doc["description"].lower()


def test_attributes_folded_into_specs():
    svc = _svc()
    attrs = [
        {
            "id": 0,
            "name": "Color",
            "slug": "color",
            "options": ["Black", "White"],
            "visible": True,
            "variation": True,
        },
        {
            "id": 0,
            "name": "Storage",
            "slug": "storage",
            "options": ["128GB", "256GB"],
            "visible": True,
            "variation": False,
        },
        {
            "id": 0,
            "name": "RAM",
            "slug": "ram",
            "options": ["8GB"],
            "visible": False,  # still include when options present
            "variation": False,
        },
    ]
    doc = svc._row_to_product(
        _base_row(
            wc_id=25044,
            title="Phone Case MagSafe",
            description="<p>Genuine MagSafe case with precise cut-outs for cameras and ports.</p>",
            attributes=attrs,
        ),
        {},
        include_description=True,
    )
    assert doc is not None
    assert doc["attributes"] == attrs
    assert doc["specs"]["Color"] == "Black, White"
    assert doc["specs"]["Storage"] == "128GB, 256GB"
    assert doc["specs"]["RAM"] == "8GB"
    assert doc["has_catalog_description"] is True


def test_changed_meta_keys_includes_product_attributes():
    from jobs.sync_catalog import CHANGED_META_KEYS

    assert "_product_attributes" in CHANGED_META_KEYS
