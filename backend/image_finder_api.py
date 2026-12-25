"""Admin API: find & attach product images from authorized Partob catalogue."""
from __future__ import annotations

import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from catalog_images import product_has_real_image
from partob_catalog import (
    PARTOB_ORIGIN,
    build_index,
    download_image,
    find_matches,
    index_status,
)

logger = logging.getLogger(__name__)

# In-memory job/item store (staging-friendly; no DB migration required).
_JOBS: dict[int, dict[str, Any]] = {}
_ITEMS: dict[int, dict[str, Any]] = {}
_CANDIDATES: dict[int, dict[str, Any]] = {}
_LOGS: list[dict[str, Any]] = []
_NEXT_JOB = 1
_NEXT_ITEM = 1
_NEXT_CAND = 1
# Short TTL cache so pagination does not re-scan the whole catalogue each page.
_MISSING_CACHE: dict[str, tuple[float, list[dict]]] = {}
_MISSING_CACHE_TTL_SEC = 45.0


class AutoFindBody(BaseModel):
    mode: str = Field(default="scan_only")  # scan_only | validate | auto_apply
    batch_size: int = Field(default=25, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    max_products: int = Field(default=50, ge=1, le=500)
    download_validate: bool = False
    include_web: bool = True
    confirm_auto_apply: bool = False
    admin_confirmed_permission: bool = False
    q: Optional[str] = None
    refresh_index: bool = False
    # Only auto-apply Partob hits at/above this confidence (title/description match).
    min_auto_score: float = Field(default=0.50, ge=0.3, le=0.99)


class BatchBody(BaseModel):
    dry_run: bool = True
    batch_size: int = Field(default=5, ge=1, le=50)
    auto_apply: bool = False
    product_ids: Optional[list[str]] = None
    download_images: bool = True
    custom_query: Optional[str] = None
    admin_confirmed_permission: bool = False


class StagedApplyBody(BaseModel):
    session_id: str = ""
    row_keys: list[str] = Field(default_factory=list)
    confirm: bool = False
    confirm_commercial_permission: bool = False
    dry_run: bool = True


def _log(event: str, **extra: Any) -> None:
    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "event": event, **extra}
    _LOGS.append(row)
    if len(_LOGS) > 2000:
        del _LOGS[: len(_LOGS) - 2000]


def _public_base() -> str:
    public_base = (
        os.environ.get("PUBLIC_SITE_URL")
        or os.environ.get("SITE_URL")
        or os.environ.get("WC_SITE_URL")
        or "https://www.samphone.eu"
    ).strip().rstrip("/")
    if "127.0.0.1" in public_base or "localhost" in public_base:
        public_base = "https://www.samphone.eu"
    if public_base.startswith("http://"):
        public_base = "https://" + public_base[len("http://") :]
    return public_base


def _scan_missing_products(woo: Any, *, q: str = "") -> list[dict]:
    """Scan the full admin catalog for rows without a real image."""
    cache_key = (q or "").strip().lower()
    cached = _MISSING_CACHE.get(cache_key)
    now = time.time()
    if cached and now - cached[0] < _MISSING_CACHE_TTL_SEC:
        return list(cached[1])

    page_size = 200
    collected: list[dict] = []
    scanned = 0
    items: list = []
    page_offset = 0
    catalog_total = 0
    # Hard ceiling guards runaway scans; real catalogues are well under this.
    scan_cap = 100_000
    while scanned < scan_cap:
        if hasattr(woo, "list_admin_products"):
            page = woo.list_admin_products(q=q or "", limit=page_size, offset=page_offset) or {}
            items = page.get("items") or page.get("products") or []
            catalog_total = int(page.get("total") or 0)
        elif hasattr(woo, "filter_products"):
            items = (
                woo.filter_products(q=q or None, limit=page_size, offset=page_offset, user={"role": "admin"})
                or []
            )
            catalog_total = 0
        else:
            break
        if not items:
            break
        for p in items:
            scanned += 1
            if product_has_real_image(p):
                continue
            desc = (
                p.get("description")
                or p.get("short_description")
                or p.get("shortDescription")
                or ""
            )
            if not isinstance(desc, str):
                desc = str(desc or "")
            # Strip light HTML so Partob matching sees plain words.
            desc = re.sub(r"<[^>]+>", " ", desc)
            desc = re.sub(r"\s+", " ", desc).strip()[:500]
            collected.append(
                {
                    "id": str(p.get("id") or p.get("wc_id") or ""),
                    "wc_id": p.get("wc_id"),
                    "title": p.get("title") or p.get("name") or "",
                    "sku": p.get("sku") or "",
                    "description": desc,
                    "image": p.get("image") or "",
                    "source": "catalog",
                }
            )
        page_offset += page_size
        if len(items) < page_size:
            break
        if catalog_total and page_offset >= catalog_total:
            break

    _MISSING_CACHE[cache_key] = (now, collected)
    return list(collected)


