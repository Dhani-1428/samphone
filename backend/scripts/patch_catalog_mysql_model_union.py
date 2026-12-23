#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

TARGET = Path("/var/www/samphone-main/backend/services/catalog_service.py")

OLD = """            if models:
                models = _dedupe_models(models)
                model_ids = {int(m["wc_id"]): m for m in models}
                models.sort(key=lambda m: ((m.get("brand") or "").lower(), _natural_model_key(m.get("name") or "")))
                self._models_cache = (now, models, model_ids)
                try:
                    from pathlib import Path
                    import json

                    cache_path = Path(__file__).resolve().parent.parent / "models_cache.json"
                    cache_path.write_text(json.dumps(models, ensure_ascii=False), encoding="utf-8")
                except Exception:
                    pass
                return models, model_ids
"""

NEW = """            if models:
                # Union scrape orphans omitted by is_model_category / incomplete clone cats
                # (e.g. Samsung Galaxy A14 5G A146P wc_id 1924).
                try:
                    from pathlib import Path
                    import json

                    scrape = Path(__file__).resolve().parent.parent / "_scrape" / "models_catalog.json"
                    if scrape.is_file():
                        raw = json.loads(scrape.read_text(encoding="utf-8"))
                        have = {int(m["wc_id"]) for m in models}
                        if isinstance(raw, list):
                            for row in raw:
                                try:
                                    wid = int(row["wc_id"])
                                except Exception:
                                    continue
                                if wid in have:
                                    continue
                                models.append(
                                    {
                                        "wc_id": wid,
                                        "name": row.get("name") or "",
                                        "slug": row.get("slug") or "",
                                        "brand": row.get("brand") or "",
                                        "count": int(row.get("count") or 0),
                                        "parent": int(row.get("parent") or 0),
                                    }
                                )
                                have.add(wid)
                except Exception:
                    pass
                models = _dedupe_models(models)
                model_ids = {int(m["wc_id"]): m for m in models}
                models.sort(key=lambda m: ((m.get("brand") or "").lower(), _natural_model_key(m.get("name") or "")))
                self._models_cache = (now, models, model_ids)
                try:
                    from pathlib import Path
                    import json

                    cache_path = Path(__file__).resolve().parent.parent / "models_cache.json"
                    # Union-merge on write so concurrent refresh cannot drop scrape orphans.
                    by = {}
                    if cache_path.is_file():
                        try:
                            prev = json.loads(cache_path.read_text(encoding="utf-8"))
                            if isinstance(prev, list):
                                for row in prev:
                                    by[int(row["wc_id"])] = dict(row)
                        except Exception:
                            by = {}
                    for row in models:
                        by[int(row["wc_id"])] = dict(row)
                    merged = list(by.values())
                    merged.sort(key=lambda m: ((m.get("brand") or "").lower(), m.get("name") or ""))
                    cache_path.write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
                except Exception:
                    pass
                return models, model_ids
"""


def main() -> int:
    text = TARGET.read_text(encoding="utf-8")
    if "Samsung Galaxy A14 5G A146P wc_id 1924" in text:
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
