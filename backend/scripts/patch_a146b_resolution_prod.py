#!/usr/bin/env python3
"""Surgical patch: resolve A146B-style nav codes to Woo base model categories."""
from __future__ import annotations

from pathlib import Path

TARGET = Path("/var/www/samphone-main/backend/services/catalog_service.py")

OLD = """        if name_c.startswith(want_c):
            rest = name_c[len(want_c) :]
            if cls._rest_is_sibling_extender(rest):
                return None
            if cls._rest_is_hardware_code(rest):
                return 1
            return 4
        # Short nav label ("Reno 10") vs brand-prefixed catalog name.
        idx = name_c.find(want_c)
"""

NEW = """        if name_c.startswith(want_c):
            rest = name_c[len(want_c) :]
            if cls._rest_is_sibling_extender(rest):
                return None
            if cls._rest_is_hardware_code(rest):
                return 1
            return 4
        # Nav/title codes are often longer than the WC category code:
        # query A146B must resolve to category A146 (not fail open to soft-jelly "A14").
        if want_c.startswith(name_c):
            rest = want_c[len(name_c) :]
            if not rest:
                return 0
            if any(rest == ext or rest.startswith(ext) for ext in cls._MODEL_SIBLING_EXT):
                return None
            if rest.isalpha() and 1 <= len(rest) <= 3:
                return 2
            if cls._rest_is_hardware_code(rest):
                return 2
            return None
        # Short nav label ("Reno 10") vs brand-prefixed catalog name.
        idx = name_c.find(want_c)
"""


def main() -> int:
    text = TARGET.read_text(encoding="utf-8")
    if "query A146B must resolve" in text:
        print("already_patched")
        return 0
    if OLD not in text:
        print("anchor_missing")
        return 2
    TARGET.write_text(text.replace(OLD, NEW, 1), encoding="utf-8")
    print("patched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
