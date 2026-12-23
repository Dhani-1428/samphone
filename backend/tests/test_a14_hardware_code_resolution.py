"""A146B nav labels must resolve to Woo A146 category membership."""
from __future__ import annotations

from model_match import (
    filter_by_model,
    hardware_codes_compatible,
    model_names_equivalent,
    product_matches_model,
)
from services.catalog_service import CatalogService


def _svc_with_models(entries: list[dict]) -> CatalogService:
    svc = CatalogService.__new__(CatalogService)
    by_id = {int(m["wc_id"]): m for m in entries}
    svc._models_cache = (1e18, entries, by_id)
    svc._model_entry_fits_brand = lambda entry, brand: True  # type: ignore
    return svc


A14_MODELS = [
    {
        "wc_id": 352,
        "name": "Samsung Galaxy A14 4G (A145)",
        "slug": "samsung-galaxy-a14-4g-a145",
        "brand": "Samsung",
        "count": 25,
    },
    {
        "wc_id": 353,
        "name": "Samsung Galaxy A14 5G (A146)",
        "slug": "samsung-galaxy-a14-5g-a146",
        "brand": "Samsung",
        "count": 26,
    },
    {
        "wc_id": 1924,
        "name": "Samsung Galaxy A14 5G (A146P)",
        "slug": "samsung-galaxy-a14-5g-a146p",
        "brand": "Samsung",
        "count": 21,
    },
]


def test_a146b_resolves_to_a146_not_a146p():
    svc = _svc_with_models(A14_MODELS)
    hit = svc._find_catalog_model(
        brand="Samsung",
        model="Samsung Galaxy A14 5G (A146B)",
        model_wc_id=None,
    )
    assert hit is not None
    assert hit["wc_id"] == 353


def test_a146p_resolves_to_own_category():
    svc = _svc_with_models(A14_MODELS)
    hit = svc._find_catalog_model(
        brand="Samsung",
        model="Samsung Galaxy A14 5G (A146P)",
        model_wc_id=None,
    )
    assert hit is not None
    assert hit["wc_id"] == 1924


def test_a145f_resolves_to_a145():
    svc = _svc_with_models(A14_MODELS)
    hit = svc._find_catalog_model(
        brand="Samsung",
        model="Samsung Galaxy A14 4G (A145F)",
        model_wc_id=None,
    )
    assert hit is not None
    assert hit["wc_id"] == 352


def test_a146b_equivalent_to_a146_but_not_when_a146p_known():
    assert model_names_equivalent(
        "Samsung Galaxy A14 5G (A146B)",
        "Samsung Galaxy A14 5G (A146)",
        "Samsung",
    )
    assert hardware_codes_compatible("a146b", "a146", known_codes={"a146", "a146p"})
    assert not hardware_codes_compatible("a146p", "a146", known_codes={"a146", "a146p"})


def test_stamped_a146_parts_kept_for_a146b_query():
    product = {
        "wc_id": 39520,
        "title": "SAMSUNG A14 4G/A146B BACK COVER DARK RED",
        "brand": "Samsung",
        "model": "Samsung Galaxy A14 5G (A146)",
        "model_wc_id": 353,
    }
    assert product_matches_model(
        product,
        "Samsung",
        "Samsung Galaxy A14 5G (A146B)",
        None,
    )
    kept = filter_by_model(
        [product],
        "Samsung",
        "Samsung Galaxy A14 5G (A146B)",
        None,
    )
    assert len(kept) == 1
