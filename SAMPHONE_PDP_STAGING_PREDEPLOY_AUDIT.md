# SAMPHONE PDP — Staging Predeploy Audit

**Date:** 2026-12-18  
**Operator action:** Controlled PDP staging deployment & verification  
**Production touch:** **None** (inspection only)

---

## 1. Repository state

| Item | Value |
|------|--------|
| Local path | `/Users/yugrajsingh/Downloads/samphone-main` |
| Remote | `https://github.com/Dhani-1428/samphone.git` |
| Branch | `main` = `origin/main` |
| Current SHA | `cd5bf94` |
| Dirty working tree | **172** paths (unrelated local work) — **must not deploy** |
| Companion API tree | `/Users/yugrajsingh/Downloads/myapi` (separate checkout; not used for this deploy) |

### Required commits (verified on `origin/main`)

| Commit | Role | Ancestor of `origin/main` |
|--------|------|---------------------------|
| `cb10f0c` | PDP recovery backend + frontend mapping/copy | Yes |
| `cd5bf94` | Verification runbook + locked release decision | Yes (= HEAD) |
| `d6590d3` | Clerk import fix `@clerk/clerk-react` | Yes |
| `6f88934` | Stale Vercel build (broken `@clerk/react`) | Yes (ancestor; **do not deploy**) |

---

## 2. Backend release inspection (`cb10f0c`)

Files touched (9 only):

- `backend/services/catalog_service.py` — honest descriptions, `has_catalog_description`, attributes → specs  
- `backend/woocommerce_classify.py` — `is_title_only_description`  
- `backend/product_variants.py` — richer attribute parse  
- `backend/jobs/sync_catalog.py` — `_product_attributes` in `CHANGED_META_KEYS`  
- `backend/tests/test_product_detail_recovery.py`  
- `artifacts/samphone/src/lib/{product-copy,samphone-cloud,woocommerce}.ts`  
- `SAMPHONE_PRODUCT_DETAIL_RECOVERY_REPORT.md`

**Security files in commit:** none (no JWT/Clerk/MFA/session changes).  
**Local unit tests:** 6/6 passed (`test_product_detail_recovery.py`).

---

## 3. Frontend release inspection (`cd5bf94` tree)

| Check | Result |
|-------|--------|
| `mapCloudProduct` maps `attributes` | Yes (`cb10f0c`) |
| `buildProductCopy` no fabricated manufacturer lead | Yes |
| `@clerk/react` imports on tree | **None** |
| `@clerk/clerk-react` | Present in package + components |
| Dirty local `App.tsx` etc. | Present — **excluded** from any deploy |

---

## 4. Staging environment identification (blocker)

### What was inspected (read-only)

| Source | Evidence |
|--------|----------|
| Public `https://samphone.cloud/api/health` | `"environment":"production"`, `catalog_ok:false` |
| Public `https://samphone.eu/cloud-api/health` | `"environment":"production"`, `catalog_ok:true` |
| SSH `samphone-vps` (`72.60.38.143`) | `myapi.service` → `/var/www/myapi`, nginx `samphone.cloud` |
| Same VPS | `samphone-webapi.service` → `/var/www/samphone-main/backend`, nginx `samphone.eu` |
| Env files on VPS | `ENVIRONMENT=production` for both myapi and webapi |
| Staging dirs | `find … *staging*` → **empty** |
| Staging nginx site | **None** |
| Local laptop `backend/.env` | `ENVIRONMENT=development`, `USE_CATALOG_MYSQL=0` — not a real catalogue staging target |
| Vercel CLI | **Logged out**; no local `.vercel/project.json` |
| GitHub homepage hint | `https://samphone-api-server-8bff.vercel.app` (project exists; deploy not authorized without login / staging confirmation) |

### Distinction rule

> Never assume a host is staging based only on hostname or directory name.

**Conclusion:** There is **no conclusively identified staging API or staging database** distinct from production. The only live FastAPI hosts found advertise **`ENVIRONMENT=production`**. Deploying `cb10f0c` to `samphone.cloud` / `samphone.eu` / VPS systemd units would be a **production** change and is **forbidden** by this task’s boundaries.

---

## 5. Deployment risks if we proceeded without a staging target

| Risk | Severity |
|------|----------|
| Treating VPS as “staging” | Would mutate production services |
| Deploying dirty tree | Would ship unrelated auth/admin/payment WIP |
| Redeploying Vercel Production | Would affect public storefront |
| “Fixing” `catalog_ok` on samphone.cloud | Production catalogue change |

---

## 6. Exact deployment plan (blocked — awaiting staging target)

**Intended (when staging exists):**

1. Clean worktree or `git worktree` at `cd5bf94` / `cb10f0c` descendant — no dirty files.  
2. Deploy backend files from that SHA to **staging-only** host.  
3. Backup previous staging SHA + config.  
4. Restart **staging** service only.  
5. Vercel **Preview** (or dedicated staging project) from `main@cd5bf94+`, API origin = staging.  
6. Restore staging MySQL catalogue health.  
7. Run Checks 1–3.

**Current plan:** **STOP.** Do not deploy.

### Missing inputs required to continue

1. Staging API base URL whose health reports non-production (or explicit written designation + separate DB/Redis).  
2. Staging SSH/systemd unit or container identity.  
3. Staging `CATALOG_MYSQL_*` / Redis targets (distinct from production).  
4. Vercel login + confirmation that Preview (or named staging project) is the deploy target — **not** Production alias / `samphone.eu`.  
5. Optional: staging website URL for Check 3.

---

## 7. Rollback baseline (recorded; no changes made)

| Component | Observed before any deploy |
|-----------|----------------------------|
| `origin/main` | `cd5bf94` |
| VPS `/var/www/samphone-main` git | `4ca342d` (older than PDP commits) |
| VPS `/var/www/myapi` | no git metadata |
| Production health | untouched |

---

## Audit verdict

**NOT CLEARED FOR STAGING DEPLOY** — staging target cannot be proven.
