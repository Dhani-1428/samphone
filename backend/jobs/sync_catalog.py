"""
One-way sync: live WooCommerce DB (read-only) → app catalog DB.

NEVER writes to the live site database (e.g. u552904336_NbzPn).
Only updates the app clone (u552904336_samappdb) via optional UPSERTs of
changed product posts/postmeta when LIVE_MYSQL_* is configured.

Run:
  python -m jobs.sync_catalog
  python -m jobs.sync_catalog --prices          # full price-meta catch-up
  python -m jobs.sync_catalog --orders          # full WooCommerce order history
  # or enable SYNC_CATALOG_ON_STARTUP=1 for a 5-minute background loop in server.py
"""
from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Iterable, Optional

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=True)

from catalog_db import get_catalog_db
from live_mysql import connect_live, live_configured
from pt_source_resilience import (
    CircuitOpenError,
    mark_sync_ok,
    mark_sync_skipped,
    pt_source_status,
    refuse_empty_meta_overwrite,
    refuse_empty_term_overwrite,
)

logger = logging.getLogger(__name__)

# Price / stock keys that drive business pricing in the app.
PRICE_META_KEYS = (
    "_sku",
    "_price",
    "_regular_price",
    "_sale_price",
    "_stock",
    "_stock_status",
    "_manage_stock",
    "wholesale_customer_wholesale_price",
    "wholesale_customer_have_wholesale_price",
)

# Broader set for recently-changed product sync.
CHANGED_META_KEYS = PRICE_META_KEYS + (
    "_thumbnail_id",
    "total_sales",
    "_wc_average_rating",
    "_wc_review_count",
    "_product_image_gallery",
    # Required for PDP attributes / colour options (was omitted → empty attributes[]).
    "_product_attributes",
)

# Rotating cursor for background price catch-up.
_price_sync_after_id = 0

# Attachment posts referenced by product thumbnail / gallery meta.
ATTACHMENT_META_KEYS = (
    "_wp_attached_file",
    "_wp_attachment_metadata",
    "_wp_attachment_image_alt",
)


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _collect_attachment_ids_from_meta(meta_rows: Iterable[dict]) -> list[int]:
    """Parse _thumbnail_id and _product_image_gallery values into unique attachment IDs."""
    ids: set[int] = set()
    for m in meta_rows:
        key = str(m.get("meta_key") or "")
        val = "" if m.get("meta_value") is None else str(m.get("meta_value"))
        if key == "_thumbnail_id" and val.isdigit():
            ids.add(int(val))
        elif key == "_product_image_gallery" and val.strip():
            for part in val.split(","):
                part = part.strip()
                if part.isdigit():
                    ids.add(int(part))
    return sorted(ids)


def sync_names_and_titles(*, since_minutes: int = 180, limit: int = 2000) -> dict[str, Any]:
    """
    Sync product post_title / post_name / content excerpt from live → clone.

    Used by the optional SYNC_TITLES background loop in server.py. Safe no-op
    when LIVE_MYSQL_* is unset. Idempotent UPSERT of product posts only
    (never writes to live).
    """
    if not live_configured():
        return {"ok": False, "skipped": True, "reason": "LIVE_MYSQL_* not configured (read-only sync source)"}

    catalog = get_catalog_db()
    if not catalog.configured():
        return {"ok": False, "error": "Catalog MySQL not configured"}

    try:
        live = connect_live(read_only=True)
    except CircuitOpenError as exc:
        return mark_sync_skipped(str(exc))
    except Exception as exc:
        logger.warning("Title sync connect failed: %s", exc)
        return {"ok": False, "error": str(exc), "stale_if_error": True}

    prefix = _env("WP_TABLE_PREFIX", "wp_")
    started = time.time()
    posts: list[dict] = []
    try:
        with live.cursor() as cur:
            cur.execute(
                f"""
                SELECT ID, post_title, post_name, post_content, post_excerpt, post_status, post_type,
                       post_date, post_modified
                FROM `{prefix}posts`
                WHERE post_type='product'
                  AND post_modified >= (NOW() - INTERVAL %s MINUTE)
                ORDER BY post_modified DESC
                LIMIT %s
                """,
                (int(since_minutes), int(limit)),
            )
            posts = list(cur.fetchall() or [])
    except Exception as exc:
        logger.warning("Title sync read failed: %s", exc)
        return {"ok": False, "error": str(exc), "stale_if_error": True}
    finally:
        try:
            live.close()
        except Exception:
            pass

    changed = 0
    with catalog.connect() as conn:
        with conn.cursor() as cur:
            for p in posts:
                cur.execute(
                    f"""
                    INSERT INTO `{prefix}posts`
                      (ID, post_author, post_date, post_date_gmt, post_content, post_title, post_excerpt,
                       post_status, comment_status, ping_status, post_password, post_name, to_ping, pinged,
                       post_modified, post_modified_gmt, post_content_filtered, post_parent, guid, menu_order,
                       post_type, post_mime_type, comment_count)
                    VALUES
                      (%s, 1, %s, %s, %s, %s, %s,
                       %s, 'closed', 'closed', '', %s, '', '',
                       %s, %s, '', 0, '', 0,
                       %s, '', 0)
                    ON DUPLICATE KEY UPDATE
                      post_title=VALUES(post_title),
                      post_name=VALUES(post_name),
                      post_content=VALUES(post_content),
                      post_excerpt=VALUES(post_excerpt),
                      post_status=VALUES(post_status),
                      post_modified=VALUES(post_modified),
                      post_modified_gmt=VALUES(post_modified_gmt)
                    """,
                    (
                        int(p["ID"]),
                        p["post_date"],
                        p["post_date"],
                        p.get("post_content") or "",
                        p.get("post_title") or "",
                        p.get("post_excerpt") or "",
                        p.get("post_status") or "publish",
                        p.get("post_name") or "",
                        p["post_modified"],
                        p["post_modified"],
                        p.get("post_type") or "product",
                    ),
                )
                changed += 1
        conn.commit()

    result = {
        "ok": True,
        "changed_posts": changed,
        "ms": int((time.time() - started) * 1000),
    }
    mark_sync_ok(result)
    return result


