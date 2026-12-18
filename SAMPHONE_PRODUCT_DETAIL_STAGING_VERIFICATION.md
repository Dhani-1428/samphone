# Product Detail — Staging Verification Gate

**Date:** 2026-12-18  
**Code on GitHub `main`:** `cb10f0c` (`Restore product detail descriptions and attributes without inventing copy.`)  
**Runbook commit:** `5bda1ff`  
**Production security release:** **Separate.** Do not bundle this PDP fix into the Clerk TLS / surgical recovery deploy without its own backup + rollback.

### Official release decision (locked)

| Track | Decision |
|-------|----------|
| Security release | **Separate** — own approval, backup, rollback |
| Product-detail recovery | **Staging only** until Checks 1–3 pass |
| Production PDP promotion | **Blocked** until staging report + **separate** approval |
| Production `samphone.cloud` | **Not** evidence that PDP code is broken while `catalog_ok=false` |

**Safeguards:** Do not merge PDP into the security deployment or reuse its approval. Keep catalogue, product pages, and authentication independently recoverable.

### Recommended execution order

1. Deploy `cb10f0c` + matching frontend to **staging only**.
2. Restore staging catalogue health (`catalog_ok=true`).
3. Confirm exact deployed backend + frontend SHAs.
4. Run API matrix in this document.
5. Test real PDPs desktop + mobile.
6. Cover rich / attributed / variable / empty descriptions.
7. Write staging verification report.
8. Only then prepare a **separate** production PDP package (backup, allowlist, rollback).

---

## Gate status (now)

| Check | Status | Evidence |
|-------|--------|----------|
| 1. Staging deploy includes `cb10f0c` | **Open** | Commit is on `origin/main`. No staging host SHA confirmed in this session. |
| 2. Real product API samples | **Blocked until deploy + healthy catalog** | Live `https://samphone.cloud/api/health` → `environment: production`, **`catalog_ok: false`**, products `55699` / `35518` / `25044` / `22658` → **404**. Cannot prove the PDP pipeline on production cloud until catalogue is healthy **and** this commit is running there (prefer staging first). |
| 3. Frontend PDP desktop/mobile | **Open** | Requires staging (or local against a healthy catalog) after API checks pass. |
| Unit tests (6/6) | Pass | Local only — not a live-pipeline proof. |

**Verdict:** Implementation complete on git; **staging product verification not yet runnable** against a healthy deployed stack.

---

## Check 1 — Confirm deployed SHA

On the **staging** API host (not production unless explicitly approved later):

```bash
# Prefer whatever your ops uses to show installed revision, e.g.:
git -C /path/to/deployed/backend rev-parse HEAD
# Expect: cb10f0ca406b018f09d052121770e6372806cbfa
# Or at least: starts with cb10f0c

# Smoke that new fields/behaviour exist once catalog is up:
curl -sS "$STAGING_API/health" | python3 -m json.tool
# Need catalog_ok: true (or equivalent) before product detail probes.
```

Frontend staging / Vercel preview: confirm the build that maps `attributes` and the updated `product-copy` is the one served (preview URL or staging domain).

**Pass criteria:** Staging API revision ≥ `cb10f0c`; staging frontend includes the mapper + honest empty copy.

---

## Check 2 — API sample matrix (after staging catalog healthy)

Use staging base URL only (`$STAGING_API`).

| Class | How to pick | Expect |
|-------|-------------|--------|
| Empty / title-only | Known thin SKU (e.g. 55699 if present) | `description` empty or absent; `has_catalog_description: false`; **no** “Lisboa” / invented marketing string; specs = identity only unless WC attrs exist |
| Rich description | Product with long `post_content` in EU DB | `has_catalog_description: true`; description contains source wording (not title-only) |
| Attributed | Product with `_product_attributes` | `attributes[]` non-empty; matching keys in `specs` (Color, Storage, RAM, …) |
| Variable | Parent with variations / colour | `attributes` and/or `color_variants` populated from real meta — no invented options |

Probe script (staging):

```bash
STAGING_API="${STAGING_API:?set staging API base, e.g. https://staging…/api}"
python3 <<'PY'
import json, os, urllib.request
API = os.environ["STAGING_API"].rstrip("/")
# Replace with IDs that exist on staging after catalog is healthy
IDS = [int(x) for x in os.environ.get("PDP_SAMPLE_IDS", "55699,35518,25044,22658").split(",") if x.strip()]

def get(url):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())

for pid in IDS:
    d = get(f"{API}/products/{pid}")
    desc = d.get("description") or ""
    invent = any(s in desc.lower() for s in ("lisboa", "available at samphone"))
    print(pid, {
        "has_catalog_description": d.get("has_catalog_description"),
        "description_len": len(desc),
        "invented_filler": invent,
        "attributes": len(d.get("attributes") or []),
        "specs": list((d.get("specs") or {}).keys()),
        "product_type": d.get("product_type"),
        "color_variants": len(d.get("color_variants") or []),
    })
    assert not invent, f"{pid}: invented filler in description"
PY
```

**Pass criteria:** All four classes behave as in the table; zero invented manufacturer copy.

---

## Check 3 — Frontend PDP (desktop + mobile)

On staging storefront (or local Vite pointed at staging API):

1. Open one rich-description product — body matches API description (sanitised HTML OK).
2. Open one attributed / variable product — specs or attribute list shows real WC options; colour swatches if present.
3. Open one empty/title-only product — shows catalogue-unavailable note + factual fields only; **no** type-based marketing lead.
4. Repeat in a phone-width viewport (DevTools or device).

**Pass criteria:** Visual confirmation of the three product classes on desktop and mobile; screenshots optional but useful for the release record.

---

## Production (later, separate release)

Do **not** treat security-release deploy approval as automatic PDP production cutover.

Before any production PDP promote:

1. Staging Checks 1–3 green.
2. Fresh app DB backup + checksum.
3. Own rollback plan (revert API + frontend to pre-`cb10f0c` behaviour).
4. Explicit production deploy approval (separate from Clerk TLS / surgical recovery unless ops intentionally combines them).

---

## Recommendation

1. Deploy **`cb10f0c` (+ frontend)** to **staging** only.  
2. Restore / confirm staging **`catalog_ok`**.  
3. Run Checks 2–3.  
4. Keep production security work on its own track until PDP staging is signed off.
