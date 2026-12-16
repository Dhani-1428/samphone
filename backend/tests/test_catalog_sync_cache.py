"""Regression: catalog edits invalidate shared caches; Note ≠ iPhone matching."""
from __future__ import annotations

from model_match import filter_by_model, product_matches_model, title_matches_model
from search_cache import invalidate_public_search, remember_public, reset_for_tests, stats


class _FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def get(self, key: str):
        return self.store.get(key)

    def set(self, key: str, value: str, ex=None, nx=False):
        if nx and key in self.store:
            return False
        self.store[key] = value
        return True

    def delete(self, *keys: str) -> int:
        n = 0
        for k in keys:
            if k in self.store:
                del self.store[k]
                n += 1
        return n

    def scan(self, cursor=0, match=None, count=200):
        import fnmatch

        keys = [k for k in self.store if match is None or fnmatch.fnmatch(k, match)]
        return 0, keys

    def ping(self):
        return True


def test_note_cover_filtered_from_iphone_model_list():
    products = [
        {"id": "1", "title": "NOTE 17 PRO MAX Soft Cover Black", "brand": ""},
        {"id": "2", "title": "iPhone 17 Pro Max Soft Cover Black", "brand": "Apple"},
        {"id": "3", "title": "iPhone 17 Pro Soft Cover", "brand": "Apple"},
        {"id": "4", "title": "Samsung Galaxy S24 Ultra Cover", "brand": "Samsung"},
    ]
    matched = filter_by_model(products, "Apple", "iPhone 17 Pro Max", None)
    titles = [p["title"] for p in matched]
    assert titles == ["iPhone 17 Pro Max Soft Cover Black"]
    assert not title_matches_model(products[0]["title"], "iPhone 17 Pro Max", "Apple")
    assert product_matches_model(products[1], "Apple", "iPhone 17 Pro Max", None)


def test_search_cache_invalidate_drops_anon_pages():
    fake = _FakeRedis()
    reset_for_tests(client=fake, ttl=60)
    key = "samphone:website:search:v1:anon:abc123"
    assert remember_public(key, {"items": [{"id": "1", "title": "x"}], "total": 1})
    assert key in fake.store
    deleted = invalidate_public_search()
    assert deleted >= 1
    assert key not in fake.store
    assert stats()["stores"] >= 1


def test_clear_list_cache_exists_on_catalog_service():
    from services.catalog_service import CatalogService

    assert hasattr(CatalogService, "clear_list_cache")
    svc = CatalogService.__new__(CatalogService)
    svc._model_list_cache = {("x",): (0.0, [])}
    svc._models_cache = (0.0, [], {})
    svc._markup_cache = (0.0, 1.0)
    svc.clear_list_cache()
    assert svc._model_list_cache == {}
    assert svc._models_cache is None
    assert svc._markup_cache is None