def sync_term_names(*, limit: int = 5000) -> dict[str, Any]:
    """
    Sync product_cat / product_brand term names+slugs from live → clone.

    Idempotent UPSERT on terms table only. Does not delete clone terms.
    """
    if not live_configured():
        return {"ok": False, "skipped": True, "reason": "LIVE_MYSQL_* not configured (read-only sync source)"}

    catalog = get_catalog_db()
    if not catalog.configured():
        return {"ok": False, "error": "Catalog MySQL not configured"}

    try:
        live = connect_live(read_only=True)
    except CircuitOpenError as exc:
        return mark_sync_skipped(str(exc))
    except Exception as exc:
        logger.warning("Term name sync connect failed: %s", exc)
        return {"ok": False, "error": str(exc), "stale_if_error": True}

    prefix = _env("WP_TABLE_PREFIX", "wp_")
    started = time.time()
    terms: list[dict] = []
    try:
        with live.cursor() as cur:
            cur.execute(
                f"""
                SELECT t.term_id, t.name, t.slug, t.term_group
                FROM `{prefix}terms` t
                INNER JOIN `{prefix}term_taxonomy` tt ON tt.term_id = t.term_id
                WHERE tt.taxonomy IN ('product_cat', 'product_brand', 'pa_brand', 'product_tag')
                ORDER BY t.term_id ASC
                LIMIT %s
                """,
                (int(limit),),
            )
            terms = list(cur.fetchall() or [])
    except Exception as exc:
        logger.warning("Term name sync read failed: %s", exc)
        return {"ok": False, "error": str(exc), "stale_if_error": True}
    finally:
        try:
            live.close()
        except Exception:
            pass

    updated = 0
    with catalog.connect() as conn:
        with conn.cursor() as cur:
            for t in terms:
                cur.execute(
                    f"""
                    INSERT INTO `{prefix}terms` (term_id, name, slug, term_group)
                    VALUES (%s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                      name=VALUES(name),
                      slug=VALUES(slug),
                      term_group=VALUES(term_group)
                    """,
                    (
                        int(t["term_id"]),
                        t.get("name") or "",
                        t.get("slug") or "",
                        int(t.get("term_group") or 0),
                    ),
                )
                updated += 1
        conn.commit()

    result = {
        "ok": True,
        "term_rows": updated,
        "ms": int((time.time() - started) * 1000),
    }
    mark_sync_ok(result)
    return result


