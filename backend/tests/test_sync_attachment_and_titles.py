"""Regression: title/term/attachment sync entrypoints exist and are safe without LIVE_MYSQL."""
from __future__ import annotations

import re

from jobs.sync_catalog import (
    _collect_attachment_ids_from_meta,
    repair_missing_attachment_posts,
    sync_attachment_posts,
    sync_names_and_titles,
    sync_term_names,
)

# Python equivalents of MySQL REGEXP in product_repository (dash required).
_SOFT_JELLY_DASH = r"SOFT\s+JELLY\s*[\-\u2013\u2014]\s+"
_MAGSAFE_DASH = r"MAGSAFE\s+COVER\s*[\-\u2013\u2014]\s+"


def test_collect_attachment_ids_from_meta():
    ids = _collect_attachment_ids_from_meta(
        [
            {"meta_key": "_thumbnail_id", "meta_value": "101"},
            {"meta_key": "_product_image_gallery", "meta_value": "102, 103,101"},
            {"meta_key": "_sku", "meta_value": "X"},
        ]
    )
    assert ids == [101, 102, 103]


def test_sync_helpers_skip_without_live_mysql(monkeypatch):
    monkeypatch.setattr("jobs.sync_catalog.live_configured", lambda: False)
    for fn in (sync_names_and_titles, sync_term_names, sync_attachment_posts, repair_missing_attachment_posts):
        result = fn()
        assert result.get("skipped") is True
        assert result.get("ok") is False


def test_soft_jelly_nodash_titles_not_matched_by_orphan_regex():
    """Current Soft Jelly commerce titles omit the dash — must stay visible."""
    titles = [
        "SAMSUNG A27 5G SILICON SOFT JELLY PINK",
        "15 Pro Max Silicon Soft Jelly",
        "REDMI NOTE 17 4G/5G SILICONE SOFT JELLY BLACK",
    ]
    for title in titles:
        assert re.search(_SOFT_JELLY_DASH, title.upper()) is None, title
        assert re.search(_MAGSAFE_DASH, title.upper()) is None, title


def test_soft_jelly_dash_orphan_still_excluded_by_regex():
    orphan = "IPHONE 15 SOFT JELLY - PINK"
    assert re.search(_SOFT_JELLY_DASH, orphan.upper())
