#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

TARGET = Path("/var/www/samphone-main/backend/services/catalog_service.py")

OLD = '''def _model_identity_key(name: str) -> str:
    """Collapse spelling / SKU variants so API model lists stay unique."""
    raw = str(name or "").lower()
    raw = re.sub(r"\\((?:sm-)?[a-z]*\\d[a-z0-9-]*\\)", " ", raw)
    raw = re.sub(r"\\(\\d{4}\\)", " ", raw)
    spaced = re.sub(r"[^a-z0-9]+", " ", raw)
    for token in _BRAND_TOKENS:
        spaced = re.sub(rf"\\b{re.escape(token)}\\b", " ", spaced)
    return re.sub(r"[^a-z0-9]+", "", spaced)
'''

NEW = '''def _model_identity_key(name: str) -> str:
    """Collapse spelling / SKU variants so API model lists stay unique.

    Keep parenthetical hardware codes — A146 vs A146P are distinct Woo categories.
    Only strip year footnotes like (2015).
    """
    raw = str(name or "").lower()
    raw = re.sub(r"\\(\\d{4}\\)", " ", raw)
    spaced = re.sub(r"[^a-z0-9]+", " ", raw)
    for token in _BRAND_TOKENS:
        spaced = re.sub(rf"\\b{re.escape(token)}\\b", " ", spaced)
    return re.sub(r"[^a-z0-9]+", "", spaced)
'''


def main() -> int:
    text = TARGET.read_text(encoding="utf-8")
    if "Keep parenthetical hardware codes" in text:
        print("already")
        return 0
    if OLD not in text:
        print("anchor_missing")
        return 2
    TARGET.write_text(text.replace(OLD, NEW, 1), encoding="utf-8")
    print("patched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