def sync_attachment_posts(
    *,
    since_minutes: int = 180,
    product_limit: int = 2000,
    attachment_limit: int = 5000,
) -> dict[str, Any]:
    """
    Copy attachment posts + _wp_attached_file meta for product thumbnails/galleries.

    Root cause of broken clone images: product meta syncs `_thumbnail_id` but the
    referenced `post_type=attachment` rows (and `_wp_attached_file`) were never
    copied. This is idempotent (UPSERT by ID) and never writes to live.

    Soft Jelly / MagSafe colour SKUs are included whenever their product posts
    appear in the recent-change window — no product-type skip.
    """
    if not live_configured():
        return {"ok": False, "skipped": True, "reason": "LIVE_MYSQL_* not configured (read-only sync source)"}

    catalog = get_catalog_db()
    if not catalog.configured():
        return {"ok": False, "error": "Catalog MySQL not configured"}

    try:
        live = connect_live(read_only=True)
    except CircuitOpenError as exc:
        return mark_sync_skipped(str(exc))
    except Exception as exc:
        logger.warning("Attachment sync connect failed: %s", exc)
        return {"ok": False, "error": str(exc), "stale_if_error": True}

    prefix = _env("WP_TABLE_PREFIX", "wp_")
    started = time.time()
    product_ids: list[int] = []
    attachment_ids: list[int] = []
    attachment_posts: list[dict] = []
    attachment_meta: list[dict] = []
    try:
        with live.cursor() as cur:
            cur.execute(
                f"""
                SELECT ID
                FROM `{prefix}posts`
                WHERE post_type='product'
                  AND post_modified >= (NOW() - INTERVAL %s MINUTE)
                ORDER BY post_modified DESC
                LIMIT %s
                """,
                (int(since_minutes), int(product_limit)),
            )
            product_ids = [int(r["ID"]) for r in (cur.fetchall() or [])]
            if not product_ids:
                return {
                    "ok": True,
                    "product_ids": 0,
                    "attachment_posts": 0,
                    "meta_rows": 0,
                    "ms": int((time.time() - started) * 1000),
                }

            ph = ",".join(["%s"] * len(product_ids))
            cur.execute(
                f"""
                SELECT post_id, meta_key, meta_value
                FROM `{prefix}postmeta`
                WHERE post_id IN ({ph})
                  AND meta_key IN ('_thumbnail_id', '_product_image_gallery')
                """,
                product_ids,
            )
            thumb_meta = list(cur.fetchall() or [])
            attachment_ids = _collect_attachment_ids_from_meta(thumb_meta)[: int(attachment_limit)]
            if not attachment_ids:
                return {
                    "ok": True,
                    "product_ids": len(product_ids),
                    "attachment_posts": 0,
                    "meta_rows": 0,
                    "ms": int((time.time() - started) * 1000),
                }

            aph = ",".join(["%s"] * len(attachment_ids))
            cur.execute(
                f"""
                SELECT ID, post_author, post_date, post_date_gmt, post_content, post_title, post_excerpt,
                       post_status, comment_status, ping_status, post_password, post_name, to_ping, pinged,
                       post_modified, post_modified_gmt, post_content_filtered, post_parent, guid, menu_order,
                       post_type, post_mime_type, comment_count
                FROM `{prefix}posts`
                WHERE ID IN ({aph}) AND post_type='attachment'
                """,
                attachment_ids,
            )
            attachment_posts = list(cur.fetchall() or [])
            key_ph = ",".join(["%s"] * len(ATTACHMENT_META_KEYS))
            cur.execute(
                f"""
                SELECT post_id, meta_key, meta_value
                FROM `{prefix}postmeta`
                WHERE post_id IN ({aph})
                  AND meta_key IN ({key_ph})
                """,
                attachment_ids + list(ATTACHMENT_META_KEYS),
            )
            attachment_meta = list(cur.fetchall() or [])
    except Exception as exc:
        logger.warning("Attachment sync read failed: %s", exc)
        return {"ok": False, "error": str(exc), "stale_if_error": True}
    finally:
        try:
            live.close()
        except Exception:
            pass

    posts_upserted = 0
    meta_updated = 0
    with catalog.connect() as conn:
        with conn.cursor() as cur:
            for p in attachment_posts:
                cur.execute(
                    f"""
                    INSERT INTO `{prefix}posts`
                      (ID, post_author, post_date, post_date_gmt, post_content, post_title, post_excerpt,
                       post_status, comment_status, ping_status, post_password, post_name, to_ping, pinged,
                       post_modified, post_modified_gmt, post_content_filtered, post_parent, guid, menu_order,
                       post_type, post_mime_type, comment_count)
                    VALUES
                      (%s, %s, %s, %s, %s, %s, %s,
                       %s, %s, %s, %s, %s, %s, %s,
                       %s, %s, %s, %s, %s, %s,
                       %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                      post_title=VALUES(post_title),
                      post_name=VALUES(post_name),
                      post_content=VALUES(post_content),
                      post_excerpt=VALUES(post_excerpt),
                      post_status=VALUES(post_status),
                      post_mime_type=VALUES(post_mime_type),
                      guid=VALUES(guid),
                      post_parent=VALUES(post_parent),
                      post_modified=VALUES(post_modified),
                      post_modified_gmt=VALUES(post_modified_gmt)
                    """,
                    (
                        int(p["ID"]),
                        int(p.get("post_author") or 1),
                        p.get("post_date"),
                        p.get("post_date_gmt") or p.get("post_date"),
                        p.get("post_content") or "",
                        p.get("post_title") or "",
                        p.get("post_excerpt") or "",
                        p.get("post_status") or "inherit",
                        p.get("comment_status") or "closed",
                        p.get("ping_status") or "closed",
                        p.get("post_password") or "",
                        p.get("post_name") or "",
                        p.get("to_ping") or "",
                        p.get("pinged") or "",
                        p.get("post_modified"),
                        p.get("post_modified_gmt") or p.get("post_modified"),
                        p.get("post_content_filtered") or "",
                        int(p.get("post_parent") or 0),
                        p.get("guid") or "",
                        int(p.get("menu_order") or 0),
                        p.get("post_type") or "attachment",
                        p.get("post_mime_type") or "",
                        int(p.get("comment_count") or 0),
                    ),
                )
                posts_upserted += 1
            meta_updated = _upsert_meta_rows(cur, prefix, attachment_meta)
        conn.commit()

    result = {
        "ok": True,
        "product_ids": len(product_ids),
        "attachment_ids_requested": len(attachment_ids),
        "attachment_posts": posts_upserted,
        "meta_rows": meta_updated,
        "ms": int((time.time() - started) * 1000),
    }
    mark_sync_ok(result)
    return result


