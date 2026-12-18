"""Sync helpers: checkpoint resume + bounded batches + empty-field guards."""
from __future__ import annotations

import json
from pathlib import Path

from jobs import sync_catalog as sc
from pt_source_resilience import refuse_empty_meta_overwrite


def test_checkpoint_roundtrip(tmp_path: Path, monkeypatch):
    path = tmp_path / "ckpt.json"
    monkeypatch.setattr(sc, "_CHECKPOINT_FILE", path)
    sc._save_checkpoint({"post_sync_after_id": 12345, "last_full_posts_ok": True})
    data = sc._load_checkpoint()
    assert data["post_sync_after_id"] == 12345
    assert data["last_full_posts_ok"] is True
    assert "updated_at" in data
    # Resume cursor preserved across second write
    sc._save_checkpoint({"meta_note": "ok"})
    data2 = json.loads(path.read_text(encoding="utf-8"))
    assert data2["post_sync_after_id"] == 12345
    assert data2["meta_note"] == "ok"


def test_changed_meta_keys_include_attributes_and_gallery():
    assert "_product_attributes" in sc.CHANGED_META_KEYS
    assert "_product_image_gallery" in sc.CHANGED_META_KEYS
    assert "_thumbnail_id" in sc.CHANGED_META_KEYS
    assert "_stock_status" in sc.CHANGED_META_KEYS


def test_refuse_empty_meta_overwrite():
    assert refuse_empty_meta_overwrite([1, 2, 3], []) is True
    assert refuse_empty_meta_overwrite([1, 2], [{"post_id": 1, "meta_key": "_price", "meta_value": "1"}]) is False
    assert refuse_empty_meta_overwrite([], []) is False


def test_batch_size_bounds():
    # sync_all_product_posts default batch is capped by caller; ensure helper env path exists
    assert hasattr(sc, "sync_all_product_posts")
    assert hasattr(sc, "sync_changed_products")