def _list_missing_products(
    woo: Any, *, q: str = "", limit: int = 40, offset: int = 0
) -> tuple[list[dict], Optional[int], bool]:
    collected = _scan_missing_products(woo, q=q)
    page = collected[offset : offset + limit]
    has_more = len(collected) > offset + limit
    return page, len(collected), has_more


def invalidate_missing_image_cache() -> None:
    _MISSING_CACHE.clear()


def _attach_partob_image(woo: Any, product_id: str, image_url: str, *, root_dir: Path) -> dict[str, Any]:
    from security_hardening import assert_safe_image_bytes

    raw = download_image(image_url)
    ext = assert_safe_image_bytes(raw, max_bytes=8 * 1024 * 1024)
    try:
        from product_image_process import process_product_upload_safe

        processed = process_product_upload_safe(raw, preserve_crop=False)
        if processed.get("processed"):
            raw = processed["data"]
            ext = processed["ext"]
    except Exception:
        pass

    doc = woo.get_product_by_uuid(product_id, False) if hasattr(woo, "get_product_by_uuid") else None
    if not doc or not doc.get("wc_id"):
        raise HTTPException(status_code=404, detail="Product not found")
    wc_id = int(doc["wc_id"])
    upload_dir = root_dir / "uploads" / "products"
    upload_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{wc_id}_partob_{int(time.time())}{ext}"
    dest = (upload_dir / fname).resolve()
    if not str(dest).startswith(str(upload_dir.resolve())):
        raise HTTPException(status_code=400, detail="Invalid upload path")
    dest.write_bytes(raw)
    public_url = f"{_public_base()}/uploads/products/{fname}"
    woo.update_product_admin(product_id, image_url=public_url)
    invalidate_missing_image_cache()
    return {"ok": True, "image_url": public_url, "wc_id": wc_id, "bytes": len(raw), "source_image": image_url}