def repair_missing_attachment_posts(*, attachment_limit: int = 5000) -> dict[str, Any]:
    """Copy attachment rows that product thumbnails already reference but the clone lacks.

    Product sync can store `_thumbnail_id` / gallery IDs before the attachment post
    exists on the clone. The recent-change window then misses those IDs, and the
    catalog falls back to the WooCommerce placeholder. This repair is idempotent
    and reads live only.
    """
    if not live_configured():
        return {"ok": False, "skipped": True, "reason": "LIVE_MYSQL_* not configured (read-only sync source)"}

    catalog = get_catalog_db()
    if not catalog.configured():
        return {"ok": False, "error": "Catalog MySQL not configured"}

    prefix = _env("WP_TABLE_PREFIX", "wp_")
    started = time.time()
    missing_ids: list[int] = []
    try:
        with catalog.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT pm.meta_key, pm.meta_value
                    FROM `{prefix}posts` p
                    JOIN `{prefix}postmeta` pm
                      ON pm.post_id = p.ID
                     AND pm.meta_key IN ('_thumbnail_id', '_product_image_gallery')
                    WHERE p.post_type IN ('product', 'product_variation')
                      AND p.post_status IN ('publish', 'private')
                    """
                )
                referenced = _collect_attachment_ids_from_meta(cur.fetchall() or [])
                if referenced:
                    existing: set[int] = set()
                    for i in range(0, len(referenced), 500):
                        chunk = referenced[i : i + 500]
                        ph = ",".join(["%s"] * len(chunk))
                        cur.execute(
                            f"SELECT ID FROM `{prefix}posts` WHERE ID IN ({ph}) AND post_type='attachment'",
                            chunk,
                        )
                        existing.update(int(r["ID"]) for r in (cur.fetchall() or []))
                    missing_ids = [aid for aid in referenced if aid > 0 and aid not in existing][: int(attachment_limit)]
    except Exception as exc:
        logger.warning("Missing attachment scan failed: %s", exc)
        return {"ok": False, "error": str(exc), "stale_if_error": True}

    if not missing_ids:
        return {
            "ok": True,
            "missing_ids": 0,
            "attachment_posts": 0,
            "meta_rows": 0,
            "ms": int((time.time() - started) * 1000),
        }

    try:
        live = connect_live(read_only=True)
    except CircuitOpenError as exc:
        return mark_sync_skipped(str(exc))
    except Exception as exc:
        logger.warning("Missing attachment sync connect failed: %s", exc)
        return {"ok": False, "error": str(exc), "stale_if_error": True}

    attachment_posts: list[dict] = []
    attachment_meta: list[dict] = []
    try:
        with live.cursor() as cur:
            aph = ",".join(["%s"] * len(missing_ids))
            cur.execute(
                f"""
                SELECT ID, post_author, post_date, post_date_gmt, post_content, post_title, post_excerpt,
                       post_status, comment_status, ping_status, post_password, post_name, to_ping, pinged,
                       post_modified, post_modified_gmt, post_content_filtered, post_parent, guid, menu_order,
                       post_type, post_mime_type, comment_count
                FROM `{prefix}posts`
                WHERE ID IN ({aph}) AND post_type='attachment'
                """,
                missing_ids,
            )
            attachment_posts = list(cur.fetchall() or [])
            key_ph = ",".join(["%s"] * len(ATTACHMENT_META_KEYS))
            cur.execute(
                f"""
                SELECT post_id, meta_key, meta_value
                FROM `{prefix}postmeta`
                WHERE post_id IN ({aph})
                  AND meta_key IN ({key_ph})
                """,
                missing_ids + list(ATTACHMENT_META_KEYS),
            )
            attachment_meta = list(cur.fetchall() or [])
    except Exception as exc:
        logger.warning("Missing attachment sync read failed: %s", exc)
        return {"ok": False, "error": str(exc), "stale_if_error": True}
    finally:
        try:
            live.close()
        except Exception:
            pass

    posts_upserted = 0
    meta_updated = 0
    with catalog.connect() as conn:
        with conn.cursor() as cur:
            for p in attachment_posts:
                cur.execute(
                    f"""
                    INSERT INTO `{prefix}posts`
                      (ID, post_author, post_date, post_date_gmt, post_content, post_title, post_excerpt,
                       post_status, comment_status, ping_status, post_password, post_name, to_ping, pinged,
                       post_modified, post_modified_gmt, post_content_filtered, post_parent, guid, menu_order,
                       post_type, post_mime_type, comment_count)
                    VALUES
                      (%s, %s, %s, %s, %s, %s, %s,
                       %s, %s, %s, %s, %s, %s, %s,
                       %s, %s, %s, %s, %s, %s,
                       %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                      post_title=VALUES(post_title),
                      post_name=VALUES(post_name),
                      post_content=VALUES(post_content),
                      post_excerpt=VALUES(post_excerpt),
                      post_status=VALUES(post_status),
                      post_mime_type=VALUES(post_mime_type),
                      guid=VALUES(guid),
                      post_parent=VALUES(post_parent),
                      post_modified=VALUES(post_modified),
                      post_modified_gmt=VALUES(post_modified_gmt)
                    """,
                    (
                        int(p["ID"]),
                        int(p.get("post_author") or 1),
                        p.get("post_date"),
                        p.get("post_date_gmt") or p.get("post_date"),
                        p.get("post_content") or "",
                        p.get("post_title") or "",
                        p.get("post_excerpt") or "",
                        p.get("post_status") or "inherit",
                        p.get("comment_status") or "closed",
                        p.get("ping_status") or "closed",
                        p.get("post_password") or "",
                        p.get("post_name") or "",
                        p.get("to_ping") or "",
                        p.get("pinged") or "",
                        p.get("post_modified"),
                        p.get("post_modified_gmt") or p.get("post_modified"),
                        p.get("post_content_filtered") or "",
                        int(p.get("post_parent") or 0),
                        p.get("guid") or "",
                        int(p.get("menu_order") or 0),
                        p.get("post_type") or "attachment",
                        p.get("post_mime_type") or "",
                        int(p.get("comment_count") or 0),
                    ),
                )
                posts_upserted += 1
            meta_updated = _upsert_meta_rows(cur, prefix, attachment_meta)
        conn.commit()

    result = {
        "ok": True,
        "missing_ids": len(missing_ids),
        "attachment_posts": posts_upserted,
        "meta_rows": meta_updated,
        "ms": int((time.time() - started) * 1000),
    }
    mark_sync_ok(result)
    return result


def _upsert_meta_rows(cur, prefix: str, meta_rows: Iterable[dict]) -> int:
    updated = 0
    for m in meta_rows:
        cur.execute(
            f"""
            SELECT meta_id FROM `{prefix}postmeta`
            WHERE post_id=%s AND meta_key=%s LIMIT 1
            """,
            (int(m["post_id"]), m["meta_key"]),
        )
        existing = cur.fetchone()
        if existing:
            cur.execute(
                f"UPDATE `{prefix}postmeta` SET meta_value=%s WHERE meta_id=%s",
                (m.get("meta_value"), int(existing["meta_id"])),
            )
        else:
            cur.execute(
                f"INSERT INTO `{prefix}postmeta` (post_id, meta_key, meta_value) VALUES (%s,%s,%s)",
                (int(m["post_id"]), m["meta_key"], m.get("meta_value")),
            )
        updated += 1
    return updated


def _replace_meta_for_products(
    cur,
    prefix: str,
    product_ids: list[int],
    meta_keys: tuple[str, ...],
    meta_rows: list[dict],
) -> int:
    """Delete then bulk-insert price meta for a product batch (faster catch-up)."""
    if not product_ids:
        return 0
    # Never wipe good clone prices when live returned an empty/partial meta set.
    if refuse_empty_meta_overwrite(product_ids, meta_rows):
        return 0
    id_ph = ",".join(["%s"] * len(product_ids))
    key_ph = ",".join(["%s"] * len(meta_keys))
    cur.execute(
        f"""
        DELETE FROM `{prefix}postmeta`
        WHERE post_id IN ({id_ph})
          AND meta_key IN ({key_ph})
        """,
        list(product_ids) + list(meta_keys),
    )
    cur.executemany(
        f"INSERT INTO `{prefix}postmeta` (post_id, meta_key, meta_value) VALUES (%s,%s,%s)",
        [(int(m["post_id"]), m["meta_key"], m.get("meta_value")) for m in meta_rows],
    )
    return len(meta_rows)


def sync_changed_products(*, since_minutes: int = 60, limit: int = 2000) -> dict[str, Any]:
    """
    Copy recently modified product rows + key postmeta from live → app DB.

    Safety: only SELECT from live (READ ONLY session); INSERT/UPDATE only on catalog DB.
    """
    if not live_configured():
        return {"ok": False, "skipped": True, "reason": "LIVE_MYSQL_* not configured (read-only sync source)"}

    catalog = get_catalog_db()
    if not catalog.configured():
        return {"ok": False, "error": "Catalog MySQL not configured"}

    # IMPORTANT: live connection is read-only — never write to the live site here.
    # Circuit breaker lives inside connect_live (fail fast; keep last good clone).
    try:
        live = connect_live(read_only=True)
    except CircuitOpenError as exc:
        return mark_sync_skipped(str(exc))
    except Exception as exc:
        logger.warning("Live catalog sync connect failed: %s", exc)
        return {"ok": False, "error": str(exc), "stale_if_error": True}
    prefix = _env("WP_TABLE_PREFIX", "wp_")
    started = time.time()
    changed = 0
    try:
        with live.cursor() as cur:
            cur.execute(
                f"""
                SELECT ID, post_title, post_name, post_content, post_excerpt, post_status, post_type,
                       post_date, post_modified
                FROM `{prefix}posts`
                WHERE post_type='product'
                  AND post_modified >= (NOW() - INTERVAL %s MINUTE)
                ORDER BY post_modified DESC
                LIMIT %s
                """,
                (int(since_minutes), int(limit)),
            )
            posts = cur.fetchall()
            ids = [int(p["ID"]) for p in posts]
            meta_rows = []
            term_rows = []
            if ids:
                ph = ",".join(["%s"] * len(ids))
                key_ph = ",".join(["%s"] * len(CHANGED_META_KEYS))
                cur.execute(
                    f"""
                    SELECT post_id, meta_key, meta_value
                    FROM `{prefix}postmeta`
                    WHERE post_id IN ({ph})
                      AND meta_key IN ({key_ph})
                    """,
                    ids + list(CHANGED_META_KEYS),
                )
                meta_rows = cur.fetchall()
                cur.execute(
                    f"""
                    SELECT object_id, term_taxonomy_id, term_order
                    FROM `{prefix}term_relationships`
                    WHERE object_id IN ({ph})
                    """,
                    ids,
                )
                term_rows = cur.fetchall()
    except Exception as exc:
        logger.warning("Live catalog sync read failed: %s", exc)
        try:
            live.close()
        except Exception:
            pass
        return {"ok": False, "error": str(exc), "stale_if_error": True}
    finally:
        try:
            live.close()
        except Exception:
            pass

    with catalog.connect() as conn:
        with conn.cursor() as cur:
            for p in posts:
                cur.execute(
                    f"""
                    INSERT INTO `{prefix}posts`
                      (ID, post_author, post_date, post_date_gmt, post_content, post_title, post_excerpt,
                       post_status, comment_status, ping_status, post_password, post_name, to_ping, pinged,
                       post_modified, post_modified_gmt, post_content_filtered, post_parent, guid, menu_order,
                       post_type, post_mime_type, comment_count)
                    VALUES
                      (%s, 1, %s, %s, %s, %s, %s,
                       %s, 'closed', 'closed', '', %s, '', '',
                       %s, %s, '', 0, '', 0,
                       %s, '', 0)
                    ON DUPLICATE KEY UPDATE
                      post_title=VALUES(post_title),
                      post_name=VALUES(post_name),
                      post_content=VALUES(post_content),
                      post_excerpt=VALUES(post_excerpt),
                      post_status=VALUES(post_status),
                      post_modified=VALUES(post_modified),
                      post_modified_gmt=VALUES(post_modified_gmt)
                    """,
                    (
                        int(p["ID"]),
                        p["post_date"],
                        p["post_date"],
                        p.get("post_content") or "",
                        p.get("post_title") or "",
                        p.get("post_excerpt") or "",
                        p.get("post_status") or "publish",
                        p.get("post_name") or "",
                        p["post_modified"],
                        p["post_modified"],
                        p.get("post_type") or "product",
                    ),
                )
                changed += 1
            meta_updated = _upsert_meta_rows(cur, prefix, meta_rows)
            terms_updated = 0
            # Stale-if-error: do not DELETE clone terms when live returned none.
            if ids and not refuse_empty_term_overwrite(ids, term_rows):
                id_ph = ",".join(["%s"] * len(ids))
                cur.execute(
                    f"DELETE FROM `{prefix}term_relationships` WHERE object_id IN ({id_ph})",
                    ids,
                )
                cur.executemany(
                    f"""
                    INSERT INTO `{prefix}term_relationships`
                      (object_id, term_taxonomy_id, term_order)
                    VALUES (%s, %s, %s)
                    ON DUPLICATE KEY UPDATE term_order=VALUES(term_order)
                    """,
                    [
                        (
                            int(r["object_id"]),
                            int(r["term_taxonomy_id"]),
                            int(r.get("term_order") or 0),
                        )
                        for r in term_rows
                    ],
                )
                terms_updated = len(term_rows)
        conn.commit()

    result = {
        "ok": True,
        "changed_posts": changed,
        "meta_rows": meta_updated,
        "term_rows": terms_updated,
        "ms": int((time.time() - started) * 1000),
    }
    mark_sync_ok(result)
    return result


def sync_price_meta(
    *,
    batch_size: int = 500,
    after_id: int = 0,
    max_products: Optional[int] = None,
) -> dict[str, Any]:
    """
    Catch-up sync of business price meta from live → clone.

    Incremental `sync_changed_products` only touches recently modified posts, so
    stale/_zero/_missing prices on the clone never heal. This walks product IDs
    and overwrites price-related postmeta from the live storefront (read-only).

    Reconnects to live MySQL each batch (Hostinger drops long SSL sessions).
    """
    if not live_configured():
        return {"ok": False, "skipped": True, "reason": "LIVE_MYSQL_* not configured (read-only sync source)"}

    catalog = get_catalog_db()
    if not catalog.configured():
        return {"ok": False, "error": "Catalog MySQL not configured"}

    prefix = _env("WP_TABLE_PREFIX", "wp_")
    started = time.time()
    products_seen = 0
    meta_updated = 0
    cursor_id = int(after_id)
    next_after = cursor_id
    remaining = max_products
    errors = 0

    while True:
        limit = int(batch_size)
        if remaining is not None:
            if remaining <= 0:
                break
            limit = min(limit, int(remaining))

        try:
            live = connect_live(read_only=True)
        except CircuitOpenError as exc:
            return {
                **mark_sync_skipped(str(exc)),
                "products": products_seen,
                "meta_rows": meta_updated,
                "next_after_id": cursor_id,
            }
        except Exception as exc:
            logger.warning("Live price sync connect failed: %s", exc)
            return {
                "ok": False,
                "error": str(exc),
                "products": products_seen,
                "meta_rows": meta_updated,
                "stale_if_error": True,
            }

        try:
            with live.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT ID
                    FROM `{prefix}posts`
                    WHERE post_type='product'
                      AND post_status='publish'
                      AND ID > %s
                    ORDER BY ID ASC
                    LIMIT %s
                    """,
                    (cursor_id, limit),
                )
                ids = [int(r["ID"]) for r in cur.fetchall()]
                if not ids:
                    next_after = 0
                    break

                ph = ",".join(["%s"] * len(ids))
                key_ph = ",".join(["%s"] * len(PRICE_META_KEYS))
                cur.execute(
                    f"""
                    SELECT post_id, meta_key, meta_value
                    FROM `{prefix}postmeta`
                    WHERE post_id IN ({ph})
                      AND meta_key IN ({key_ph})
                    """,
                    ids + list(PRICE_META_KEYS),
                )
                meta_rows = list(cur.fetchall())
        except Exception as exc:
            errors += 1
            logger.warning("Live price sync batch failed after_id=%s: %s", cursor_id, exc)
            if errors >= 3:
                return {
                    "ok": False,
                    "error": str(exc),
                    "products": products_seen,
                    "meta_rows": meta_updated,
                    "next_after_id": cursor_id,
                    "stale_if_error": True,
                }
            time.sleep(2)
            continue
        finally:
            try:
                live.close()
            except Exception:
                pass

        # Empty meta_rows → _replace_meta_for_products refuses wipe (stale-if-error).
        with catalog.connect() as conn:
            with conn.cursor() as cur:
                meta_updated += _replace_meta_for_products(
                    cur, prefix, ids, PRICE_META_KEYS, meta_rows
                )
            conn.commit()

        products_seen += len(ids)
        cursor_id = ids[-1]
        next_after = cursor_id
        errors = 0
        if remaining is not None:
            remaining -= len(ids)
            if remaining <= 0:
                break
        if products_seen % 2000 == 0:
            logger.info("Price sync progress: products=%s meta_rows=%s after_id=%s", products_seen, meta_updated, next_after)

    return {
        "ok": True,
        "products": products_seen,
        "meta_rows": meta_updated,
        "next_after_id": int(next_after),
        "ms": int((time.time() - started) * 1000),
    }


