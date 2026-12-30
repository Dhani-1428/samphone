"""Catalog service — MySQL WooCommerce products as the app catalog source of truth."""
from __future__ import annotations

import logging
import re
import time
import uuid
from typing import Any, Optional

from catalog_db import get_catalog_db
from catalog_pagination import clamp_page, product_page
from catalog_sort import sort_products
from repositories.product_repository import get_product_repository
from stock import UNMANAGED_IN_STOCK_QTY, normalize_stock
from wholesale import (
    can_see_business_pricing,
    enrich_product_pricing,
    is_accessory_for_public_pricing,
    map_public_retail_price,
    sanitize_products,
)
from catalog_images import is_placeholder_image, product_has_real_image, real_image_urls
from woocommerce_classify import classify, clean_description, is_title_only_description, nice, phone_brand

logger = logging.getLogger(__name__)

# Home screen category rows: (key, title, see-all group, filter kwargs)
HOME_RAIL_SECTIONS: tuple[tuple[str, str, str, dict[str, str]], ...] = (
    ("repair-tools", "Repair Tools", "Repairing Tools", {"category_group": "Repairing Tools"}),
    ("memory-cards", "Memory Cards", "Cards", {"category_group": "Cards"}),
    ("adapters", "Adapters", "Chargers", {"leaf_category": "Adapters"}),
    ("car-support", "Mobile Car Support", "Mobile Car", {"category_group": "Mobile Car"}),
    ("magsafe-covers", "MagSafe Covers", "Original Accessories", {"q": "magsafe"}),
    ("wireless-headsets", "Wireless Headsets", "Headphones", {"category_group": "Headphones"}),
    ("power-bank", "Power Bank", "Powerbanks", {"category_group": "Powerbanks"}),
    ("cables", "Cables", "Cables", {"category_group": "Cables"}),
    ("screen-protectors", "Screen Protectors", "Original Accessories", {"q": "tempered glass"}),
    ("phone-cases", "Phone Cases", "Original Accessories", {"q": "phone case"}),
    ("chargers", "Chargers", "Chargers", {"category_group": "Chargers"}),
)

_PREVIEW_KEYS = (
    "id",
    "wc_id",
    "slug",
    "title",
    "category",
    "brand",
    "subcategory",
    "model",
    "model_wc_id",
    "part_type",
    "leaf_category",
    "sku",
    "price",
    "regularPrice",
    "salePrice",
    "on_sale",
    "wholesalePrice",
    "b2b_price",
    "b2c_price",
    "retailPrice",
    "compareAtPrice",
    "image",
    "images",
    "best_seller",
    "new_arrival",
    "rating",
    "reviews",
    "in_stock",
    "stock_quantity",
    "permalink",
    "created_at",
)


def _preview_product(product: dict) -> dict:
    """Drop descriptions/attributes so Home rails stay small."""
    out = {k: product.get(k) for k in _PREVIEW_KEYS if k in product}
    images = product.get("images") or []
    if isinstance(images, list) and images:
        out["images"] = [images[0]]
        out.setdefault("image", images[0])
    elif product.get("image"):
        out["image"] = product.get("image")
        out["images"] = [product.get("image")]
    return out


def _stable_id(wc_id: int) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"samphone:{int(wc_id)}"))