def register_image_finder_routes(
    api_router: APIRouter,
    *,
    get_current_admin: Callable,
    get_woo_db: Callable,
    woo_catalog_enabled: Callable[[], bool],
) -> None:
    root_dir = Path(__file__).resolve().parent

    @api_router.get("/admin/image-finder/status")
    async def image_finder_status(_admin=Depends(get_current_admin)):
        st = index_status()
        return {
            "ok": True,
            "provider": "partob",
            "source": PARTOB_ORIGIN,
            "index": st,
            "jobs": len(_JOBS),
            "items": len(_ITEMS),
            "permission_required": True,
            "note": "Images are matched from Partob English product sitemaps. Auto-apply requires admin_confirmed_permission.",
        }

    @api_router.post("/admin/image-finder/refresh-index")
    async def image_finder_refresh(_admin=Depends(get_current_admin)):
        try:
            data = build_index(force=True)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Partob index refresh failed: {exc}") from exc
        _log("index_refresh", product_count=data.get("product_count"))
        return {"ok": True, "product_count": data.get("product_count"), "built_at": data.get("built_at"), "ms": data.get("ms")}

    @api_router.get("/admin/image-finder/missing")
    async def image_finder_missing(
        q: str = "",
        limit: int = 40,
        offset: int = 0,
        _admin=Depends(get_current_admin),
    ):
        if not woo_catalog_enabled():
            raise HTTPException(status_code=501, detail="Catalog MySQL required")
        woo = get_woo_db()
        try:
            items, total, has_more = _list_missing_products(
                woo, q=q, limit=min(max(limit, 1), 500), offset=max(offset, 0)
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)[:300]) from exc
        return {"items": items, "total": total, "has_more": has_more}

    @api_router.get("/admin/image-finder/items")
    async def image_finder_items(
        status: str = "",
        job_id: Optional[int] = None,
        limit: int = 40,
        offset: int = 0,
        _admin=Depends(get_current_admin),
    ):
        rows = list(_ITEMS.values())
        if job_id is not None:
            rows = [r for r in rows if int(r.get("job_id") or 0) == int(job_id)]
        if status:
            rows = [r for r in rows if str(r.get("status") or "") == status]
        rows.sort(key=lambda r: int(r.get("id") or 0), reverse=True)
        page = rows[offset : offset + limit]
        out = []
        for item in page:
            top = None
            for c in _CANDIDATES.values():
                if int(c.get("item_id") or 0) == int(item["id"]) and c.get("status") == "proposed":
                    if top is None or float(c.get("score") or 0) > float(top.get("score") or 0):
                        top = c
            out.append({"item": item, "top_candidate": top})
        return {"items": out, "total": len(rows)}

    @api_router.get("/admin/image-finder/items/{item_id}")
    async def image_finder_item_detail(item_id: int, _admin=Depends(get_current_admin)):
        item = _ITEMS.get(int(item_id))
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        cands = [c for c in _CANDIDATES.values() if int(c.get("item_id") or 0) == int(item_id)]
        cands.sort(key=lambda c: float(c.get("score") or 0), reverse=True)
        logs = [l for l in _LOGS if int(l.get("item_id") or 0) == int(item_id)]
        return {"item": item, "candidates": cands, "logs": logs[-50:]}

    @api_router.get("/admin/image-finder/logs")
    async def image_finder_logs(
        job_id: Optional[int] = None,
        item_id: Optional[int] = None,
        limit: int = 100,
        _admin=Depends(get_current_admin),
    ):
        rows = list(_LOGS)
        if job_id is not None:
            rows = [r for r in rows if int(r.get("job_id") or 0) == int(job_id)]
        if item_id is not None:
            rows = [r for r in rows if int(r.get("item_id") or 0) == int(item_id)]
        return {"items": rows[-max(1, min(limit, 500)) :]}

    @api_router.post("/admin/image-finder/auto-find")
    async def image_finder_auto_find(body: AutoFindBody, _admin=Depends(get_current_admin)):
        if not woo_catalog_enabled():
            raise HTTPException(status_code=501, detail="Catalog MySQL required")
        if body.mode == "auto_apply" and not (
            body.confirm_auto_apply and body.admin_confirmed_permission
        ):
            raise HTTPException(
                status_code=400,
                detail="auto_apply requires confirm_auto_apply and admin_confirmed_permission",
            )
        if body.refresh_index or not index_status().get("ready"):
            try:
                build_index(force=bool(body.refresh_index))
            except Exception as exc:
                raise HTTPException(status_code=502, detail=f"Partob index unavailable: {exc}") from exc

        woo = get_woo_db()
        missing, _, _ = _list_missing_products(
            woo, q=body.q or "", limit=body.max_products, offset=body.offset
        )
        missing = missing[: body.batch_size]

        global _NEXT_JOB, _NEXT_ITEM, _NEXT_CAND
        job_id = _NEXT_JOB
        _NEXT_JOB += 1
        _JOBS[job_id] = {
            "id": job_id,
            "mode": body.mode,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "count": len(missing),
        }
        results: list[dict[str, Any]] = []
        applied = 0
        for prod in missing:
            item_id = _NEXT_ITEM
            _NEXT_ITEM += 1
            item = {
                "id": item_id,
                "job_id": job_id,
                "product_id": prod["id"],
                "wc_id": prod.get("wc_id"),
                "title": prod.get("title") or "",
                "sku": prod.get("sku") or "",
                "description": (prod.get("description") or "")[:200],
                "status": "scanned",
                "source": "partob",
            }
            _ITEMS[item_id] = item
            matches = (
                find_matches(
                    title=item["title"],
                    sku=item["sku"],
                    description=str(prod.get("description") or ""),
                    limit=5,
                )
                if body.include_web
                else []
            )
            top = matches[0] if matches else None
            for m in matches:
                cid = _NEXT_CAND
                _NEXT_CAND += 1
                _CANDIDATES[cid] = {
                    "id": cid,
                    "item_id": item_id,
                    "status": "proposed",
                    **m,
                }
            row: dict[str, Any] = {"item": item, "matches": matches, "top": top}
            if top and body.mode == "validate" and body.download_validate:
                try:
                    raw = download_image(str(top["image_url"]))
                    row["validated_bytes"] = len(raw)
                    item["status"] = "validated"
                except Exception as exc:
                    row["validate_error"] = str(exc)
                    item["status"] = "validate_failed"
            score = float((top or {}).get("score") or 0)
            if top and body.mode == "auto_apply" and score >= float(body.min_auto_score):
                try:
                    attached = _attach_partob_image(
                        woo, str(prod["id"]), str(top["image_url"]), root_dir=root_dir
                    )
                    item["status"] = "applied"
                    row["applied"] = attached
                    applied += 1
                    _log("auto_apply", job_id=job_id, item_id=item_id, product_id=prod["id"], **attached)
                except Exception as exc:
                    item["status"] = "apply_failed"
                    row["apply_error"] = str(exc)[:300]
                    _log("auto_apply_failed", job_id=job_id, item_id=item_id, error=str(exc)[:300])
            elif top and body.mode == "auto_apply" and score < float(body.min_auto_score):
                item["status"] = "skipped_low_score"
                row["skip_reason"] = f"score {score:.2f} below min_auto_score {body.min_auto_score}"
            results.append(row)
            _log("scan", job_id=job_id, item_id=item_id, matches=len(matches), title=item["title"][:120])

        return {
            "ok": True,
            "job_id": job_id,
            "mode": body.mode,
            "scanned": len(results),
            "matched": sum(1 for r in results if r.get("top")),
            "applied": applied,
            "min_auto_score": body.min_auto_score,
            "source": PARTOB_ORIGIN,
            "results": results,
        }

    @api_router.post("/admin/image-finder/batch")
    async def image_finder_batch(body: BatchBody, _admin=Depends(get_current_admin)):
        # Alias of auto-find with product_ids support.
        mode = "scan_only"
        if body.auto_apply and not body.dry_run:
            mode = "auto_apply"
        elif not body.dry_run:
            mode = "validate"
        payload = AutoFindBody(
            mode=mode,
            batch_size=body.batch_size,
            max_products=body.batch_size,
            download_validate=body.download_images,
            confirm_auto_apply=body.auto_apply and not body.dry_run,
            admin_confirmed_permission=body.admin_confirmed_permission,
            q=body.custom_query,
        )
        if body.product_ids:
            if not woo_catalog_enabled():
                raise HTTPException(status_code=501, detail="Catalog MySQL required")
            if mode == "auto_apply" and not body.admin_confirmed_permission:
                raise HTTPException(status_code=400, detail="admin_confirmed_permission required")
            woo = get_woo_db()
            if not index_status().get("ready"):
                build_index(force=False)
            global _NEXT_JOB, _NEXT_ITEM, _NEXT_CAND
            job_id = _NEXT_JOB
            _NEXT_JOB += 1
            results = []
            applied = 0
            for pid in body.product_ids[: body.batch_size]:
                doc = woo.get_product_by_uuid(str(pid), True, {"role": "admin"}) if hasattr(woo, "get_product_by_uuid") else None
                if not doc:
                    continue
                item_id = _NEXT_ITEM
                _NEXT_ITEM += 1
                item = {
                    "id": item_id,
                    "job_id": job_id,
                    "product_id": str(doc.get("id") or pid),
                    "wc_id": doc.get("wc_id"),
                    "title": doc.get("title") or doc.get("name") or "",
                    "sku": doc.get("sku") or "",
                    "status": "scanned",
                }
                _ITEMS[item_id] = item
                matches = find_matches(title=item["title"], sku=item["sku"], limit=5)
                top = matches[0] if matches else None
                for m in matches:
                    cid = _NEXT_CAND
                    _NEXT_CAND += 1
                    _CANDIDATES[cid] = {"id": cid, "item_id": item_id, "status": "proposed", **m}
                row: dict[str, Any] = {"item": item, "matches": matches, "top": top}
                if top and mode == "auto_apply":
                    attached = _attach_partob_image(woo, item["product_id"], str(top["image_url"]), root_dir=root_dir)
                    item["status"] = "applied"
                    row["applied"] = attached
                    applied += 1
                results.append(row)
            return {"ok": True, "job_id": job_id, "mode": mode, "scanned": len(results), "applied": applied, "results": results}
        return await image_finder_auto_find(payload, _admin)

    @api_router.post("/admin/image-finder/items/{item_id}/retry")
    async def image_finder_retry(item_id: int, _admin=Depends(get_current_admin)):
        item = _ITEMS.get(int(item_id))
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        matches = find_matches(title=item.get("title") or "", sku=item.get("sku") or "", limit=5)
        global _NEXT_CAND
        for m in matches:
            cid = _NEXT_CAND
            _NEXT_CAND += 1
            _CANDIDATES[cid] = {"id": cid, "item_id": int(item_id), "status": "proposed", **m}
        item["status"] = "retried"
        return {"ok": True, "item": item, "matches": matches}

    @api_router.post("/admin/image-finder/candidates/{candidate_id}/approve")
    async def image_finder_approve(
        candidate_id: int,
        body: dict | None = None,
        _admin=Depends(get_current_admin),
    ):
        body = body or {}
        if not body.get("admin_confirmed_permission") and not body.get("confirm_commercial_permission"):
            raise HTTPException(status_code=400, detail="confirm_commercial_permission required")
        if not woo_catalog_enabled():
            raise HTTPException(status_code=501, detail="Catalog MySQL required")
        cand = _CANDIDATES.get(int(candidate_id))
        if not cand:
            raise HTTPException(status_code=404, detail="Candidate not found")
        item = _ITEMS.get(int(cand.get("item_id") or 0))
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        woo = get_woo_db()
        attached = _attach_partob_image(woo, str(item["product_id"]), str(cand["image_url"]), root_dir=root_dir)
        cand["status"] = "approved"
        item["status"] = "applied"
        _log("approve", candidate_id=candidate_id, item_id=item["id"], **attached)
        return {"ok": True, "candidate": cand, "item": item, "applied": attached}

    @api_router.post("/admin/image-finder/candidates/{candidate_id}/reject")
    async def image_finder_reject(candidate_id: int, _admin=Depends(get_current_admin)):
        cand = _CANDIDATES.get(int(candidate_id))
        if not cand:
            raise HTTPException(status_code=404, detail="Candidate not found")
        cand["status"] = "rejected"
        return {"ok": True, "candidate": cand}

    @api_router.get("/admin/image-finder/catalogue-images")
    async def catalogue_images(_admin=Depends(get_current_admin)):
        st = index_status()
        return {"ok": True, "provider": "partob", **st}

    @api_router.post("/admin/image-finder/supplier-catalogue/preview")
    async def supplier_catalogue_preview(_admin=Depends(get_current_admin)):
        return {
            "ok": True,
            "message": "Partob uses sitemap indexing. Prefer POST /admin/image-finder/refresh-index then auto-find.",
            "source": PARTOB_ORIGIN,
        }

    @api_router.post("/admin/image-finder/local-images/preview")
    async def local_images_preview(_admin=Depends(get_current_admin)):
        return {"ok": True, "message": "Local image zip matching is not enabled in this Partob build."}

    @api_router.post("/admin/image-finder/staged/apply")
    async def staged_apply(body: StagedApplyBody, _admin=Depends(get_current_admin)):
        if not body.confirm_commercial_permission:
            raise HTTPException(status_code=400, detail="confirm_commercial_permission required")
        if body.dry_run or not body.confirm:
            return {"ok": True, "dry_run": True, "would_apply": body.row_keys}
        raise HTTPException(status_code=501, detail="Use candidate approve or auto-find auto_apply for Partob images")