def sync_price_meta_batch(*, batch_size: int = 1000) -> dict[str, Any]:
    """Background-friendly rotating batch of price meta catch-up."""
    global _price_sync_after_id
    result = sync_price_meta(batch_size=batch_size, after_id=_price_sync_after_id, max_products=batch_size)
    if result.get("ok"):
        nxt = int(result.get("next_after_id") or 0)
        # If batch returned fewer than requested, we hit the end — restart next tick.
        if int(result.get("products") or 0) < batch_size:
            _price_sync_after_id = 0
            result["wrapped"] = True
        else:
            _price_sync_after_id = nxt
        result["after_id"] = _price_sync_after_id
    return result


# HPOS / classic WooCommerce order tables copied live → clone (read-only from live).
ORDER_SYNC_TABLES: tuple[tuple[str, str], ...] = (
    ("wc_orders", "id"),
    ("wc_order_addresses", "id"),
    ("wc_order_operational_data", "id"),
    ("wc_orders_meta", "id"),
    ("woocommerce_order_items", "order_item_id"),
    ("woocommerce_order_itemmeta", "meta_id"),
)


def _upsert_table_rows(
    cur,
    *,
    table: str,
    pk: str,
    rows: list[dict],
) -> int:
    if not rows:
        return 0
    cols = list(rows[0].keys())
    col_sql = ", ".join(f"`{c}`" for c in cols)
    placeholders = ", ".join(["%s"] * len(cols))
    updates = ", ".join(f"`{c}`=VALUES(`{c}`)" for c in cols if c != pk)
    sql = (
        f"INSERT INTO `{table}` ({col_sql}) VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {updates}"
    )
    values = [tuple(row.get(c) for c in cols) for row in rows]
    # Chunk executemany — much faster than one INSERT per row for itemmeta.
    chunk = 200
    for i in range(0, len(values), chunk):
        cur.executemany(sql, values[i : i + chunk])
    return len(values)


