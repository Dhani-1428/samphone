"""Model resolution must not hijack short names into longer siblings."""
from __future__ import annotations

from services.catalog_service import CatalogService


def _svc_with_models(entries: list[dict]) -> CatalogService:
    svc = CatalogService.__new__(CatalogService)
    by_id = {int(m["wc_id"]): m for m in entries}
    svc._models_cache = (1e18, entries, by_id)  # never expires in tests
    svc._model_entry_fits_brand = lambda entry, brand: True  # type: ignore
    return svc


def test_reno_10_does_not_resolve_to_10x_zoom():
    svc = _svc_with_models(
        [
            {"wc_id": 1142, "name": "Oppo Reno 10x zoom", "slug": "oppo-reno-10x-zoom", "brand": "Oppo", "count": 2},
            {"wc_id": 1105, "name": "Oppo Reno10 Pro(CPH2525)", "slug": "oppo-reno10-procph2525", "brand": "Oppo", "count": 7},
            {"wc_id": 1102, "name": "Oppo Reno10(CPH2531)", "slug": "oppo-reno10cph2531", "brand": "Oppo", "count": 7},
        ]
    )
    hit = svc._find_catalog_model(brand="Oppo", model="Oppo Reno 10", model_wc_id=None)
    assert hit is not None
    assert hit["wc_id"] == 1102
    assert "10x" not in hit["name"].lower()
    assert "pro" not in hit["name"].lower()


def test_reno_10_short_label_resolves_to_parts_category():
    svc = _svc_with_models(
        [
            {"wc_id": 1142, "name": "Oppo Reno 10x zoom", "slug": "oppo-reno-10x-zoom", "brand": "Oppo", "count": 2},
            {"wc_id": 1102, "name": "Oppo Reno10(CPH2531)", "slug": "oppo-reno10cph2531", "brand": "Oppo", "count": 7},
        ]
    )
    hit = svc._find_catalog_model(brand="Oppo", model="Reno 10", model_wc_id=None)
    assert hit is not None
    assert hit["wc_id"] == 1102


def test_iphone_15_does_not_resolve_to_15_pro_max():
    svc = _svc_with_models(
        [
            {"wc_id": 1, "name": "iPhone 15 Pro Max", "slug": "iphone-15-pro-max", "brand": "Apple", "count": 20},
            {"wc_id": 2, "name": "iPhone 15 Pro", "slug": "iphone-15-pro", "brand": "Apple", "count": 18},
            {"wc_id": 3, "name": "iPhone 15", "slug": "iphone-15", "brand": "Apple", "count": 12},
        ]
    )
    hit = svc._find_catalog_model(brand="Apple", model="iPhone 15", model_wc_id=None)
    assert hit is not None
    assert hit["wc_id"] == 3
