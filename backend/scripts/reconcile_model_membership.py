#!/usr/bin/env python3
"""
Model-level PT Store category membership vs EU public model API.

Source of truth: Samphone.pt WooCommerce Store API products?category=<model_wc_id>
Destination: https://samphone.eu/cloud-api/products?model_wc_id=<id>&limit=200 (+ pages)

Writes CSV rows: brand, model, model_wc_id, pt_count, eu_api_count, missing, extra, status.

Read-only. Never writes databases. Local/staging safe.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EU = "https://samphone.eu/cloud-api"
DEFAULT_PT = "https://www.samphone.pt/wp-json/wc/store/v1"


def _fetch_json(url: str, timeout: int = 60):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "SamphoneModelReconcile/1.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        headers = {k.lower(): v for k, v in resp.headers.items()}
        return headers, json.loads(resp.read().decode("utf-8"))


def collect_eu_models(eu_base: str) -> list[dict]:
    _, brands_payload = _fetch_json(f"{eu_base.rstrip('/')}/brands")
    brands = brands_payload.get("items") if isinstance(brands_payload, dict) else brands_payload
    out: list[dict] = []
    for b in brands or []:
        name = b.get("name") if isinstance(b, dict) else str(b)
        if not name:
            continue
        _, models_payload = _fetch_json(
            f"{eu_base.rstrip('/')}/brands/{urllib.parse.quote(str(name))}/models"
        )
        items = models_payload if isinstance(models_payload, list) else (
            models_payload.get("items") or models_payload.get("models") or []
        )
        for m in items:
            if not isinstance(m, dict):
                continue
            wc_id = m.get("wc_id") or m.get("id")
            if wc_id is None:
                continue
            out.append(
                {
                    "brand": name,
                    "name": m.get("name") or "",
                    "slug": m.get("slug") or "",
                    "wc_id": int(wc_id),
                    "taxonomy_count": int(m.get("count") or 0),
                }
            )
        time.sleep(0.02)
    return out


def collect_pt_category_ids(pt_base: str, category_id: int, per_page: int = 100) -> set[int]:
    ids: set[int] = set()
    page = 1
    total = None
    while True:
        url = (
            f"{pt_base.rstrip('/')}/products"
            f"?category={int(category_id)}&per_page={per_page}&page={page}&orderby=id&order=asc"
        )
        try:
            headers, data = _fetch_json(url)
        except urllib.error.HTTPError as exc:
            if exc.code == 400 and page > 1:
                break
            raise
        if total is None:
            total = int(headers.get("x-wp-total") or 0)
        if not data:
            break
        for p in data:
            try:
                ids.add(int(p["id"]))
            except (KeyError, TypeError, ValueError):
                continue
        if total is not None and len(ids) >= total:
            break
        if len(data) < per_page:
            break
        page += 1
        if page > 200:
            raise RuntimeError(f"PT category {category_id} pagination runaway")
    return ids


def collect_eu_model_ids(eu_base: str, model_wc_id: int, page_size: int = 200) -> set[int]:
    ids: set[int] = set()
    offset = 0
    total = None
    for _ in range(40):
        url = (
            f"{eu_base.rstrip('/')}/products"
            f"?model_wc_id={int(model_wc_id)}&limit={page_size}&offset={offset}"
        )
        _, data = _fetch_json(url)
        items = data.get("items") or []
        if total is None:
            total = int(data.get("total") or 0)
        for p in items:
            try:
                ids.add(int(p.get("wc_id") or p.get("id")))
            except (TypeError, ValueError):
                continue
        if not data.get("has_more"):
            break
        offset += page_size
        if total is not None and offset >= total:
            break
    return ids


def _reconcile_one(m: dict, eu_base: str, pt_base: str) -> dict:
    wc_id = int(m["wc_id"])
    try:
        pt_ids = collect_pt_category_ids(pt_base, wc_id)
        eu_ids = collect_eu_model_ids(eu_base, wc_id)
    except Exception as exc:
        return {
            "brand": m["brand"],
            "model": m["name"],
            "model_wc_id": wc_id,
            "slug": m["slug"],
            "taxonomy_count": m["taxonomy_count"],
            "pt_store_count": "",
            "eu_api_count": "",
            "missing_on_eu": "",
            "extra_on_eu": "",
            "missing_sample": "",
            "extra_sample": "",
            "status": f"ERROR:{exc}",
        }

    missing = sorted(pt_ids - eu_ids)
    extra = sorted(eu_ids - pt_ids)
    # Extra on EU is often title-matched accessories outside the WC category —
    # expected and not a membership defect. Missing PT category IDs are defects.
    status = "MISSING_ON_EU" if missing else "OK"
    return {
        "brand": m["brand"],
        "model": m["name"],
        "model_wc_id": wc_id,
        "slug": m["slug"],
        "taxonomy_count": m["taxonomy_count"],
        "pt_store_count": len(pt_ids),
        "eu_api_count": len(eu_ids),
        "missing_on_eu": len(missing),
        "extra_on_eu": len(extra),
        "missing_sample": ",".join(str(x) for x in missing[:12]),
        "extra_sample": ",".join(str(x) for x in extra[:12]),
        "status": status,
    }


def main() -> int:
    from concurrent.futures import ThreadPoolExecutor, as_completed

    ap = argparse.ArgumentParser()
    ap.add_argument("--eu-api", default=DEFAULT_EU)
    ap.add_argument("--pt-api", default=DEFAULT_PT)
    ap.add_argument(
        "--csv",
        default=str(ROOT.parent / "SAMPHONE_MODEL_PRODUCT_RECONCILIATION.csv"),
    )
    ap.add_argument("--json-summary", default="")
    ap.add_argument("--limit-models", type=int, default=0, help="0 = all models")
    ap.add_argument("--sleep", type=float, default=0.0)
    ap.add_argument("--workers", type=int, default=12)
    args = ap.parse_args()

    models = collect_eu_models(args.eu_api)
    if args.limit_models > 0:
        models = models[: args.limit_models]

    rows: list[dict] = []
    unexplained = 0
    missing_total = 0
    extra_total = 0
    matched_models = 0
    done = 0

    with ThreadPoolExecutor(max_workers=max(1, int(args.workers))) as pool:
        futs = [
            pool.submit(_reconcile_one, m, args.eu_api, args.pt_api) for m in models
        ]
        for fut in as_completed(futs):
            row = fut.result()
            rows.append(row)
            done += 1
            if str(row.get("status") or "").startswith("ERROR") or row.get("status") == "MISSING_ON_EU":
                unexplained += 1
                try:
                    missing_total += int(row.get("missing_on_eu") or 0)
                except (TypeError, ValueError):
                    pass
            else:
                matched_models += 1
            try:
                extra_total += int(row.get("extra_on_eu") or 0)
            except (TypeError, ValueError):
                pass
            if done % 50 == 0 or done == len(models):
                print(
                    f"progress {done}/{len(models)} unmatched_so_far={unexplained}",
                    flush=True,
                )
            if args.sleep:
                time.sleep(args.sleep)

    # Stable CSV order: brand then model name.
    rows.sort(key=lambda r: (str(r.get("brand") or ""), str(r.get("model") or ""), int(r.get("model_wc_id") or 0)))

    out = Path(args.csv)
    out.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "brand",
        "model",
        "model_wc_id",
        "slug",
        "taxonomy_count",
        "pt_store_count",
        "eu_api_count",
        "missing_on_eu",
        "extra_on_eu",
        "missing_sample",
        "extra_sample",
        "status",
    ]
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    summary = {
        "brands": len({r["brand"] for r in rows}),
        "models_checked": len(rows),
        "models_ok": matched_models,
        "models_with_missing": unexplained,
        "missing_product_ids_total": missing_total,
        "extra_on_eu_total": extra_total,
        "csv": str(out),
    }
    print(json.dumps(summary, indent=2))
    if args.json_summary:
        Path(args.json_summary).write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0 if unexplained == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
