#!/usr/bin/env python3
"""Ensure models_cache loads/refreshes union-merge scrape orphans (A146P, etc.)."""
from __future__ import annotations

from pathlib import Path

CATALOG = Path("/var/www/samphone-main/backend/services/catalog_service.py")
WOO = Path("/var/www/samphone-main/backend/woocommerce_api.py")

HELPER = '''
def _union_models_with_scrape(models: list[dict]) -> list[dict]:
    """Keep known phone-model categories that a partial Woo refresh may omit."""
    from pathlib import Path
    import json

    by = {int(m["wc_id"]): dict(m) for m in models or []}
    scrape = Path(__file__).resolve().parent.parent / "_scrape" / "models_catalog.json"
    # woocommerce_api.py lives in backend/; catalog_service.py is in services/
    if not scrape.is_file():
        scrape = Path(__file__).resolve().parent / "_scrape" / "models_catalog.json"
    if scrape.is_file():
        try:
            raw = json.loads(scrape.read_text(encoding="utf-8"))
        except Exception:
            raw = []
        if isinstance(raw, list):
            for row in raw:
                try:
                    wid = int(row["wc_id"])
                except Exception:
                    continue
                if wid in by:
                    continue
                by[wid] = {
                    "wc_id": wid,
                    "name": row.get("name") or "",
                    "slug": row.get("slug") or "",
                    "brand": row.get("brand") or "",
                    "count": int(row.get("count") or 0),
                    "parent": int(row.get("parent") or 0),
                }
    out = list(by.values())
    out.sort(key=lambda m: (m.get("brand") or "", m.get("name") or ""))
    return out

'''


def patch_catalog() -> str:
    text = CATALOG.read_text(encoding="utf-8")
    if "_union_models_with_scrape" in text:
        return "catalog_already"
    # Insert helper before _load_models
    anchor = "    def _load_models(self) -> tuple[list[dict], dict[int, dict]]:"
    if anchor not in text:
        return "catalog_anchor_missing"
    # helper as nested module-level function near top of class is awkward;
    # inject as staticmethod-like module function above the class if needed.
    # Put method on the class instead:
    method = '''
    @staticmethod
    def _union_models_with_scrape(models: list[dict]) -> list[dict]:
        """Keep known phone-model categories that a partial Woo refresh may omit."""
        from pathlib import Path
        import json

        by = {int(m["wc_id"]): dict(m) for m in models or []}
        scrape = Path(__file__).resolve().parent.parent / "_scrape" / "models_catalog.json"
        if scrape.is_file():
            try:
                raw = json.loads(scrape.read_text(encoding="utf-8"))
            except Exception:
                raw = []
            if isinstance(raw, list):
                for row in raw:
                    try:
                        wid = int(row["wc_id"])
                    except Exception:
                        continue
                    if wid in by:
                        continue
                    by[wid] = {
                        "wc_id": wid,
                        "name": row.get("name") or "",
                        "slug": row.get("slug") or "",
                        "brand": row.get("brand") or "",
                        "count": int(row.get("count") or 0),
                        "parent": int(row.get("parent") or 0),
                    }
        out = list(by.values())
        out.sort(key=lambda m: (m.get("brand") or "", m.get("name") or ""))
        return out

'''
    text = text.replace(anchor, method + anchor, 1)
    old_return = """                models.sort(key=lambda m: (m.get("brand", ""), m.get("name", "")))
                self._models_cache = (now, models, model_ids)
                return models, model_ids"""
    new_return = """                models = self._union_models_with_scrape(models)
                model_ids = {int(m["wc_id"]): m for m in models}
                models.sort(key=lambda m: (m.get("brand", ""), m.get("name", "")))
                self._models_cache = (now, models, model_ids)
                return models, model_ids"""
    if old_return not in text:
        return "catalog_return_anchor_missing"
    text = text.replace(old_return, new_return, 1)
    CATALOG.write_text(text, encoding="utf-8")
    return "catalog_patched"


def patch_woo() -> str:
    text = WOO.read_text(encoding="utf-8")
    if "models_catalog.json" in text and "_union_models_with_scrape" in text:
        return "woo_already"
    # After building models in _fetch_models_from_api, union scrape before cache write.
    old = """        models.sort(key=lambda m: (m["brand"], m["name"]))
        now = time.time()
        self._models_cache = (now, models, model_ids)
        self._write_models_cache(models)
"""
    new = """        # Preserve scrape-only model categories omitted by the live Woo filter.
        try:
            from pathlib import Path
            scrape = Path(__file__).resolve().parent / "_scrape" / "models_catalog.json"
            if scrape.is_file():
                raw = json.loads(scrape.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    for row in raw:
                        try:
                            wid = int(row["wc_id"])
                        except Exception:
                            continue
                        if wid in model_ids:
                            continue
                        entry = {
                            "wc_id": wid,
                            "brand": row.get("brand") or "",
                            "name": row.get("name") or "",
                            "slug": row.get("slug") or "",
                            "count": int(row.get("count") or 0),
                        }
                        models.append(entry)
                        model_ids[wid] = entry
        except Exception as exc:
            logger.warning("Scrape model union failed: %s", exc)
        models.sort(key=lambda m: (m["brand"], m["name"]))
        now = time.time()
        self._models_cache = (now, models, model_ids)
        self._write_models_cache(models)
"""
    if old not in text:
        return "woo_anchor_missing"
    WOO.write_text(text.replace(old, new, 1), encoding="utf-8")
    return "woo_patched"


def main() -> int:
    print(patch_catalog())
    print(patch_woo())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