def _parse_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_int(value: Any, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _iso_dt(value: Any) -> str | None:
    if value is None or value == "":
        return None
    try:
        from datetime import datetime, timezone

        if isinstance(value, datetime):
            dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
            return dt.isoformat()
        raw = str(value).strip()
        if not raw or raw.startswith("0000"):
            return None
        return raw
    except Exception:
        return None


def _is_new_arrival(created_at: Any, *, days: int = 365) -> bool:
    """True when the product is recent. Missing dates stay eligible so just-added items are not dropped."""
    if created_at is None or created_at == "":
        return True
    try:
        from datetime import datetime, timedelta, timezone

        if isinstance(created_at, datetime):
            dt = created_at
        else:
            raw = str(created_at).strip().replace("Z", "+00:00")
            if " " in raw and "T" not in raw:
                raw = raw.replace(" ", "T", 1)
            dt = datetime.fromisoformat(raw[:19])
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt >= now - timedelta(days=days)
    except Exception:
        return True


def model_matches_brand_request(name: str, stored_brand: str, requested: str) -> bool:
    """Brand menus use slugs (honor, oppo-reno) that do not match the stored brand field."""
    req = (requested or "").strip().lower()
    stored = (stored_brand or "").strip().lower()
    hay = re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()
    if not req or req == "all":
        return True
    if req == "honor":
        return "honor" in hay.split() or stored == "honor"
    if req in {"iphone", "apple"}:
        if stored in {"apple", "iphone"}:
            return True
        if re.search(r"\b(iphone|ipad)\b", hay) or "i phone" in hay or "i pad" in hay or "apple watch" in hay:
            return True
        # Bare "14 Pro" style Woo categories — Apple only, never Xiaomi/Samsung pages.
        return bool(re.fullmatch(r"(?:se\s*20\d{2}|\d{1,2}s?\s*(?:pro max|pro|plus|mini))", hay))
    if req in {"xiaomi", "redmi", "poco"}:
        if stored in {"xiaomi", "redmi", "poco"}:
            return True
        return bool(re.search(r"\b(xiaomi|redmi|poco)\b", hay) or re.search(r"\bmi\b", hay))
    if req in {"samsung", "galaxy"}:
        if stored in {"samsung", "galaxy"}:
            return True
        return bool(re.search(r"\b(samsung|galaxy)\b", hay) or re.fullmatch(r"s\d{1,2}(?:\s*(?:fe|plus|\+|ultra))?", hay))
    if req in {"oppo", "oppo-reno", "opporeno"}:
        return stored == "oppo" or bool(re.search(r"\b(oppo|reno)\b", hay))
    if req in {"oneplus", "one-plus", "one plus"}:
        return stored == "oneplus" or "one plus" in hay or "oneplus" in hay.replace(" ", "")
    if req in {"google", "google-pixel", "pixel"}:
        return stored in {"google pixel", "google", "pixel"} or "pixel" in hay.split()
    aliases = {
        "iphone": {"apple", "iphone"},
        "apple": {"apple", "iphone"},
        "xiaomi": {"xiaomi", "redmi", "poco"},
        "redmi": {"xiaomi", "redmi", "poco"},
        "poco": {"xiaomi", "redmi", "poco"},
        "samsung": {"samsung", "galaxy"},
        "galaxy": {"samsung", "galaxy"},
        "google-pixel": {"google pixel", "google", "pixel"},
        "google": {"google pixel", "google", "pixel"},
        "pixel": {"google pixel", "google", "pixel"},
    }.get(req, {req})
    return stored in aliases


class CatalogService:
    """Drop-in replacement for WooCommerce REST catalog methods used by server.py."""

    def __init__(self) -> None:
        self.repo = get_product_repository()
        self.db = get_catalog_db()
        self._models_cache: tuple[float, list[dict], dict[int, dict]] | None = None
        self._markup_cache: tuple[float, float] | None = None
        self._model_list_cache: dict[tuple, tuple[float, list[dict]]] = {}

    _MODEL_LIST_TTL_SEC = 120
    _MODEL_LIST_CACHE_MAX = 80

    def clear_list_cache(self) -> None:
        """Drop in-process model / models list caches after admin or sync commits."""
        self._model_list_cache.clear()
        self._models_cache = None
        self._markup_cache = None

    def _cached_model_products(
        self,
        *,
        brand: Optional[str],
        model: Optional[str],
        model_wc_id: Optional[int],
        in_stock: Optional[bool],
    ) -> list[dict]:
        rec = self._find_catalog_model(brand=brand, model=model, model_wc_id=model_wc_id)
        key = (
            int(rec["wc_id"]) if rec else 0,
            (rec.get("slug") if rec else None) or (model or "").strip().lower(),
            in_stock,
        )
        now = time.time()
        hit = self._model_list_cache.get(key)
        if hit and now - hit[0] < self._MODEL_LIST_TTL_SEC:
            return hit[1]
        products = self._collect_model_products(
            brand=brand,
            model=model,
            model_wc_id=model_wc_id,
            in_stock=in_stock,
        )
        self._model_list_cache[key] = (now, products)
        if len(self._model_list_cache) > self._MODEL_LIST_CACHE_MAX:
            oldest = min(self._model_list_cache.items(), key=lambda kv: kv[1][0])
            self._model_list_cache.pop(oldest[0], None)
        return products

    def _default_markup(self) -> float:
        now = time.time()
        if self._markup_cache and now - self._markup_cache[0] < 600:
            return self._markup_cache[1]
        value = self.repo.get_default_markup()
        self._markup_cache = (now, value)
        return value

    def configured(self) -> bool:
        return self.db.configured()

    def health(self) -> dict[str, Any]:
        return self.db.health()

    def warm_catalog(self) -> dict[str, Any]:
        started = time.time()
        self.db.ensure_app_tables()
        # Warm cheap caches so first product request does not open extra sockets.
        try:
            self._default_markup()
            self.repo.site_url()
            self._load_models()
            indexed = self.repo.warm_uuid_index()
            logger.info("Catalog uuid index warmed: %s products", indexed)
        except Exception as exc:
            logger.warning("Catalog warm cache skipped: %s", exc)
        vocab_info: dict[str, Any] = {}
        try:
            from catalog_vocab import load_catalog_vocab

            vocab = load_catalog_vocab(force=True)
            vocab_info = dict(vocab.source_counts)
            logger.info("Voice search trained on catalog vocab: %s", vocab_info)
        except Exception as exc:
            logger.warning("Catalog voice vocab warm skipped: %s", exc)
        h = self.health()
        return {
            "ok": bool(h.get("ok")),
            "products": h.get("published_products") or 0,
            "load_ms": int((time.time() - started) * 1000),
            "source": "catalog_mysql",
            "hint": h.get("hint"),
            "error": h.get("error"),
            "voice_vocab": vocab_info,
        }

    def stats(self) -> dict[str, Any]:
        h = self.health()
        cats = self.repo.list_categories()
        models, _ = self._load_models()
        return {
            "published_products": h.get("published_products") or 0,
            "product_categories": len(cats),
            "phone_models": len(models),
            "catalog_cached": h.get("published_products") or 0,
            "source": "catalog_mysql",
        }

    def admin_stats(self) -> dict[str, Any]:
        counts = self.repo.dashboard_counts()
        h = self.health()
        return {
            "total_products": counts.get("total_products") or h.get("published_products") or 0,
            "low_stock": counts.get("low_stock") or 0,
            "out_of_stock": counts.get("out_of_stock") or 0,
            "published_products": h.get("published_products") or 0,
            "source": "catalog_mysql",
        }

    def _load_models(self) -> tuple[list[dict], dict[int, dict]]:
        now = time.time()
        if self._models_cache and now - self._models_cache[0] < 3600:
            return self._models_cache[1], self._models_cache[2]
        # Prefer disk models cache used by the REST layer if present.
        try:
            from pathlib import Path
            import json

            for path in (
                Path(__file__).resolve().parent.parent / "models_cache.json",
                Path(__file__).resolve().parent.parent / "_scrape" / "models_catalog.json",
            ):
                if not path.is_file():
                    continue
                raw = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(raw, list) or not raw:
                    continue
                models = []
                model_ids: dict[int, dict] = {}
                for row in raw:
                    entry = dict(row)
                    entry["wc_id"] = int(entry["wc_id"])
                    entry["count"] = int(entry.get("count") or 0)
                    models.append(entry)
                    model_ids[entry["wc_id"]] = entry
                models.sort(key=lambda m: (m.get("brand", ""), m.get("name", "")))
                self._models_cache = (now, models, model_ids)
                return models, model_ids
        except Exception as exc:
            logger.warning("Could not load models cache: %s", exc)

        # Fallback: leaf product_cat terms with moderate counts as models
        cats = self.repo.list_categories()
        models = []
        model_ids: dict[int, dict] = {}
        for c in cats:
            if c["parent"] and 1 <= c["count"] <= 20000:
                brand = phone_brand(c["name"])
                entry = {
                    "wc_id": c["wc_id"],
                    "name": c["name"],
                    "slug": c["slug"],
                    "brand": brand,
                    "count": c["count"],
                }
                models.append(entry)
                model_ids[c["wc_id"]] = entry
        self._models_cache = (now, models, model_ids)
        return models, model_ids

    def _brand_aliases(self, brand: Optional[str]) -> set[str]:
        b = (brand or "").strip().lower()
        if not b:
            return set()
        aliases = {
            "iphone": {"apple", "iphone"},
            "apple": {"apple", "iphone"},
            "xiaomi": {"xiaomi", "redmi", "poco"},
            "redmi": {"xiaomi", "redmi", "poco"},
            "poco": {"xiaomi", "redmi", "poco"},
            "samsung": {"samsung", "galaxy"},
            "galaxy": {"samsung", "galaxy"},
            "google-pixel": {"google pixel", "google", "pixel"},
            "google": {"google pixel", "google", "pixel"},
            "pixel": {"google pixel", "google", "pixel"},
            "motorola": {"motorola", "moto"},
            "moto": {"motorola", "moto"},
        }.get(b, {b})
        return {a.lower() for a in aliases}

    def _model_entry_fits_brand(self, entry: dict, brand: Optional[str]) -> bool:
        """Reject cross-family hits (e.g. iPhone 14 Pro when browsing Xiaomi)."""
        req = (brand or "").strip()
        if not req:
            return True
        from model_match import title_conflicts_with_brand

        name = str(entry.get("name") or "")
        stored = str(entry.get("brand") or "").strip()
        if title_conflicts_with_brand(name, req):
            return False
        brand_ok = self._brand_aliases(req)
        stored_l = stored.lower()
        if stored_l and stored_l not in {"other", "multi-brand", "multibrand"}:
            return stored_l in brand_ok
        return model_matches_brand_request(name, stored, req)

    @staticmethod
    def _norm_iphone_token(value: str) -> str:
        text = re.sub(r"[-_]+", " ", (value or "").lower()).strip()
        text = re.sub(r"\s+", " ", text)
        return re.sub(r"\bi\s*phone\b", "iphone", text)

    @staticmethod
    def _compact_model_key(value: str) -> str:
        return re.sub(r"[^a-z0-9]+", "", CatalogService._norm_iphone_token(value))

    _MODEL_SIBLING_EXT = (
        "promax",
        "proplus",
        "pro+",
        "plus",
        "ultra",
        "mini",
        "air",
        "lite",
        "fe",
        "zoom",
        "xzoom",
        "pro",
        "max",
        "x",
        "e",
    )

    @classmethod
    def _rest_is_hardware_code(cls, rest: str) -> bool:
        r = (rest or "").lower()
        if not r:
            return True
        return bool(re.fullmatch(r"(cph|sm|se|xt|tas|amn|moto|a)?[a-z]?\d{3,6}[a-z0-9]*", r))

    @classmethod
    def _rest_is_sibling_extender(cls, rest: str) -> bool:
        r = (rest or "").lower()
        if not r:
            return False
        return any(r == ext or r.startswith(ext) for ext in cls._MODEL_SIBLING_EXT)

    @classmethod
    def _compact_model_penalty(cls, want_c: str, name_c: str) -> int | None:
        """Lower is better. None = sibling hijack / unrelated."""
        if not want_c or not name_c:
            return None
        if name_c == want_c:
            return 0
        if name_c.startswith(want_c):
            rest = name_c[len(want_c) :]
            if cls._rest_is_sibling_extender(rest):
                return None
            if cls._rest_is_hardware_code(rest):
                return 1
            return 4
        idx = name_c.find(want_c)
        if idx < 0:
            return None
        before = name_c[:idx]
        rest = name_c[idx + len(want_c) :]
        brandish = {
            "oppo", "apple", "iphone", "samsung", "galaxy", "xiaomi", "redmi", "poco",
            "honor", "huawei", "realme", "vivo", "motorola", "moto", "google", "pixel",
            "oneplus", "nokia", "tecno", "infinix", "nothing", "sony", "lg", "tcl",
            "alcatel", "zte", "lenovo",
        }
        if before and before not in brandish and (len(before) > 10 or not before.isalpha()):
            return None
        if cls._rest_is_sibling_extender(rest):
            return None
        if rest == "" or cls._rest_is_hardware_code(rest):
            return 1 if before else 0
        return 5

    def _find_catalog_model(
        self,
        *,
        brand: Optional[str],
        model: Optional[str],
        model_wc_id: Optional[int],
    ) -> Optional[dict]:
        models, model_ids = self._load_models()
        if model_wc_id is not None:
            hit = model_ids.get(int(model_wc_id))
            if hit and self._model_entry_fits_brand(hit, brand):
                return hit
            if hit and brand and not self._model_entry_fits_brand(hit, brand):
                hit = None
            elif hit:
                return hit
        want = (model or "").strip().lower()
        if not want:
            return None
        spaced = re.sub(r"[-_]+", " ", want).strip()
        spaced = re.sub(r"\s+", " ", spaced)
        spaced_iphone = self._norm_iphone_token(spaced)
        slug = re.sub(r"[^a-z0-9]+", "-", want).strip("-")
        want_c = self._compact_model_key(spaced_iphone)

        def matches(entry: dict) -> bool:
            name = (entry.get("name") or "").strip().lower()
            eslug = (entry.get("slug") or "").strip().lower()
            return bool(
                name == want
                or name == spaced
                or eslug == want
                or eslug == slug
                or self._compact_model_key(name) == want_c
            )

        found = [
            m for m in models if matches(m) and self._model_entry_fits_brand(m, brand)
        ]
        if not found:
            # Compact-aware fallback — never raw substring
            # ("Oppo Reno 10" must not bind "Oppo Reno 10x zoom").
            ranked: list[tuple[int, dict]] = []
            for m in models:
                if not self._model_entry_fits_brand(m, brand):
                    continue
                pen = self._compact_model_penalty(want_c, self._compact_model_key(m.get("name") or ""))
                if pen is None:
                    pen = self._compact_model_penalty(want_c, self._compact_model_key(m.get("slug") or ""))
                if pen is None:
                    continue
                ranked.append((pen, m))
            ranked.sort(key=lambda t: (t[0], -(t[1].get("count") or 0)))
            found = [m for _, m in ranked]
        if not found:
            return None
        found.sort(
            key=lambda m: (
                self._compact_model_penalty(want_c, self._compact_model_key(m.get("name") or "")) or 50,
                0 if (m.get("slug") or "").lower() == slug else 1,
                0 if self._compact_model_key(m.get("name") or "") == want_c else 1,
                -(m.get("count") or 0),
            )
        )
        return found[0]

    def _search_all_rows(self, *, page_size: int = 500, max_rows: int = 8000, **kwargs: Any) -> list[dict]:
        rows: list[dict] = []
        offset = 0
        while offset < max_rows:
            _total, batch = self.repo.search_page(
                limit=page_size,
                offset=offset,
                include_description=False,
                **kwargs,
            )
            if not batch:
                break
            rows.extend(batch)
            offset += len(batch)
            if offset >= int(_total or 0):
                break
            if len(batch) < page_size:
                break
        return rows

    def brand_models(self, brand: str) -> list[dict]:
        from model_sort import model_rank

        models, _ = self._load_models()
        b = (brand or "").strip().lower()
        if b and b != "all":
            models = [
                m
                for m in models
                if model_matches_brand_request(str(m.get("name") or ""), str(m.get("brand") or ""), b)
            ]
        items = []
        for row in models:
            item = dict(row)
            item["count"] = int(row.get("count") or 0)
            items.append(item)
        items.sort(key=lambda m: (-model_rank(str(m.get("name") or "")), str(m.get("name") or "")))
        return items

    def _row_to_product(self, row: dict, model_ids: dict[int, dict], *, include_description: bool = False) -> Optional[dict]:
        wc_id = int(row["wc_id"])
        title_raw = (row.get("title") or "").strip()
        if not title_raw:
            return None

        categories = row.get("categories") or []
        cat_names = [c.get("name") or "" for c in categories]
        meta_cls = classify(title_raw, cat_names)

        model_name = ""
        model_wc_id = None
        for c in categories:
            cid = int(c.get("wc_id") or 0)
            if cid in model_ids:
                model_name = model_ids[cid]["name"]
                model_wc_id = cid
                break

        brand = meta_cls.get("brand") or phone_brand(title_raw)
        if brand == "Other" and model_name and model_wc_id:
            brand = model_ids[model_wc_id]["brand"]
        if brand == "Other":
            brand = phone_brand(" ".join(cat_names))
        # Product-line tokens (Ipad/Iphone) must not replace the taxonomy brand.
        _line_brands = {"ipad", "iphone", "ipod", "iwatch", "watch", "galaxy", "redmi", "poco", "pixel"}
        if model_wc_id and model_wc_id in model_ids:
            model_brand = str(model_ids[model_wc_id].get("brand") or "").strip()
            if model_brand and (
                brand == "Other" or (brand or "").strip().lower() in _line_brands
            ):
                brand = model_brand

        # B2B: samphone_b2c_pricing.business_price, then Woo wholesale / _price
        stored_biz = _parse_float(row.get("stored_business_price"))
        stored_pub = _parse_float(row.get("stored_public_price"))
        stored_override = _parse_float(row.get("override_b2c_price"))
        ww = (row.get("wholesale_customer_wholesale_price") or "").strip()
        b2b = stored_biz if stored_biz > 0 else (_parse_float(ww) if ww else 0.0)
        if b2b <= 0:
            b2b = _parse_float(row.get("price"))
        if b2b <= 0:
            b2b = _parse_float(row.get("regular_price"))

        regular = _parse_float(row.get("regular_price"), b2b)
        sale = _parse_float(row.get("sale_price"), 0.0) or None
        on_sale = bool(sale and sale > 0 and sale < regular)

        pricing_hint = {
            "category": meta_cls.get("category", "Multi-Brand"),
            "part_type": meta_cls.get("part_type", ""),
            "leaf_category": meta_cls.get("leaf_category", ""),
        }
        b2c_override = stored_override > 0
        manual_b2c = round(stored_override, 2) if b2c_override else None
        if stored_override > 0:
            b2c = round(stored_override, 2)
        else:
            b2c = map_public_retail_price(b2b, pricing_hint)
        manage = str(row.get("manage_stock") or "").lower() in {"yes", "1", "true"}
        stock_status = str(row.get("stock_status") or "instock").lower()
        if manage:
            qty = max(0, _parse_int(row.get("stock")))
            in_stock = qty > 0
        else:
            qty = UNMANAGED_IN_STOCK_QTY if stock_status == "instock" else 0
            in_stock = stock_status == "instock"

        images = real_image_urls(row.get("image_urls") or [])
        override_img = str(row.get("override_image_url") or "").strip()
        if override_img and not is_placeholder_image(override_img):
            images = [override_img] + [u for u in images if u != override_img]

        from product_variants import extract_color_variants

        color_variants = extract_color_variants(
            {
                "attributes": row.get("attributes") or [],
                "images": [{"src": u} for u in images],
            },
            row.get("variations") or None,
        )
        variant_labels = [v["label"] for v in color_variants]

        title = nice(title_raw)
        from product_taxonomy import public_taxonomy

        asg = public_taxonomy(
            title=title_raw,
            leaf=str(meta_cls.get("leaf_category") or ""),
            part_type=str(meta_cls.get("part_type") or ""),
            category=str(meta_cls.get("category") or ""),
            wc_categories=cat_names,
            stored_top=str(row.get("samphone_top") or "").strip(),
            stored_sub=str(row.get("samphone_sub") or "").strip(),
            wc_id=wc_id,
            image=images[0] if images else "",
        )
        meta_cls["taxonomy_top"] = asg["top"]
        meta_cls["taxonomy_sub"] = asg["sub"]
        if asg.get("reason") == "camera-lens-packed" and meta_cls.get("category") == "Phone Parts":
            meta_cls["category"] = "Accessories"
        attributes = row.get("attributes") or []
        description = ""
        has_catalog_description = False
        if include_description:
            raw_content = (row.get("description") or "").strip()
            raw_excerpt = (row.get("short_description") or "").strip()
            content = raw_content or raw_excerpt
            cleaned = clean_description(content)
            # Never invent manufacturer copy when Woo only has a title (or empty body).
            if cleaned and not is_title_only_description(cleaned, title_raw):
                description = cleaned
                has_catalog_description = True
            else:
                description = ""
                has_catalog_description = False

        compare_at = None
        raw_compare = row.get("override_compare_at")
        if raw_compare is not None and str(raw_compare).strip() != "":
            try:
                ca = float(raw_compare)
                if ca > 0:
                    compare_at = round(ca, 2)
            except (TypeError, ValueError):
                compare_at = None

        # Base identity specs + real WooCommerce attribute options (no invented fields).
        specs: dict[str, str] = {
            "Condition": "New",
            "Brand": brand,
        }
        if model_name:
            specs["Model"] = model_name
        if row.get("sku"):
            specs["SKU"] = str(row.get("sku"))
        leaf_or_part = meta_cls.get("leaf_category") or meta_cls.get("part_type")
        if leaf_or_part:
            specs["Type"] = str(leaf_or_part)
        reserved = {k.lower() for k in specs}
        for attr in attributes:
            if not isinstance(attr, dict):
                continue
            # Prefer visible attributes for the specs table; still include variation
            # attrs that carry real option values (colour, storage, RAM, …).
            visible = attr.get("visible")
            options = attr.get("options") or []
            if visible is False and not options:
                continue
            name = str(attr.get("name") or "").strip()
            if not name or name.lower() in reserved:
                continue
            values = [str(o).strip() for o in options if str(o).strip()]
            if not values:
                continue
            specs[name] = ", ".join(values)
            reserved.add(name.lower())

        doc = {
            "id": _stable_id(wc_id),
            "wc_id": wc_id,
            "slug": row.get("slug") or "",
            "title": title,
            "category": meta_cls.get("category", "Multi-Brand"),
            "taxonomy_top": meta_cls.get("taxonomy_top"),
            "taxonomy_sub": meta_cls.get("taxonomy_sub"),
            "brand": brand,
            "subcategory": meta_cls.get("subcategory", brand),
            "model": model_name or meta_cls.get("model", ""),
            "model_wc_id": model_wc_id,
            "part_type": meta_cls.get("part_type", ""),
            "leaf_category": meta_cls.get("leaf_category", ""),
            "sku": row.get("sku") or "",
            "price": round(b2b, 2),
            "regularPrice": round(regular, 2),
            "salePrice": round(sale, 2) if sale else None,
            "on_sale": on_sale or (compare_at is not None and b2c_override and manual_b2c is not None and compare_at > manual_b2c),
            "wholesalePrice": round(b2b, 2),
            "b2b_price": round(b2b, 2),
            "b2c_price": round(b2c, 2),
            "b2c_override": b2c_override,
            "retailPrice": round(b2c, 2),
            "stored_business_price": round(stored_biz, 2) if stored_biz > 0 else None,
            "stored_public_price": round(stored_pub, 2) if stored_pub > 0 else None,
            "stored_b2c_override": round(stored_override, 2) if stored_override > 0 else None,
            "compareAtPrice": compare_at,
            "image": images[0] if images else "",
            "images": images,
            "image_override": bool(override_img),
            "best_seller": _parse_int(row.get("total_sales")) >= 5,
            # Curated admin flag wins over date heuristic when set.
            "new_arrival": (
                True
                if str(row.get("samphone_new_arrival") or "").strip().lower() in {"1", "true", "yes"}
                else False
                if str(row.get("samphone_new_arrival") or "").strip().lower() in {"0", "false", "no"}
                else _is_new_arrival(row.get("created_at") or row.get("updated_at"))
            ),
            "created_at": _iso_dt(row.get("created_at") or row.get("updated_at")),
            "rating": round(_parse_float(row.get("wc_average_rating")), 1),
            "reviews": _parse_int(row.get("wc_review_count")),
            "description": description,
            "has_catalog_description": has_catalog_description if include_description else False,
            "permalink": f"{self.repo.site_url()}/product/{row.get('slug') or wc_id}/",
            "product_type": row.get("product_type") or "simple",
            "manage_stock": manage,
            "stock_tracked": manage,
            "stock_quantity": qty,
            "in_stock": in_stock,
            "categories": categories,
            "attributes": attributes,
            "color_variants": color_variants,
            "variants": variant_labels,
            # Never include Country of Origin on public product pages.
            "specs": specs,
        }
        return normalize_stock(doc)

    def _prepare(self, products: list[dict], user: Optional[dict]) -> list[dict]:
        tier = (user or {}).get("dealerTier") or "standard"
        enriched = []
        for p in products:
            e = enrich_product_pricing(dict(p), tier)
            # Only force DB B2C when an admin explicitly overrode the price.
            if p.get("b2c_override") and p.get("b2c_price"):
                e["retailPrice"] = float(p["b2c_price"])
                if not can_see_business_pricing(user):
                    e["price"] = float(p["b2c_price"])
            # Admin sale compare-at → strikethrough for public shoppers.
            if p.get("compareAtPrice") and float(p["compareAtPrice"]) > 0:
                e["regularPrice"] = float(p["compareAtPrice"])
                e["on_sale"] = True
                if p.get("b2c_override") and p.get("b2c_price"):
                    e["salePrice"] = float(p["b2c_price"])
            if p.get("b2b_price") is not None:
                e["wholesalePrice"] = float(p["b2b_price"])
                e["apiPrice"] = float(p["b2b_price"])
                if can_see_business_pricing(user):
                    e["price"] = float(p["b2b_price"])
                elif not p.get("b2c_override"):
                    # Public: always map live bands from business cost.
                    mapped = map_public_retail_price(float(p["b2b_price"]), p)
                    e["retailPrice"] = mapped
                    e["b2c_price"] = mapped
                    e["price"] = mapped
            enriched.append(e)
        return sanitize_products(enriched, user)

    def sync_accessory_public_prices(self, *, batch_size: int = 200, max_products: int = 5000) -> dict[str, Any]:
        """
        Write public_price (+ business_price snapshot) into samphone_b2c_pricing
        for accessory products. Business accounts still use live DB/wholesale cost.
        """
        self.db.ensure_app_tables()
        cleared = 0
        try:
            cleared = self.repo.clear_synced_b2c_overrides()
        except Exception as exc:
            logger.warning("Could not clear synced b2c overrides: %s", exc)
        written = 0
        skipped = 0
        offset = 0
        _, model_ids = self._load_models()
        while offset < max_products:
            ids = self.repo.list_product_ids(limit=batch_size, offset=offset)
            if not ids:
                break
            rows = self.repo.get_products_by_ids(ids, include_description=False)
            for row in rows:
                doc = self._row_to_product(row, model_ids, include_description=False)
                if not doc:
                    skipped += 1
                    continue
                if not is_accessory_for_public_pricing(doc):
                    skipped += 1
                    continue
                business = float(doc.get("b2b_price") or doc.get("wholesalePrice") or 0)
                if business <= 0:
                    skipped += 1
                    continue
                # Always remap from live DB cost so new bands (e.g. 50–90) apply.
                public = map_public_retail_price(business, doc)
                if public <= 0:
                    skipped += 1
                    continue
                self.repo.upsert_public_price(int(doc["wc_id"]), public, business_price=business)
                written += 1
            offset += len(ids)
            if len(ids) < batch_size:
                break
        return {"ok": True, "written": written, "skipped": skipped, "cleared_synced_overrides": cleared}

    def _hydrate_docs(self, rows: list[dict], model_ids: dict[int, dict]) -> list[dict]:
        products = []
        for row in rows:
            doc = self._row_to_product(row, model_ids)
            if doc:
                products.append(doc)
        return products

    def _collect_model_products(
        self,
        *,
        brand: Optional[str],
        model: Optional[str],
        model_wc_id: Optional[int],
        in_stock: Optional[bool] = None,
    ) -> list[dict]:
        """
        Full model catalog: every product in the WC model category, plus
        title-matched accessories/parts, then filter + parts-first sort.
        """
        from model_match import (
            filter_by_model,
            is_bare_generation_alias,
            model_aliases,
            model_has_note_line,
            title_conflicts_with_brand,
            title_has_note_line,
        )

        _, model_ids = self._load_models()
        rec = self._find_catalog_model(brand=brand, model=model, model_wc_id=model_wc_id)
        if rec:
            model_wc_id = int(rec["wc_id"])
            model_name = rec.get("name") or (model or "")
            stored_brand = str(rec.get("brand") or "").strip()
            match_brand = (brand or "").strip() or stored_brand
            if (
                stored_brand
                and stored_brand.lower() not in {"other", "multi-brand", "multibrand"}
                and not (brand or "").strip()
            ):
                match_brand = stored_brand
            category_slug = rec.get("slug")
        else:
            model_name = (model or "").strip()
            match_brand = brand
            category_slug = None

        by_wc: dict[int, dict] = {}

        # 1) Every product in the Woo model category (paginate past 500).
        if category_slug:
            rows = self._search_all_rows(
                category_slug=category_slug,
                in_stock=in_stock,
                sort="date_desc",
            )
            for doc in self._hydrate_docs(rows, model_ids):
                title = str(doc.get("title") or doc.get("name") or "")
                if match_brand and title_conflicts_with_brand(title, str(match_brand)):
                    continue
                # Drop Note-series covers that were miscategorised under iPhone/etc.
                if model_name and title_has_note_line(title) != model_has_note_line(model_name):
                    continue
                if model_wc_id is not None:
                    doc["model_wc_id"] = int(model_wc_id)
                    if model_name:
                        doc["model"] = model_name
                by_wc[int(doc["wc_id"])] = doc

        # 1b) Authoritative term membership — catches SKUs search_page may miss
        # (placeholders, zero price, odd titles with '+', etc.).
        if model_wc_id is not None:
            try:
                member_ids = self.repo.product_ids_for_category_term(int(model_wc_id))
            except Exception:
                member_ids = []
            missing = [i for i in member_ids if i not in by_wc]
            if missing:
                for doc in self._hydrate_docs(
                    self.repo.get_products_by_ids(missing),
                    model_ids,
                ):
                    title = str(doc.get("title") or doc.get("name") or "")
                    if match_brand and title_conflicts_with_brand(title, str(match_brand)):
                        continue
                    if model_name and title_has_note_line(title) != model_has_note_line(model_name):
                        continue
                    doc["model_wc_id"] = int(model_wc_id)
                    if model_name:
                        doc["model"] = model_name
                    by_wc[int(doc["wc_id"])] = doc

        # 2) Title search with aliases (accessories often omit Galaxy / WC codes).
        # Commerce titles look like "SAMSUNG A04S SILICONE SOFT JELLY", not
        # "Samsung Galaxy A04s (A047) …" — keep short codes like A04s / Samsung A04s.
        aliases = list(model_aliases(model_name, match_brand or "")) if model_name else []
        search_terms: list[str] = []
        seen_terms: set[str] = set()

        def _accept_title_term(a: str) -> bool:
            if len(a) < 3:
                return False
            if is_bare_generation_alias(a):
                return False
            # Allow short hardware / series codes (A04s, A047, S24, 13C).
            if len(a) < 5:
                return bool(re.search(r"(?i)[a-z]{0,3}\d{2,4}[a-z]{0,2}", a))
            return True

        def _add_title_term(value: str) -> None:
            a = re.sub(r"\s+", " ", (value or "").strip())
            if not _accept_title_term(a):
                return
            key = a.lower()
            if key in seen_terms:
                return
            seen_terms.add(key)
            search_terms.append(a)

        if model_name.strip():
            _add_title_term(model_name.strip())
        # Prefer commerce-short forms first (Samsung A04s / A04s) over long WC names.
        for alias in sorted(aliases, key=lambda t: (len(t) > 28, len(t))):
            _add_title_term(alias)
            if len(search_terms) >= 10:
                break

        for term in search_terms[:8]:
            rows = self._search_all_rows(
                q=term,
                in_stock=in_stock,
                sort="date_desc",
                page_size=400,
            )
            for doc in self._hydrate_docs(rows, model_ids):
                wc = int(doc["wc_id"])
                if wc not in by_wc:
                    by_wc[wc] = doc

        # 1c) Known published PT members omitted from clone membership (iPhone 17E).
        # Prefer repo rows when present; otherwise fill from PT Store API.
        from model_gap_products import MODEL_KNOWN_GAP_WC_IDS, merge_gap_products

        if model_wc_id is not None:
            gap_ids = [
                i
                for i in MODEL_KNOWN_GAP_WC_IDS.get(int(model_wc_id), [])
                if i not in by_wc
            ]
            if gap_ids:
                try:
                    for doc in self._hydrate_docs(
                        self.repo.get_products_by_ids(gap_ids),
                        model_ids,
                    ):
                        doc["model_wc_id"] = int(model_wc_id)
                        if model_name:
                            doc["model"] = model_name
                        if match_brand and not doc.get("brand"):
                            doc["brand"] = match_brand
                        by_wc[int(doc["wc_id"])] = doc
                except Exception:
                    logger.debug("gap hydrate via repo failed", exc_info=True)

        products = list(by_wc.values())
        products = filter_by_model(products, match_brand, model_name, model_wc_id)
        try:
            products = merge_gap_products(
                products,
                model=model_name,
                model_wc_id=model_wc_id,
                brand=match_brand or brand,
            )
        except Exception:
            logger.debug("gap merge via PT store failed", exc_info=True)
        return sort_products(
            products,
            model=model_name,
            model_wc_id=model_wc_id,
        )

    def filter_products(
        self,
        *,
        q: Optional[str] = None,
        category: Optional[str] = None,
        brand: Optional[str] = None,
        subcategory: Optional[str] = None,
        model: Optional[str] = None,
        model_wc_id: Optional[int] = None,
        leaf_category: Optional[str] = None,
        category_group: Optional[str] = None,
        best_seller: Optional[bool] = None,
        new_arrival: Optional[bool] = None,
        in_stock: Optional[bool] = None,
        limit: int = 50,
        offset: int = 0,
        user: Optional[dict] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        sort: str = "date_desc",
        preview: bool = False,
        collapse_colors: bool = True,
        # PT parity: published Woo products stay visible on EU/app even without
        # a real photo or a non-zero price. Callers may still pass True.
        require_image: bool = False,
        **_extra: Any,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        lim, off = clamp_page(limit, offset, model_query=model_wc_id is not None or bool(model))

        # Model pages: collect full set, parts first then accessories, then paginate.
        if model_wc_id is not None or model:
            products = self._cached_model_products(
                brand=brand,
                model=model,
                model_wc_id=model_wc_id,
                in_stock=in_stock,
            )
            # PT model categories include SKUs that only have Woo placeholders
            # (e.g. IPHONE 17E BACK COVER+FRAME *). Hiding them on EU made the
            # model page look incomplete vs samphone.pt — keep full membership.
            if best_seller is not None:
                products = [p for p in products if bool(p.get("best_seller")) == best_seller]
            total = len(products)
            page = products[off : off + lim]
            page_items = self._prepare(page, user)
            if preview:
                page_items = [_preview_product(p) for p in page_items]
            logger.info(
                "Catalog MySQL model ms=%s items=%s/%s brand=%r model=%r wc=%s parts_first=1",
                int((time.perf_counter() - started) * 1000),
                len(page_items),
                total,
                brand,
                model,
                model_wc_id,
            )
            return product_page(
                page_items,
                total,
                limit=lim,
                offset=off,
                model_query=True,
            )

        from category_groups import (
            SMARTPHONE_WC_SEARCH_ANY,
            filter_by_group,
            filter_by_leaf,
            group_wc_search_term,
            group_wc_search_terms,
            is_smartphone_product,
            leaf_wc_search_term,
            leaf_wc_search_terms,
        )
        from catalog_sort import is_accessories_list_context

        category_name = None
        category_slug = None
        search = (q or "").strip() or None
        search_any: list[str] | None = None
        smartphones_tab = (category or "").strip().lower() == "smartphones"

        if leaf_category:
            any_terms = leaf_wc_search_terms(leaf_category)
            if any_terms and len(any_terms) > 1:
                search_any = any_terms
                # Keep explicit user search as an AND constraint when present.
                search = (q or "").strip() or None
            else:
                hint = leaf_wc_search_term(leaf_category) or leaf_category
                search = search or hint
        elif category_group:
            any_terms = group_wc_search_terms(category_group)
            if any_terms and len(any_terms) > 1:
                search_any = any_terms
                search = (q or "").strip() or None
            else:
                hint = group_wc_search_term(category_group) or category_group
                search = search or hint
        elif smartphones_tab:
            # Do not rely on WooCommerce category name "Smartphones" (often SMARTPHONES /
            # brand leaves). Scan titles then keep complete devices only.
            search_any = list(SMARTPHONE_WC_SEARCH_ANY)
            search = (q or "").strip() or None
        elif category:
            category_name = category

        if best_seller:
            sort = "sales_desc"
        elif new_arrival:
            sort = "date_desc"
        elif smartphones_tab:
            # Phones tab: costly → cheaper.
            sort = "price_desc"
        elif is_accessories_list_context(
            category=category,
            category_group=category_group,
            leaf_category=leaf_category,
        ):
            # All accessory category/group/leaf pages: cheapest → costliest.
            sort = "price_asc"

        needs_post = bool(leaf_category or category_group or subcategory or brand or smartphones_tab)
        # Text search: Amazon/Flipkart-style weighted multi-field LIKE scoring.
        use_weighted = bool((q or "").strip()) and not (model_wc_id is not None or model)
        search_q = (q or "").strip()

        if use_weighted:
            needs_post = bool(leaf_category or category_group or subcategory or smartphones_tab)

        if needs_post and not use_weighted:
            # Charger/cable leaves need a wide candidate pool before title post-filter.
            fetch_limit = max(lim * 20, 800) if search_any else max(lim * 10, 250)
            fetch_offset = 0
        elif use_weighted and needs_post:
            fetch_limit = max(lim * 10, 400)
            fetch_offset = 0
        elif use_weighted:
            fetch_limit = lim
            fetch_offset = off
        else:
            fetch_limit = lim
            fetch_offset = off

        extra_keywords: list[str] = []
        if brand and use_weighted:
            extra_keywords.append(brand)
        if category and use_weighted and not smartphones_tab:
            extra_keywords.append(category)
        if subcategory and use_weighted:
            extra_keywords.append(subcategory)
        if leaf_category and use_weighted:
            extra_keywords.append(leaf_category)
        if use_weighted:
            # LLM / voice filters passed through **_extra
            for key in ("product", "color", "storage", "ram", "material", "size"):
                val = _extra.get(key)
                if val:
                    extra_keywords.append(str(val))
            try:
                from catalog_vocab import extra_keywords_for_query

                extra_keywords.extend(extra_keywords_for_query(search_q)[:12])
            except Exception:
                pass

        from search_cache import lookup_public_search, remember_public

        _public_search_key = None
        if use_weighted and search_q and not preview:
            _public_search_key, _cached_search = lookup_public_search(
                "website",
                user,
                {
                    "q": search_q,
                    "brand": brand,
                    "category": category,
                    "subcategory": subcategory,
                    "leaf_category": leaf_category,
                    "category_group": category_group,
                    "best_seller": best_seller,
                    "new_arrival": new_arrival,
                    "in_stock": in_stock,
                    "min_price": min_price,
                    "max_price": max_price,
                    "sort": sort,
                    "limit": lim,
                    "offset": off,
                    "collapse_colors": collapse_colors,
                    "require_image": require_image,
                    "currency": _extra.get("currency"),
                    "product": _extra.get("product"),
                    "color": _extra.get("color"),
                    "storage": _extra.get("storage"),
                    "ram": _extra.get("ram"),
                    "material": _extra.get("material"),
                    "size": _extra.get("size"),
                },
            )
            if _cached_search is not None:
                return _cached_search

        if use_weighted:
            total, rows = self.repo.weighted_search_page(
                q=search_q,
                extra_keywords=extra_keywords or None,
                min_price=min_price,
                max_price=max_price,
                in_stock=in_stock,
                limit=fetch_limit,
                offset=fetch_offset,
                include_description=False,
                fuzzy=True,
            )
        else:
            total, rows = self.repo.search_page(
                q=search,
                q_any=search_any,
                category_slug=category_slug,
                category_name=category_name,
                brand=None,
                min_price=min_price,
                max_price=max_price,
                in_stock=in_stock,
                sort=sort,
                limit=fetch_limit,
                offset=fetch_offset,
                include_description=False,
            )
        _, model_ids = self._load_models()
        products = self._hydrate_docs(rows, model_ids)
        if require_image:
            before_images = len(products)
            products = [p for p in products if product_has_real_image(p)]
            dropped = before_images - len(products)
            if dropped and not needs_post:
                total = max(int(total) - dropped, len(products))

        # Hard filter: query generation (e.g. iPhone 16) must appear in the title.
        if use_weighted and search_q:
            try:
                from weighted_search import build_search_terms, title_has_required_generations

                req = build_search_terms(search_q).get("required_tokens") or []
                if req:
                    before = len(products)
                    products = [
                        p
                        for p in products
                        if title_has_required_generations(str(p.get("title") or ""), req)
                    ]
                    if len(products) != before and not needs_post:
                        total = max(total - (before - len(products)), len(products))
            except Exception:
                pass

        from product_variants import collapse_color_variant_products

        before_collapse = len(products)
        if collapse_colors:
            products = collapse_color_variant_products(products)
        if len(products) != before_collapse and (needs_post or use_weighted):
            # Counts shrink when color SKUs merge into one parent card.
            if needs_post:
                total = len(products) if not use_weighted else max(int(total) - (before_collapse - len(products)), len(products))
            elif not needs_post:
                total = max(int(total) - (before_collapse - len(products)), len(products))

        if needs_post or (use_weighted and brand):
            if leaf_category:
                products = filter_by_leaf(products, leaf_category)
            if category_group:
                products = filter_by_group(products, category_group)
            if smartphones_tab:
                products = [p for p in products if is_smartphone_product(p)]
            # Soft brand filter when searching: prefer matches, do not require exact '='.
            if brand and not use_weighted:
                bl = brand.strip().lower()
                products = [p for p in products if (p.get("brand") or "").strip().lower() == bl]
            elif brand and use_weighted:
                bl = brand.strip().lower()
                preferred = [p for p in products if (p.get("brand") or "").strip().lower() == bl]
                others = [p for p in products if (p.get("brand") or "").strip().lower() != bl]
                if preferred:
                    products = preferred + others
            if subcategory and not use_weighted:
                sl = subcategory.strip().lower()
                products = [p for p in products if (p.get("subcategory") or "").strip().lower() == sl]
            if best_seller is not None:
                products = [p for p in products if bool(p.get("best_seller")) == best_seller]
            if new_arrival is not None:
                products = [p for p in products if bool(p.get("new_arrival")) == new_arrival]
            if needs_post:
                if not use_weighted:
                    products = sort_products(
                        products,
                        category=category,
                        category_group=category_group,
                        leaf_category=leaf_category,
                    )
                total = len(products)
                products = products[off : off + lim]
            else:
                # Weighted + soft brand: keep SQL relevance total; only reorder this page.
                products = products[:lim]
        else:
            # Promo home sections: SQL already sorted (sales_desc / date_desc).
            # Keep that order — do not re-sort by price or shrink the short page.
            if use_weighted:
                # Preserve relevance ranking from weighted_search_page.
                pass
            elif best_seller or new_arrival:
                pass
            elif sort in {"title_asc", "title_desc", "price_asc", "price_desc", "sales_desc", "date_asc", "date_desc", "id_desc"}:
                # Explicit SQL sort (e.g. admin stock A→Z) — do not re-rank in Python.
                if best_seller is not None:
                    products = [p for p in products if bool(p.get("best_seller")) == best_seller]
                if new_arrival is not None:
                    products = [p for p in products if bool(p.get("new_arrival")) == new_arrival]
            else:
                if best_seller is not None:
                    products = [p for p in products if bool(p.get("best_seller")) == best_seller]
                if new_arrival is not None:
                    products = [p for p in products if bool(p.get("new_arrival")) == new_arrival]
                products = sort_products(
                    products,
                    category=category,
                    category_group=category_group,
                    leaf_category=leaf_category,
                )

        page_items = self._prepare(products[:lim], user)
        if preview:
            page_items = [_preview_product(p) for p in page_items]
        logger.info(
            "Catalog MySQL filter ms=%s items=%s/%s q=%r brand=%r leaf=%r group=%r sort=%s",
            int((time.perf_counter() - started) * 1000),
            len(page_items),
            total,
            q,
            brand,
            leaf_category,
            category_group,
            sort,
        )
        page = product_page(page_items, total, limit=lim, offset=off, model_query=False)
        if _public_search_key:
            remember_public(_public_search_key, page)
        return page

    def _expand_pdp_color_variants(self, doc: dict, model_ids: dict[int, dict]) -> dict:
        """Attach sibling cover photos so PDP color dots can switch the main image."""
        from product_variants import is_color_cover_product, merge_sibling_color_variants, split_title_color

        if not doc:
            return doc
        variants = list(doc.get("color_variants") or [])
        if variants and all(v.get("image") for v in variants):
            return doc
        if not variants and not is_color_cover_product(doc):
            return doc
        title = str(doc.get("title") or "")
        base, _color = split_title_color(title)
        query = (base or title).strip()
        if len(query) < 8:
            return doc
        try:
            _total, rows = self.repo.search_page(
                q=query,
                limit=80,
                offset=0,
                include_description=False,
            )
        except Exception:
            logger.debug("PDP color expand search failed for %s", query, exc_info=True)
            return doc
        siblings = self._hydrate_docs(rows, model_ids)
        return merge_sibling_color_variants(doc, siblings)

    def get_product_by_uuid(self, product_id: str, enrich: bool = True, user: Optional[dict] = None) -> Optional[dict]:
        wc_id = None
        raw = str(product_id or "").strip()
        if raw.isdigit():
            wc_id = int(raw)
        elif raw.startswith("wc-") and raw[3:].isdigit():
            wc_id = int(raw[3:])
        else:
            try:
                wc_id = self.repo.wc_id_for_uuid(raw)
            except Exception:
                wc_id = None
        if wc_id is None:
            return None
        row = self.repo.get_product(wc_id, include_description=True)
        if not row:
            return None
        preferred_variant = None
        try:
            resolved, color = self.repo.resolve_orphan_color_parent(row, include_description=True)
            if resolved is not None:
                row = resolved
                preferred_variant = color
        except Exception:
            preferred_variant = None
        _, model_ids = self._load_models()
        doc = self._row_to_product(row, model_ids, include_description=True)
        if not doc:
            return None
        if preferred_variant:
            doc["preferred_variant"] = preferred_variant
        doc = self._expand_pdp_color_variants(doc, model_ids)
        if enrich:
            return self._prepare([doc], user)[0]
        return doc

    def get_product_by_slug(self, slug: str, user: Optional[dict] = None) -> Optional[dict]:
        row = self.repo.get_product_by_slug(slug, include_description=True)
        if not row:
            return None
        _, model_ids = self._load_models()
        doc = self._row_to_product(row, model_ids, include_description=True)
        if not doc:
            return None
        doc = self._expand_pdp_color_variants(doc, model_ids)
        return self._prepare([doc], user)[0]

    def list_categories(self) -> list[dict]:
        return self.repo.list_categories()

    def list_brands(self) -> list[dict]:
        return self.repo.list_brands_from_titles()

    def list_banners(self, *, limit: int = 8) -> list[dict]:
        return self.repo.list_home_banners(limit=limit)

    def related_products(self, product_id: str, *, limit: int = 12, user: Optional[dict] = None) -> list[dict]:
        doc = self.get_product_by_uuid(product_id, enrich=False)
        if not doc or not doc.get("wc_id"):
            return []
        ids = self.repo.related_product_ids(int(doc["wc_id"]), limit=limit)
        _, model_ids = self._load_models()
        rows = self.repo.get_products_by_ids(ids)
        products = [self._row_to_product(r, model_ids) for r in rows]
        products = [p for p in products if p]
        return self._prepare(products, user)

    def featured_products(self, *, limit: int = 50, user: Optional[dict] = None) -> dict[str, Any]:
        return self.filter_products(best_seller=True, limit=limit, offset=0, user=user, sort="sales_desc")

    def new_arrivals(self, *, limit: int = 200, user: Optional[dict] = None) -> dict[str, Any]:
        """New Arrival rail: newest non-parts auto; parts only when admin flags New."""
        from new_arrival_rules import (
            NEW_ARRIVAL_CAP,
            product_is_part,
            select_new_arrivals,
        )

        cap = max(1, min(int(limit or NEW_ARRIVAL_CAP), NEW_ARRIVAL_CAP))
        auto: list[dict] = []
        offset = 0
        # Page past unflagged parts so the rail can fill with accessories/tools/cards.
        while len(auto) < cap and offset < 4000:
            page = self.filter_products(
                limit=200,
                offset=offset,
                user=user,
                sort="date_desc",
                collapse_colors=False,
            )
            items = list(page.get("items") or [])
            if not items:
                break
            for product in items:
                if product_is_part(product):
                    continue
                auto.append(product)
                if len(auto) >= cap:
                    break
            if not page.get("has_more"):
                break
            offset += 200

        flagged_parts: list[dict] = []
        try:
            from app_db import get_app_db

            flagged_ids = get_app_db().list_new_arrival_product_ids(limit=2000)
        except Exception:
            logger.debug("Could not list admin new-arrival flags", exc_info=True)
            flagged_ids = []
        seen_flagged = {
            str(p.get("id") or "") for p in flagged_parts
        } | {str(p.get("wc_id") or "") for p in flagged_parts}
        for pid in flagged_ids:
            key = str(pid or "").strip()
            if not key or key in seen_flagged:
                continue
            doc = self.get_product_by_uuid(key, enrich=True, user=user)
            if not doc or not product_is_part(doc):
                continue
            flagged_parts.append(doc)
            seen_flagged.add(key)
            seen_flagged.add(str(doc.get("id") or ""))
            seen_flagged.add(str(doc.get("wc_id") or ""))

        items = select_new_arrivals(
            newest_non_parts=auto,
            flagged_parts=flagged_parts,
            cap=cap,
        )
        return product_page(items, len(items), limit=cap, offset=0, model_query=False)

    def home_rails(
        self,
        *,
        part: str = "all",
        limit: int = 8,
        user: Optional[dict] = None,
    ) -> dict[str, Any]:
        """One payload for Home: best sellers, new arrivals, and category rows."""
        part_key = (part or "all").strip().lower()
        if part_key not in {"all", "priority", "sections"}:
            part_key = "all"
        lim = max(1, min(int(limit or 8), 24))

        def _items(**kwargs: Any) -> list[dict]:
            page = self.filter_products(
                preview=True,
                user=user,
                limit=lim,
                offset=0,
                **kwargs,
            )
            return list(page.get("items") or [])

        payload: dict[str, Any] = {
            "part": part_key,
            "limit": lim,
            "best": [],
            "fresh": [],
            "sections": [],
        }
        if part_key in {"all", "priority"}:
            payload["best"] = _items(best_seller=True, sort="sales_desc")
            fresh_page = self.new_arrivals(limit=lim, user=user)
            payload["fresh"] = list(fresh_page.get("items") or [])[:lim]
        if part_key in {"all", "sections"}:
            sections: list[dict[str, Any]] = []
            for key, title, group, query in HOME_RAIL_SECTIONS:
                sections.append(
                    {
                        "key": key,
                        "title": title,
                        "category_group": group,
                        "items": _items(**query),
                    }
                )
            payload["sections"] = sections
        return payload

    def stamp_admin_prices(self, p: dict) -> dict:
        """Admin UI: show samphone_b2c_pricing business_price + public/b2c_price."""
        from wholesale import apply_admin_display_prices

        return apply_admin_display_prices(p)

    def get_admin_product(self, product_id: str) -> Optional[dict]:
        doc = self.get_product_by_uuid(
            product_id,
            enrich=True,
            user={"role": "admin", "accountType": "b2b", "isWholesale": True, "wholesaleStatus": "approved"},
        )
        if not doc:
            return None
        return self.stamp_admin_prices(doc)

    def list_admin_products(
        self, q: Optional[str] = None, limit: int = 50, offset: int = 0, sort: str = "date_desc", **_kwargs
    ) -> dict[str, Any]:
        result = self.filter_products(
            q=q,
            limit=limit,
            offset=offset,
            sort=sort or "date_desc",
            collapse_colors=False,
            require_image=False,
            user={"role": "admin", "accountType": "b2b", "isWholesale": True, "wholesaleStatus": "approved"},
        )
        # Admin UI must show real DB quantities — never the shop-side 9999 unmanaged cap.
        # Also guarantee both business + public prices for the Public/Business toggle.
        for p in result.get("items") or []:
            managed = bool(p.get("manage_stock") or p.get("stock_tracked"))
            try:
                qty = int(float(p.get("stock_quantity") or 0))
            except (TypeError, ValueError):
                qty = 0
            if managed:
                p["stock_tracked"] = True
                p["manage_stock"] = True
                p["stock_quantity"] = max(0, qty if qty < UNMANAGED_IN_STOCK_QTY else 0)
                p["in_stock"] = p["stock_quantity"] > 0
            elif qty >= UNMANAGED_IN_STOCK_QTY:
                # Untracked WooCommerce stock (manage_stock=no). Don't fake "0" in the editor.
                p["stock_quantity"] = None
                p["stock_tracked"] = False
            else:
                p["stock_tracked"] = True
                p["stock_quantity"] = qty

            stamp = getattr(self, "stamp_admin_prices", None)
            if callable(stamp):
                stamp(p)
        return result

    def _map_wc_order_status(self, status: str) -> str:
        s = (status or "").replace("wc-", "").strip().lower()
        mapping = {
            "pending": "order_placed",
            "processing": "processing",
            "on-hold": "processing",
            "completed": "delivered",
            "cancelled": "order_placed",
            "refunded": "order_placed",
            "failed": "order_placed",
            "checkout-draft": "order_placed",
        }
        return mapping.get(s, "order_placed")

    def _guid_urls_for_attachment_ids(self, cur, attachment_ids: list[int]) -> dict[int, str]:
        uniq = [i for i in dict.fromkeys(int(x) for x in attachment_ids if int(x) > 0)]
        if not uniq:
            return {}
        ph = ",".join(["%s"] * len(uniq))
        cur.execute(
            f"SELECT ID, guid FROM `{self.db.t('posts')}` WHERE ID IN ({ph})",
            tuple(uniq),
        )
        out: dict[int, str] = {}
        for row in cur.fetchall() or []:
            url = self.repo._normalize_url(row.get("guid") or "")
            if url:
                out[int(row["ID"])] = url
        return out

    def _images_for_order_lines(
        self,
        cur,
        *,
        product_ids: list[int],
        variation_ids: list[int],
        titles: list[str],
    ) -> tuple[dict[int, str], dict[str, str]]:
        """
        Resolve catalog images for WooCommerce order lines.
        Prefer variation thumbnail, then product thumbnail / admin override,
        then match by product name.
        """
        by_id: dict[int, str] = {}
        by_title: dict[str, str] = {}
        lookup_ids = [i for i in dict.fromkeys([*variation_ids, *product_ids]) if i > 0]

        if lookup_ids:
            ph = ",".join(["%s"] * len(lookup_ids))
            cur.execute(
                f"""
                SELECT post_id, meta_value
                FROM `{self.db.t('postmeta')}`
                WHERE meta_key = '_thumbnail_id'
                  AND post_id IN ({ph})
                """,
                tuple(lookup_ids),
            )
            thumb_of: dict[int, int] = {}
            for row in cur.fetchall() or []:
                raw = str(row.get("meta_value") or "").strip()
                if raw.isdigit() and int(raw) > 0:
                    thumb_of[int(row["post_id"])] = int(raw)
            urls = self._guid_urls_for_attachment_ids(cur, list(thumb_of.values()))
            for pid, tid in thumb_of.items():
                url = urls.get(tid) or ""
                if url:
                    by_id[pid] = url

            try:
                cur.execute(
                    f"""
                    SELECT product_id, image_url
                    FROM samphone_b2c_pricing
                    WHERE product_id IN ({ph})
                      AND image_url IS NOT NULL AND image_url != ''
                    """,
                    tuple(lookup_ids),
                )
                for row in cur.fetchall() or []:
                    url = self.repo._normalize_url(row.get("image_url") or "")
                    pid = int(row["product_id"])
                    if url:
                        by_id[pid] = url
            except Exception:
                logger.debug("samphone_b2c_pricing image overlay skipped", exc_info=True)

        needles = []
        seen_titles: set[str] = set()
        for title in titles:
            key = (title or "").strip()
            if not key:
                continue
            low = key.lower()
            if low in seen_titles:
                continue
            seen_titles.add(low)
            needles.append(key)
            if " - " in key:
                base = key.split(" - ", 1)[0].strip()
                if base and base.lower() not in seen_titles:
                    seen_titles.add(base.lower())
                    needles.append(base)
        if needles:
            ph = ",".join(["%s"] * len(needles))
            cur.execute(
                f"""
                SELECT p.ID, p.post_title, pm.meta_value AS thumbnail_id
                FROM `{self.db.t('posts')}` p
                LEFT JOIN `{self.db.t('postmeta')}` pm
                  ON pm.post_id = p.ID AND pm.meta_key = '_thumbnail_id'
                WHERE p.post_type IN ('product', 'product_variation')
                  AND p.post_status IN ('publish', 'private', 'draft')
                  AND p.post_title IN ({ph})
                """,
                tuple(needles),
            )
            title_rows = cur.fetchall() or []
            t_ids = [
                int(str(row.get("thumbnail_id") or "").strip())
                for row in title_rows
                if str(row.get("thumbnail_id") or "").strip().isdigit()
                and int(str(row.get("thumbnail_id") or "").strip()) > 0
            ]
            urls = self._guid_urls_for_attachment_ids(cur, t_ids)
            for row in title_rows:
                title_l = (row.get("post_title") or "").strip().lower()
                raw = str(row.get("thumbnail_id") or "").strip()
                url = urls.get(int(raw)) if raw.isdigit() else ""
                if url and title_l and title_l not in by_title:
                    by_title[title_l] = url
                pid = int(row["ID"])
                if url and pid not in by_id:
                    by_id[pid] = url

        return by_id, by_title

    def _woocommerce_orders_connection(self):
        """Prefer live WooCommerce so Admin Orders is not stuck on a stale clone."""
        from contextlib import contextmanager

        @contextmanager
        def _cm():
            live_conn = None
            try:
                from live_mysql import connect_live, live_configured

                if live_configured():
                    live_conn = connect_live(read_only=True)
            except Exception:
                logger.warning("Live website orders unavailable — using catalog clone", exc_info=True)
                live_conn = None
            if live_conn is not None:
                try:
                    yield live_conn
                finally:
                    live_conn.close()
                return
            with self.db.connect() as conn:
                yield conn

        return _cm()

    def list_woocommerce_orders(self, limit: int = 200) -> list[dict]:
        """List WooCommerce HPOS orders from the live shop (fallback: catalog clone)."""
        orders_t = self.db.t("wc_orders")
        addr_t = self.db.t("wc_order_addresses")
        items_t = self.db.t("woocommerce_order_items")
        meta_t = self.db.t("woocommerce_order_itemmeta")
        out: list[dict] = []
        with self._woocommerce_orders_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT o.id, o.status, o.currency, o.total_amount, o.customer_id,
                           o.billing_email, o.date_created_gmt, o.payment_method,
                           o.payment_method_title, o.transaction_id
                    FROM `{orders_t}` o
                    WHERE o.type = 'shop_order'
                      AND o.status NOT IN ('trash', 'auto-draft')
                    ORDER BY o.date_created_gmt DESC
                    LIMIT %s
                    """,
                    (int(limit),),
                )
                rows = cur.fetchall() or []
                if not rows:
                    return []
                order_ids = [int(r["id"]) for r in rows]
                placeholders = ",".join(["%s"] * len(order_ids))

                cur.execute(
                    f"""
                    SELECT order_id, address_type, first_name, last_name, company,
                           address_1, address_2, city, state, postcode, country, email, phone
                    FROM `{addr_t}`
                    WHERE order_id IN ({placeholders})
                    """,
                    tuple(order_ids),
                )
                addr_by_order: dict[int, dict] = {}
                for a in cur.fetchall() or []:
                    oid = int(a["order_id"])
                    bucket = addr_by_order.setdefault(oid, {})
                    bucket[a.get("address_type") or "billing"] = a

                cur.execute(
                    f"""
                    SELECT order_item_id, order_item_name, order_id
                    FROM `{items_t}`
                    WHERE order_id IN ({placeholders}) AND order_item_type = 'line_item'
                    """,
                    tuple(order_ids),
                )
                item_rows = cur.fetchall() or []
                item_ids = [int(i["order_item_id"]) for i in item_rows]
                meta_by_item: dict[int, dict] = {}
                if item_ids:
                    iph = ",".join(["%s"] * len(item_ids))
                    cur.execute(
                        f"""
                        SELECT order_item_id, meta_key, meta_value
                        FROM `{meta_t}`
                        WHERE order_item_id IN ({iph})
                          AND meta_key IN ('_qty', '_line_total', '_product_id', '_variation_id')
                        """,
                        tuple(item_ids),
                    )
                    for m in cur.fetchall() or []:
                        mid = int(m["order_item_id"])
                        meta_by_item.setdefault(mid, {})[m["meta_key"]] = m["meta_value"]

                items_by_order: dict[int, list] = {}
                product_ids: list[int] = []
                variation_ids: list[int] = []
                titles: list[str] = []
                pending_lines: list[tuple[int, dict]] = []
                for it in item_rows:
                    oid = int(it["order_id"])
                    mid = int(it["order_item_id"])
                    meta = meta_by_item.get(mid, {})
                    try:
                        qty = int(float(meta.get("_qty") or 1))
                    except (TypeError, ValueError):
                        qty = 1
                    try:
                        line_total = float(meta.get("_line_total") or 0)
                    except (TypeError, ValueError):
                        line_total = 0.0
                    unit = round(line_total / qty, 2) if qty else line_total
                    try:
                        pid = int(float(meta.get("_product_id") or 0))
                    except (TypeError, ValueError):
                        pid = 0
                    try:
                        vid = int(float(meta.get("_variation_id") or 0))
                    except (TypeError, ValueError):
                        vid = 0
                    title = it.get("order_item_name") or "Item"
                    if pid:
                        product_ids.append(pid)
                    if vid:
                        variation_ids.append(vid)
                    titles.append(title)
                    pending_lines.append(
                        (
                            oid,
                            {
                                "product_id": str(pid or ""),
                                "variation_id": str(vid or ""),
                                "title": title,
                                "quantity": qty,
                                "price": unit,
                                "image": "",
                                "_pid": pid,
                                "_vid": vid,
                            },
                        )
                    )

                by_id, by_title = self._images_for_order_lines(
                    cur,
                    product_ids=product_ids,
                    variation_ids=variation_ids,
                    titles=titles,
                )
                for oid, line in pending_lines:
                    pid = int(line.pop("_pid") or 0)
                    vid = int(line.pop("_vid") or 0)
                    title_l = (line.get("title") or "").strip().lower()
                    base_l = title_l.split(" - ", 1)[0].strip() if " - " in title_l else title_l
                    image = (
                        (vid and by_id.get(vid))
                        or (pid and by_id.get(pid))
                        or by_title.get(title_l)
                        or by_title.get(base_l)
                        or ""
                    )
                    line["image"] = image
                    items_by_order.setdefault(oid, []).append(line)

                for r in rows:
                    oid = int(r["id"])
                    addrs = addr_by_order.get(oid, {})
                    bill = addrs.get("billing") or addrs.get("shipping") or {}
                    ship = addrs.get("shipping") or bill
                    name = f"{(bill.get('first_name') or '').strip()} {(bill.get('last_name') or '').strip()}".strip()
                    email = (r.get("billing_email") or bill.get("email") or "").strip()
                    created = r.get("date_created_gmt")
                    created_iso = created.isoformat() + "Z" if hasattr(created, "isoformat") else str(created or "")
                    try:
                        total = float(r.get("total_amount") or 0)
                    except (TypeError, ValueError):
                        total = 0.0
                    status_raw = str(r.get("status") or "")
                    pay = str(r.get("payment_method") or "delivery")
                    if pay in {"cod", "bacs", ""}:
                        pay = "delivery"
                    items = items_by_order.get(oid, [])
                    out.append(
                        {
                            "id": f"wc-{oid}",
                            "wc_order_id": oid,
                            "order_number": f"#{oid}",
                            "user_id": str(r.get("customer_id") or ""),
                            "customer_email": email,
                            "customer_name": name or email or "Customer",
                            "items": items,
                            "subtotal": round(total, 2),
                            "full_name": name,
                            "phone": (bill.get("phone") or "") or "",
                            "address": (ship.get("address_1") or bill.get("address_1") or "") or "",
                            "city": (ship.get("city") or bill.get("city") or "") or "",
                            "postal_code": (ship.get("postcode") or bill.get("postcode") or "") or "",
                            "payment_method": pay,
                            "payment_method_title": r.get("payment_method_title") or "",
                            "status": self._map_wc_order_status(status_raw),
                            "wc_status": status_raw.replace("wc-", ""),
                            "source": "woocommerce",
                            "created_at": created_iso,
                            "currency": r.get("currency") or "EUR",
                        }
                    )
        return out

    def get_woocommerce_order(self, order_id: str) -> Optional[dict]:
        raw = str(order_id or "").strip()
        if raw.startswith("wc-"):
            raw = raw[3:]
        try:
            oid = int(raw)
        except (TypeError, ValueError):
            return None
        # Prefer direct lookup so older/newer orders outside a small LIMIT still resolve.
        for row in self.list_woocommerce_orders(limit=5000):
            if int(row.get("wc_order_id") or 0) == oid:
                return row
        return None

    def _collapse_stock_meta(self, cur, wc_id: int) -> None:
        meta_t = self.db.t("postmeta")
        for key in ("_stock", "_stock_status", "_manage_stock"):
            cur.execute(
                f"""
                SELECT meta_id FROM `{meta_t}`
                WHERE post_id=%s AND meta_key=%s
                ORDER BY meta_id ASC
                """,
                (wc_id, key),
            )
            ids = [int(r["meta_id"]) for r in (cur.fetchall() or [])]
            if len(ids) > 1:
                placeholders = ",".join(["%s"] * (len(ids) - 1))
                cur.execute(
                    f"DELETE FROM `{meta_t}` WHERE meta_id IN ({placeholders})",
                    ids[1:],
                )

    def set_product_unmanaged_in_stock(self, product_id: str, *, push_live: bool = True) -> Optional[dict]:
        """Mark product in stock without a fixed qty so customers can order freely."""
        doc = self.get_product_by_uuid(product_id, enrich=False)
        if not doc:
            return None
        wc_id = int(doc["wc_id"])
        with self.db.connect() as conn:
            with conn.cursor() as cur:
                self._collapse_stock_meta(cur, wc_id)
                self.repo._set_postmeta(cur, wc_id, "_manage_stock", "no")
                self.repo._set_postmeta(cur, wc_id, "_stock_status", "instock")
                self.repo._set_postmeta(cur, wc_id, "_stock", "")
        if push_live:
            try:
                from live_mysql import push_availability_to_site

                live = push_availability_to_site(wc_id, in_stock=True, manage_stock=False)
                if not live.get("ok") and not live.get("skipped"):
                    logger.warning("Live WooCommerce availability push incomplete for wc_id=%s: %s", wc_id, live)
            except Exception:
                logger.exception("Live WooCommerce availability push failed for wc_id=%s", wc_id)
        return self.get_product_by_uuid(
            product_id,
            enrich=True,
            user={
                "role": "admin",
                "accountType": "b2b",
                "isWholesale": True,
                "wholesaleStatus": "approved",
            },
        )

    def update_product_stock(self, product_id: str, stock_quantity: int, *, push_live: bool = True) -> Optional[dict]:
        doc = self.get_product_by_uuid(product_id, enrich=False)
        if not doc:
            return None
        wc_id = int(doc["wc_id"])
        qty = max(0, int(stock_quantity))
        status = "instock" if qty > 0 else "outofstock"
        with self.db.connect() as conn:
            with conn.cursor() as cur:
                self._collapse_stock_meta(cur, wc_id)
                self.repo._set_postmeta(cur, wc_id, "_stock", str(qty))
                self.repo._set_postmeta(cur, wc_id, "_stock_status", status)
                self.repo._set_postmeta(cur, wc_id, "_manage_stock", "yes")
        if push_live:
            try:
                from live_mysql import push_stock_to_site

                live = push_stock_to_site(wc_id, qty)
                if not live.get("ok") and not live.get("skipped"):
                    logger.warning("Live WooCommerce stock push incomplete for wc_id=%s: %s", wc_id, live)
            except Exception:
                logger.exception("Live WooCommerce stock push failed for wc_id=%s", wc_id)
        return self.get_product_by_uuid(
            product_id,
            enrich=True,
            user={
                "role": "admin",
                "accountType": "b2b",
                "isWholesale": True,
                "wholesaleStatus": "approved",
            },
        )

    def update_product_admin(
        self,
        product_id: str,
        *,
        stock_quantity: int | None = None,
        in_stock: bool | None = None,
        regular_price: float | None = None,
        sale_price: float | None = None,
        clear_sale: bool = False,
        b2c_price: float | None = None,
        clear_b2c: bool = False,
        compare_at_price: float | None = None,
        image_url: str | None = None,
        clear_image: bool = False,
        taxonomy_top: str | None = None,
        taxonomy_sub: str | None = None,
        new_arrival: bool | None = None,
        name: str | None = None,
        description: str | None = None,
        short_description: str | None = None,
    ) -> Optional[dict]:
        """Admin edits: stock, WC prices, public override/sale, image, title, description."""
        doc = self.get_product_by_uuid(product_id, enrich=False)
        if not doc:
            return None
        wc_id = int(doc["wc_id"])

        current_qty = 0
        try:
            current_qty = int(float(doc.get("stock_quantity") or 0))
        except (TypeError, ValueError):
            current_qty = 0
        if current_qty >= UNMANAGED_IN_STOCK_QTY:
            current_qty = 0

        if in_stock is False:
            self.update_product_stock(product_id, 0)
        elif in_stock is True:
            # Exact qty → managed stock. Toggle-only / no qty → unmanaged so
            # shoppers can order freely (not capped at a fake "1").
            if stock_quantity is not None and int(stock_quantity) > 0:
                self.update_product_stock(product_id, int(stock_quantity))
            elif current_qty > 1:
                self.update_product_stock(product_id, current_qty)
            else:
                self.set_product_unmanaged_in_stock(product_id)
        elif stock_quantity is not None:
            self.update_product_stock(product_id, int(stock_quantity))

        price_touch = regular_price is not None or sale_price is not None or clear_sale
        if price_touch:
            self.repo.update_wc_prices(
                wc_id,
                regular_price=regular_price,
                sale_price=sale_price,
                clear_sale=clear_sale,
            )
            if regular_price is not None:
                self.repo.upsert_b2c_price(wc_id, business_price=float(regular_price))
            # Mirror business / sale price onto the live WooCommerce site.
            # Sync from live is SELECT-only; this is the only live write path (price meta / REST).
            try:
                from live_mysql import push_business_price_to_site

                live_result = push_business_price_to_site(
                    wc_id,
                    regular_price=regular_price,
                    sale_price=sale_price,
                    clear_sale=clear_sale,
                )
                if not live_result.get("ok"):
                    logger.warning(
                        "Live WooCommerce price push incomplete for wc_id=%s: %s",
                        wc_id,
                        live_result,
                    )
            except Exception:
                logger.exception("Live WooCommerce price push failed for wc_id=%s", wc_id)

        if clear_b2c:
            self.repo.clear_b2c_override(wc_id)
        elif b2c_price is not None or compare_at_price is not None:
            self.repo.upsert_b2c_price(
                wc_id,
                b2c_price=float(b2c_price) if b2c_price is not None else None,
                public_price=float(b2c_price) if b2c_price is not None else None,
                compare_at_price=float(compare_at_price) if compare_at_price is not None else None,
            )

        if clear_sale:
            self.repo.set_compare_at_price(wc_id, None)

        if clear_image:
            self.repo.set_image_url(wc_id, None)
        elif image_url is not None:
            url = str(image_url).strip()
            self.repo.set_image_url(wc_id, url or None)

        if taxonomy_top and taxonomy_sub:
            self.repo.set_taxonomy(wc_id, taxonomy_top, taxonomy_sub)

        if new_arrival is not None:
            self.repo.set_new_arrival_flag(wc_id, bool(new_arrival))

        content_touch = name is not None or description is not None or short_description is not None
        if content_touch:
            self.repo.update_product_content(
                wc_id,
                title=name,
                description=description,
                short_description=short_description,
            )
            try:
                from live_mysql import push_product_content_to_site

                live_content = push_product_content_to_site(
                    wc_id,
                    name=name,
                    description=description,
                    short_description=short_description,
                )
                if not live_content.get("ok") and not live_content.get("skipped"):
                    logger.warning(
                        "Live WooCommerce content push incomplete for wc_id=%s: %s",
                        wc_id,
                        live_content,
                    )
            except Exception:
                logger.exception("Live WooCommerce content push failed for wc_id=%s", wc_id)

        self.clear_list_cache()

        doc = self.get_product_by_uuid(
            product_id,
            enrich=True,
            user={
                "role": "admin",
                "accountType": "b2b",
                "isWholesale": True,
                "wholesaleStatus": "approved",
            },
        )
        return self.stamp_admin_prices(doc) if doc else None

    def create_product_admin(
        self,
        *,
        name: str,
        sku: str = "",
        regular_price: float | None = None,
        b2c_price: float | None = None,
        image_url: str = "",
        description: str = "",
        stock_quantity: int | None = None,
        taxonomy_top: str | None = None,
        taxonomy_sub: str | None = None,
    ) -> dict:
        from live_mysql import create_via_woocommerce_rest
        from product_taxonomy import assign_taxonomy, validate_taxonomy

        if taxonomy_top and taxonomy_sub:
            validate_taxonomy(taxonomy_top, taxonomy_sub)
        else:
            asg = assign_taxonomy(title=name)
            taxonomy_top, taxonomy_sub = asg["top"], asg["sub"]

        created = create_via_woocommerce_rest(
            name=name,
            sku=sku,
            regular_price=regular_price,
            image_url=image_url,
            description=description,
            stock_quantity=stock_quantity,
        )
        if not created.get("ok"):
            raise RuntimeError(created.get("error") or created.get("reason") or "Could not create product")
        wc_id = int(created.get("wc_id") or 0)
        if wc_id and (b2c_price is not None or regular_price is not None):
            self.repo.upsert_b2c_price(
                wc_id,
                b2c_price=float(b2c_price) if b2c_price is not None else None,
                public_price=float(b2c_price) if b2c_price is not None else None,
                business_price=float(regular_price) if regular_price is not None else None,
            )
        if wc_id and (image_url or "").strip():
            self.repo.set_image_url(wc_id, image_url.strip())
        if wc_id and taxonomy_top and taxonomy_sub:
            self.repo.set_taxonomy(wc_id, taxonomy_top, taxonomy_sub)
        product = created.get("product") or {}
        images = product.get("images") or []
        src = ""
        if isinstance(images, list) and images:
            first = images[0]
            if isinstance(first, dict):
                src = str(first.get("src") or "")
        local = self.get_product_by_uuid(str(wc_id), enrich=True, user={
            "role": "admin",
            "accountType": "b2b",
            "isWholesale": True,
            "wholesaleStatus": "approved",
        }) if wc_id else None
        if local:
            return local
        return {
            "id": str(wc_id),
            "wc_id": wc_id,
            "title": product.get("name") or name,
            "sku": product.get("sku") or sku,
            "image": src or image_url,
            "b2b_price": regular_price,
            "wholesalePrice": regular_price,
            "b2c_price": b2c_price,
            "retailPrice": b2c_price,
            "stock_quantity": stock_quantity,
        }

    def delete_product_admin(self, product_id: str) -> bool:
        from live_mysql import delete_via_woocommerce_rest

        doc = self.get_product_by_uuid(product_id, enrich=False)
        wc_id = int((doc or {}).get("wc_id") or 0)
        if not wc_id:
            try:
                wc_id = int(product_id)
            except (TypeError, ValueError):
                wc_id = 0
        if not wc_id:
            return False
        result = delete_via_woocommerce_rest(wc_id, force=True)
        if not result.get("ok"):
            raise RuntimeError(result.get("error") or result.get("reason") or "Could not delete product")
        return True

    def decrement_stock(self, lines: list[dict], *, push_live: bool = True) -> list[dict]:
        updated = []
        for line in lines:
            pid = line.get("product_id")
            qty = int(line.get("quantity") or 0)
            if qty < 1 or not pid:
                continue
            doc = self.get_product_by_uuid(str(pid), enrich=False)
            if not doc:
                continue
            try:
                current = int(float(doc.get("stock_quantity") or 0))
            except (TypeError, ValueError):
                current = 0
            if current >= UNMANAGED_IN_STOCK_QTY:
                continue
            new_qty = max(0, current - qty)
            u = self.update_product_stock(str(pid), new_qty, push_live=push_live)
            if u:
                updated.append(u)
        return updated

    def decrement_stock_for_wc_order(self, line_items: list[dict]) -> list[dict]:
        """Clone-only decrement after a native samphone.pt WooCommerce order (live WC already reduced)."""
        lines: list[dict] = []
        for li in line_items or []:
            if not isinstance(li, dict):
                continue
            wc_id = int(li.get("product_id") or li.get("variation_id") or 0)
            qty = int(li.get("quantity") or 0)
            if wc_id < 1 or qty < 1:
                continue
            doc = self.get_product_by_uuid(str(wc_id), enrich=False)
            if not doc:
                continue
            lines.append({"product_id": str(doc.get("id") or wc_id), "quantity": qty})
        return self.decrement_stock(lines, push_live=False)

    def _resolve_effect_lines(self, lines: list[dict], *, on_missing: str) -> tuple[list[dict], bool]:
        """Map checkout or Woo lines to managed Woo ids.

        on_missing=hold means a paid app order must not be confirmed if a product
        cannot be resolved. on_missing=skip matches the Woo webhook, which already
        reduced stock on the live store and ignores clone rows it cannot see.
        Unmanaged quantities are not moved.
        """
        resolved: list[dict] = []
        missing = False
        for line in lines or []:
            if not isinstance(line, dict):
                continue
            try:
                qty = int(line.get("quantity") or 0)
            except (TypeError, ValueError):
                continue
            if qty < 1:
                continue
            if line.get("wc_id") and str(line.get("managed") or "").lower() == "true":
                resolved.append({"wc_id": int(line["wc_id"]), "quantity": qty})
                continue
            pid = line.get("product_id") or line.get("wc_id")
            if not pid:
                continue
            doc = self.get_product_by_uuid(str(pid), enrich=False)
            if not doc:
                missing = True
                continue
            try:
                current = int(float(doc.get("stock_quantity") or 0))
            except (TypeError, ValueError):
                current = 0
            managed = bool(doc.get("manage_stock") or doc.get("stock_tracked"))
            if not managed or current >= UNMANAGED_IN_STOCK_QTY:
                continue
            resolved.append({"wc_id": int(doc["wc_id"]), "quantity": qty})
        if missing and on_missing == "hold":
            return [], True
        return resolved, False

    def apply_idempotent_decrement(self, effect_key: str, lines: list[dict], on_missing: str = "hold"):
        from payment_integrity import EffectResult, apply_catalog_effect

        resolved, blocked = self._resolve_effect_lines(lines, on_missing=on_missing)
        if blocked:
            return EffectResult(unresolved=True)
        meta = self.db.t("postmeta")
        with self.db.connect() as conn:
            return apply_catalog_effect(
                conn,
                effect_key=effect_key,
                direction="decrement",
                lines=resolved,
                meta_table=meta,
            )

    def apply_idempotent_restore(self, effect_key: str, decrement_key: str):
        from payment_integrity import apply_catalog_effect

        meta = self.db.t("postmeta")
        with self.db.connect() as conn:
            return apply_catalog_effect(
                conn,
                effect_key=effect_key,
                direction="restore",
                lines=[],
                meta_table=meta,
                require_applied_key=decrement_key,
            )

    def read_stock_effect(self, effect_key: str):
        from payment_integrity import read_effect_row

        with self.db.connect() as conn:
            return read_effect_row(conn, effect_key)


_service: CatalogService | None = None


def get_catalog_service() -> CatalogService:
    global _service
    if _service is None:
        _service = CatalogService()
    return _service