def sync_orders(*, batch_size: int = 2000) -> dict[str, Any]:
    """
    Full one-way sync of WooCommerce orders: live (READ ONLY) → catalog clone.
    Keeps Admin → Orders website history complete (newest → oldest in the API).
    """
    if not live_configured():
        return {"ok": False, "error": "LIVE_MYSQL_* not configured"}

    started = time.time()
    catalog = get_catalog_db()
    if not catalog.configured():
        return {"ok": False, "error": "Catalog MySQL not configured"}

    prefix = _env("WP_TABLE_PREFIX", "wp_") or "wp_"
    try:
        live = connect_live(read_only=True)
    except CircuitOpenError as exc:
        return mark_sync_skipped(str(exc))
    except Exception as exc:
        return {"ok": False, "error": str(exc), "stale_if_error": True}
    counts: dict[str, int] = {}
    try:
        with live.cursor() as lcur, catalog.connect() as conn:
            with conn.cursor() as ccur:
                for short, pk in ORDER_SYNC_TABLES:
                    table = f"{prefix}{short}"
                    t0 = time.time()
                    lcur.execute(f"SELECT COUNT(*) AS n FROM `{table}`")
                    total = int((lcur.fetchone() or {}).get("n") or 0)
                    synced = 0
                    after_id = 0
                    while True:
                        lcur.execute(
                            f"""
                            SELECT * FROM `{table}`
                            WHERE `{pk}` > %s
                            ORDER BY `{pk}` ASC
                            LIMIT %s
                            """,
                            (after_id, int(batch_size)),
                        )
                        rows = lcur.fetchall() or []
                        if not rows:
                            break
                        synced += _upsert_table_rows(ccur, table=table, pk=pk, rows=list(rows))
                        after_id = int(rows[-1][pk])
                        conn.commit()
                        if len(rows) < batch_size:
                            break
                    counts[short] = synced
                    logger.info(
                        "Order sync %s: %s/%s rows in %sms",
                        short,
                        synced,
                        total,
                        int((time.time() - t0) * 1000),
                    )
    except Exception as exc:
        logger.exception("Order sync failed: %s", exc)
        return {"ok": False, "error": str(exc), "tables": counts}
    finally:
        try:
            live.close()
        except Exception:
            pass

    return {
        "ok": True,
        "tables": counts,
        "ms": int((time.time() - started) * 1000),
    }


