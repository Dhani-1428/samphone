#!/usr/bin/env python3
from pathlib import Path
p = Path("/var/www/samphone-main/backend/woocommerce_api.py")
text = p.read_text(encoding="utf-8")
needle = "def _write_models_cache(self, models: list[dict]) -> None:\n        try:\n            MODELS_CACHE_FILE.write_text(json.dumps(models, ensure_ascii=False), encoding=\"utf-8\")"
if "union-merge with on-disk" in text:
    print("already")
    raise SystemExit(0)
old = """    def _write_models_cache(self, models: list[dict]) -> None:
        try:
            MODELS_CACHE_FILE.write_text(json.dumps(models, ensure_ascii=False), encoding=\"utf-8\")
        except Exception as exc:
            logger.warning(\"Failed to write models cache: %s\", exc)
"""
new = """    def _write_models_cache(self, models: list[dict]) -> None:
        try:
            # Union-merge with on-disk cache so a partial Woo refresh cannot drop
            # known model categories (e.g. Samsung A14 5G A146P / wc_id 1924).
            by = {}
            if MODELS_CACHE_FILE.is_file():
                try:
                    prev = json.loads(MODELS_CACHE_FILE.read_text(encoding=\"utf-8\"))
                    if isinstance(prev, list):
                        for row in prev:
                            by[int(row[\"wc_id\"])] = dict(row)
                except Exception:
                    by = {}
            for row in models or []:
                by[int(row[\"wc_id\"])] = dict(row)
            merged = list(by.values())
            merged.sort(key=lambda m: (m.get(\"brand\") or \"\", m.get(\"name\") or \"\"))
            MODELS_CACHE_FILE.write_text(json.dumps(merged, ensure_ascii=False), encoding=\"utf-8\")
        except Exception as exc:
            logger.warning(\"Failed to write models cache: %s\", exc)
"""
if old not in text:
    print("anchor_missing")
    raise SystemExit(2)
p.write_text(text.replace(old, new, 1), encoding="utf-8")
print("patched_write")
