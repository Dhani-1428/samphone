"""Missing-module regression: platform_sync + fast_product_search import contracts."""
from __future__ import annotations

import platform_sync
from fast_product_search import exact_sku_code, run_title_sku_search


def test_platform_sync_defaults_off(monkeypatch):
    monkeypatch.delenv("SYNC_TITLES", raising=False)
    monkeypatch.delenv("SAMPHONE_PUSH_TO_PT", raising=False)
    assert platform_sync.sync_titles_loop_enabled() is False
    assert platform_sync.push_to_pt_enabled() is False


def test_platform_sync_env_on(monkeypatch):
    monkeypatch.setenv("SYNC_TITLES", "1")
    monkeypatch.setenv("SAMPHONE_PUSH_TO_PT", "true")
    assert platform_sync.sync_titles_loop_enabled() is True
    assert platform_sync.push_to_pt_enabled() is True


def test_exact_sku_code_requires_digit():
    assert exact_sku_code("ABC123") == "ABC123"
    assert exact_sku_code("cover") is None


def test_run_title_sku_search_falls_back_without_db():
    class _Repo:
        def search_page(self, **kwargs):
            return 0, []

        def _t(self, name):
            return f"wp_{name}"

        def _sql_exclude_orphan_variations(self, alias="p"):
            return ""

        @property
        def db(self):
            raise RuntimeError("no db")

    total, rows = run_title_sku_search(_Repo(), q="iphone 17")
    assert total == 0
    assert rows == []