def _invalidate_website_caches_after_sync(changed: dict[str, Any], prices: dict[str, Any]) -> dict[str, Any]:
    """After clone commits, bump shared Redis so every website API worker sees fresh rows."""
    posts_changed = int(changed.get("changed_posts") or changed.get("changed") or changed.get("posts") or 0)
    # Only count actual meta writes — product cursor advances even when values are unchanged.
    prices_changed = int(prices.get("meta_rows") or prices.get("updated") or prices.get("changed") or 0)
    if posts_changed <= 0 and prices_changed <= 0 and not changed.get("ok"):
        return {"bumped": False, "reason": "no_successful_sync"}
    if posts_changed <= 0 and prices_changed <= 0:
        return {"bumped": False, "reason": "no_rows"}
    out: dict[str, Any] = {"bumped": False, "posts_changed": posts_changed, "prices_changed": prices_changed}
    try:
        from redis_cache import bump_catalog_generation_sync

        gen = bump_catalog_generation_sync()
        out["catalog_gen"] = gen
        out["bumped"] = True
    except Exception as exc:
        logger.warning("Post-sync catalog Redis bump failed: %s", exc)
        out["catalog_error"] = str(exc)
    try:
        from search_cache import invalidate_public_search

        out["search_deleted"] = invalidate_public_search()
    except Exception as exc:
        logger.warning("Post-sync search cache invalidate failed: %s", exc)
        out["search_error"] = str(exc)
    try:
        from woocommerce_client import get_woo_db

        woo = get_woo_db()
        if hasattr(woo, "clear_list_cache"):
            woo.clear_list_cache()
            out["list_cache_cleared"] = True
    except Exception as exc:
        logger.debug("Post-sync in-process list cache clear skipped: %s", exc)
    return out


