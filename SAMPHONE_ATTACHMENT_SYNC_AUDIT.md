# SAMPHONE — Attachment Sync Audit

**Date:** 2026-12-18  
**Branch:** `catalogue/complete-perfection`

## Root cause

`sync_changed_products` copies product posts and meta keys including:

- `_thumbnail_id`
- `_product_image_gallery`

It did **not** copy the referenced `post_type=attachment` rows or `_wp_attached_file` / `_wp_attachment_metadata`.

Hydration in `product_repository` resolves images via attachment `guid` / `_wp_attached_file`. Missing attachment posts → empty or broken image URLs on clone-backed APIs even when thumbnail IDs are present.

## Soft Jelly interaction

| Finding | Detail |
|---------|--------|
| Dash-orphan SQL | Matches `SOFT JELLY - Color` / `MAGSAFE COVER - Color` only |
| Live titles (PT Store, n=312 Soft Jelly) | Pattern is `… SOFT JELLY PINK` (**no dash**) — **0** dash orphans in Store probe |
| Soft Jelly backlog | Primarily **attachment/meta sync + colour collapse**, not the dash REGEXP |
| Product-type skip | Attachment sync does **not** skip Soft Jelly / MagSafe |

## Implementation (this branch)

New idempotent helpers in `backend/jobs/sync_catalog.py`:

| Function | Behaviour |
|----------|-----------|
| `sync_attachment_posts` | Live READ → clone UPSERT of attachment posts + attachment meta |
| `sync_names_and_titles` | Fixes dead import used by optional SYNC_TITLES loop |
| `sync_term_names` | Idempotent term name/slug UPSERT |
| `sync_catalog_tick` | Calls `sync_attachment_posts` after successful `sync_changed_products` |

CLI:

```bash
python -m jobs.sync_catalog --attachments
python -m jobs.sync_catalog --titles
python -m jobs.sync_catalog --terms
```

Safety:

- Never writes to live MySQL (`connect_live(read_only=True)`).
- Skips cleanly when `LIVE_MYSQL_*` unset (`skipped: true`).
- UPSERT by primary key — repeat runs do not duplicate rows.
- Does not delete source attachment records.

## Local verification

Unit tests (`test_sync_attachment_and_titles.py`):

- Attachment ID parsing from gallery meta.
- All three sync helpers skip without LIVE_MYSQL.
- Soft Jelly no-dash titles are not matched by orphan regex intent.

**Staging run of `--attachments` was not executed** in this session: no isolated clone credentials in the local workspace. Do not point `--attachments` at production.

## Soft Jelly count gap (measured)

| Source | Count |
|--------|-------|
| PT Store search Soft Jelly | 312 |
| EU API search Soft Jelly | 231 |
| Gap | 81 |

Gap drivers to validate on staging clone after attachment sync + membership deploy: search ranking/limit, unpublished, colour collapse on browse, and membership filters — not inventing new products.
