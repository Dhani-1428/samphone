"""
Feature flags for optional PT ↔ EU platform sync behaviour.

Default posture: shared catalogue sync covers image/price/stock/banners.
Title overwrite and write-back to samphone.pt stay OFF unless explicitly enabled.
"""
from __future__ import annotations

import os


def _truthy(name: str) -> bool:
    return (os.environ.get(name) or "").strip().lower() in {"1", "true", "yes", "on"}


def sync_titles_loop_enabled() -> bool:
    """When True, server.py runs the optional title/term sync background loop."""
    return _truthy("SYNC_TITLES")


def push_to_pt_enabled() -> bool:
    """When True, curated banners (and similar) may be pushed to samphone.pt."""
    return _truthy("SAMPHONE_PUSH_TO_PT")
