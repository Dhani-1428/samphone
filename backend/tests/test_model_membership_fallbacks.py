"""WooCommerce / memory fallbacks must not strip model membership for placeholders."""
from __future__ import annotations

from catalog_images import product_has_real_image
from woocommerce_api import WooCommerceAPI


def test_apply_post_filters_keeps_placeholder_on_model_query():
    api = WooCommerceAPI.__new__(WooCommerceAPI)
    placeholder = {
        "wc_id": 50653,
        "title": "IPHONE 17E BACK COVER+FRAME BLACK",
        "brand": "Apple",
        "model": "iPhone 17E",
        "model_wc_id": 1959,
        "image": "https://samphone.pt/wp-content/uploads/woocommerce-placeholder.png",
        "images": ["https://samphone.pt/wp-content/uploads/woocommerce-placeholder.png"],
    }
    real = {
        "wc_id": 1,
        "title": "IPHONE 17E LCD",
        "brand": "Apple",
        "model": "iPhone 17E",
        "model_wc_id": 1959,
        "image": "https://cdn.example.com/a.jpg",
        "images": ["https://cdn.example.com/a.jpg"],
    }
    assert not product_has_real_image(placeholder)
    assert product_has_real_image(real)

    kept = WooCommerceAPI._apply_post_filters(
        api,
        [placeholder, real],
        brand="Apple",
        model="iPhone 17E",
        model_wc_id=1959,
        require_image=False,
    )
    assert {int(p["wc_id"]) for p in kept} == {50653, 1}

    browse = WooCommerceAPI._apply_post_filters(
        api,
        [placeholder, real],
        brand="Apple",
        require_image=True,
    )
    assert {int(p["wc_id"]) for p in browse} == {1}

    # Default (require_image=False) keeps PT membership for incomplete photos.
    default = WooCommerceAPI._apply_post_filters(
        api,
        [placeholder, real],
        brand="Apple",
    )
    assert {int(p["wc_id"]) for p in default} == {50653, 1}


def test_memory_store_model_keeps_placeholder(monkeypatch):
    import memory_store

    placeholder = {
        "id": "p1",
        "wc_id": 50653,
        "title": "IPHONE 17E BACK COVER+FRAME BLACK",
        "brand": "Apple",
        "model": "iPhone 17E",
        "model_wc_id": 1959,
        "image": "https://samphone.pt/wp-content/uploads/woocommerce-placeholder.png",
        "images": ["https://samphone.pt/wp-content/uploads/woocommerce-placeholder.png"],
        "in_stock": True,
        "price": 1.0,
    }
    monkeypatch.setattr(memory_store, "_products", [placeholder])
    rows = memory_store.filter_products(model="iPhone 17E", brand="Apple", model_wc_id=1959)
    assert len(rows) == 1
    assert int(rows[0]["wc_id"]) == 50653

    browse = memory_store.filter_products(brand="Apple")
    assert len(browse) == 1
    assert int(browse[0]["wc_id"]) == 50653


def test_ipad_line_brand_keeps_wc_category_membership():
    from model_match import product_matches_model
    from woocommerce_classify import classify

    title = "IPAD AIR/5TH GEN TOUCH BLACK"
    model = "iPad Air 2022/Air 5(A2588,A2589,A2591)"
    cls = classify(title, [model])
    assert cls["brand"] == "Apple"
    product = {
        "wc_id": 44143,
        "title": title,
        "brand": "Ipad",  # legacy mis-tag still present on some rows
        "model": model,
        "model_wc_id": 548,
        "image": "https://www.samphone.pt/wp-content/uploads/2026/04/TAB18.png",
    }
    assert product_matches_model(product, "Apple", model, 548) is True