def sync_catalog_tick(
    *,
    since_minutes: int = 180,
    price_batch_size: int = 1000,
    refresh_public_prices: bool = False,
    sync_orders_too: bool = False,
) -> dict[str, Any]:
    """Recent changes + rotating price catch-up (used by the API background loop)."""
    changed = sync_changed_products(since_minutes=since_minutes)
    # Skip further live work this tick if circuit opened / sync skipped.
    if changed.get("skipped") and "circuit" in str(changed.get("reason") or "").lower():
        return {
            "ok": False,
            "skipped": True,
            "reason": changed.get("reason"),
            "changed": changed,
            "prices": {"ok": False, "skipped": True, "reason": "deferred — circuit open"},
            "pt_source": pt_source_status(),
            "stale_if_error": True,
        }
    # Keep attachment posts in lockstep with thumbnail/gallery meta (idempotent).
    attachments: dict[str, Any] = {"ok": False, "skipped": True, "reason": "deferred"}
    if changed.get("ok"):
        try:
            attachments = sync_attachment_posts(since_minutes=since_minutes)
            repaired = repair_missing_attachment_posts()
            attachments = {
                **attachments,
                "repaired": repaired,
                "ok": bool(attachments.get("ok") and repaired.get("ok")),
            }
        except Exception as exc:
            logger.warning("Attachment sync tick failed: %s", exc)
            attachments = {"ok": False, "error": str(exc), "stale_if_error": True}
    prices = sync_price_meta_batch(batch_size=price_batch_size)
    public = None
    orders = None
    if refresh_public_prices and not prices.get("skipped"):
        try:
            from woocommerce_client import get_woo_db

            woo = get_woo_db()
            if hasattr(woo, "sync_accessory_public_prices"):
                public = woo.sync_accessory_public_prices(batch_size=400, max_products=20000)
        except Exception as exc:
            logger.warning("Public price band refresh failed: %s", exc)
            public = {"ok": False, "error": str(exc)}
    if sync_orders_too and not changed.get("skipped"):
        orders = sync_orders()
    invalidation = _invalidate_website_caches_after_sync(changed, prices)
    ok = bool(changed.get("ok") and prices.get("ok"))
    if ok:
        mark_sync_ok({"changed": changed, "prices": prices, "attachments": attachments})
    return {
        "ok": ok,
        "changed": changed,
        "attachments": attachments,
        "prices": prices,
        "public_prices": public,
        "orders": orders,
        "cache_invalidation": invalidation,
        "pt_source": pt_source_status(),
        "stale_if_error": bool(
            changed.get("stale_if_error")
            or prices.get("stale_if_error")
            or attachments.get("stale_if_error")
        ),
    }


def run_loop(interval_sec: int = 300) -> None:
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            result = sync_catalog_tick(since_minutes=max(180, interval_sec // 60 + 1))
            logger.info("Catalog sync: %s", result)
        except Exception as exc:
            logger.exception("Catalog sync failed: %s", exc)
        time.sleep(interval_sec)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if "--orders" in sys.argv:
        print(sync_orders())
    elif "--prices" in sys.argv:
        print(sync_price_meta(batch_size=500, after_id=0, max_products=None))
    elif "--attachments" in sys.argv:
        print(sync_attachment_posts(since_minutes=24 * 60, product_limit=5000, attachment_limit=10000))
        print(repair_missing_attachment_posts())
    elif "--repair-attachments" in sys.argv:
        print(repair_missing_attachment_posts())
    elif "--titles" in sys.argv:
        print(sync_names_and_titles())
    elif "--terms" in sys.argv:
        print(sync_term_names())
    else:
        print(sync_catalog_tick())
