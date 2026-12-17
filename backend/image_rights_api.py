"""Admin API: record commercial image-permission acknowledgements."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

PARTOB_ORIGIN = "https://partob.com"


class PermissionAckBody(BaseModel):
    source: str = Field(default=PARTOB_ORIGIN, max_length=200)
    confirmed: bool = False
    note: str = Field(default="", max_length=1000)


def _store_path() -> Path:
    return Path(__file__).resolve().parent / "_scrape" / "image_rights_acks.json"


def _load() -> list[dict[str, Any]]:
    path = _store_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save(rows: list[dict[str, Any]]) -> None:
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def register_image_rights_routes(
    api_router: APIRouter,
    *,
    get_current_admin: Callable,
    get_woo_db: Callable | None = None,
    woo_catalog_enabled: Callable[[], bool] | None = None,
) -> None:
    def _partob_state() -> dict[str, Any]:
        rows = _load()
        partob = [r for r in rows if "partob" in str(r.get("source") or "").lower() and r.get("confirmed")]
        return {
            "sources": [
                {
                    "id": "partob",
                    "label": "Partob.com",
                    "url": PARTOB_ORIGIN,
                    "confirmed": bool(partob),
                    "last_ack": partob[-1] if partob else None,
                }
            ],
            "acks": rows[-20:],
            "confirmed": bool(partob),
        }

    @api_router.get("/admin/image-rights/status")
    async def image_rights_status(_admin=Depends(get_current_admin)):
        return {"ok": True, **_partob_state()}

    @api_router.get("/admin/image-rights/meta")
    async def image_rights_meta(_admin=Depends(get_current_admin)):
        return {"ok": True, "provider": "partob", "source": PARTOB_ORIGIN, **_partob_state()}

    @api_router.get("/admin/image-rights/summary")
    async def image_rights_summary(_admin=Depends(get_current_admin)):
        st = _partob_state()
        return {
            "ok": True,
            "confirmed_sources": 1 if st["confirmed"] else 0,
            "pending_sources": 0 if st["confirmed"] else 1,
            **st,
        }

    @api_router.post("/admin/image-rights/acknowledge")
    async def image_rights_ack(body: PermissionAckBody, _admin=Depends(get_current_admin)):
        if not body.confirmed:
            raise HTTPException(status_code=400, detail="confirmed must be true")
        admin = _admin if isinstance(_admin, dict) else {}
        row = {
            "source": (body.source or PARTOB_ORIGIN).strip(),
            "confirmed": True,
            "note": (body.note or "").strip(),
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "admin_email": str(admin.get("email") or admin.get("username") or ""),
        }
        rows = _load()
        rows.append(row)
        _save(rows)
        return {"ok": True, "ack": row}
