"""EU catalogue regression scenarios (compatibility + admin content kwargs).

These exercise the real matching / service signatures used by the website API.
Full A–N E2E against production MySQL is gated to deploy approval.
"""
from __future__ import annotations

import inspect

from model_match import filter_by_model, title_matches_model
from services.catalog_service import CatalogService


def test_m_note_never_in_iphone_17_pro_max():
    items = filter_by_model(
        [
            {"title": "NOTE 17 PRO MAX Soft Cover Black"},
            {"title": "Note 17 Pro Max Jelly Case"},
            {"title": "Redmi Note 17 Pro Max Cover"},
        ],
        "Apple",
        "iPhone 17 Pro Max",
        None,
    )
    assert items == []


def test_n_iphone_17_pro_max_cover_matches():
    assert title_matches_model(
        "iPhone 17 Pro Max Soft Cover Black",
        "iPhone 17 Pro Max",
        "Apple",
    )
    items = filter_by_model(
        [
            {"title": "iPhone 17 Pro Max Soft Cover Black", "brand": "Apple"},
            {"title": "iPhone 17 Pro Soft Cover", "brand": "Apple"},
            {"title": "Samsung Galaxy S24 Cover", "brand": "Samsung"},
        ],
        "Apple",
        "iPhone 17 Pro Max",
        None,
    )
    assert [p["title"] for p in items] == ["iPhone 17 Pro Max Soft Cover Black"]


def test_admin_update_accepts_description_and_name_kwargs():
    sig = inspect.signature(CatalogService.update_product_admin)
    for name in ("name", "description", "short_description", "new_arrival"):
        assert name in sig.parameters, f"missing admin kwarg: {name}"


def test_h_explicit_wc_model_id_still_authoritative():
    """Exact model_wc_id match remains allowed even when titles are sparse."""
    from model_match import product_matches_model

    assert product_matches_model(
        {"title": "Soft Cover Black", "model_wc_id": 9917, "brand": "Apple"},
        "Apple",
        "iPhone 17 Pro Max",
        9917,
    )
    assert not product_matches_model(
        {"title": "Soft Cover Black", "model_wc_id": 8801, "brand": "Apple"},
        "Apple",
        "iPhone 17 Pro Max",
        9917,
    )
