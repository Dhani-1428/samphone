"""Model pages must keep category products even when images are Woo placeholders."""
from __future__ import annotations

from unittest.mock import MagicMock

from catalog_images import product_has_real_image
from services.catalog_service import CatalogService


def test_placeholder_cover_excluded_from_has_real_image():
    assert not product_has_real_image(
        {
            "image": "https://samphone.pt/wp-content/uploads/woocommerce-placeholder.png",
            "images": ["https://samphone.pt/wp-content/uploads/woocommerce-placeholder.png"],
        }
    )


def test_model_filter_keeps_placeholder_products():
    svc = CatalogService.__new__(CatalogService)
    svc._prepare = lambda products, user: products  # type: ignore[method-assign]

    placeholder = {
        "wc_id": 50653,
        "title": "IPHONE 17E BACK COVER+FRAME BLACK",
        "image": "https://samphone.pt/wp-content/uploads/woocommerce-placeholder.png",
        "images": ["https://samphone.pt/wp-content/uploads/woocommerce-placeholder.png"],
        "best_seller": False,
    }
    with_photo = {
        "wc_id": 50656,
        "title": "IPHONE 17E BACK COVER WITH FLEX SOFT PINK",
        "image": "https://cdn.example.com/cover.jpg",
        "images": ["https://cdn.example.com/cover.jpg"],
        "best_seller": False,
    }
    assert not product_has_real_image(placeholder)
    assert product_has_real_image(with_photo)

    svc._cached_model_products = MagicMock(return_value=[placeholder, with_photo])  # type: ignore[method-assign]

    page = CatalogService.filter_products(
        svc,
        model="iPhone 17E",
        brand="Apple",
        limit=50,
        offset=0,
        require_image=True,  # browse default — must not strip model membership
    )
    ids = {int(p["wc_id"]) for p in page["items"]}
    assert ids == {50653, 50656}
    assert page["total"] == 2
