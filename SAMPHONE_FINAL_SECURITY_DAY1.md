# SAMPHONE Final Security Launch Sprint — Day 1

**Scope:** Backend / API / Redis / MySQL / infrastructure (read-only for production).  
**Date:** 2026-12-17  
**Baseline:** Stage 2–4E (`f439e1d` review; Stage 4D `181b53a` / `31decc8`).  
**Rules:** No production deploy, DB writes, Nginx/DNS/firewall changes, or session invalidation. Staging/local fixes only.

## Verdict (Day 1 only)

**Critical/High code blockers found and remediated in staging trees** (webapi + myapi).  
**Operational Redis / production network exposure remain unverified** — must not treat Day 1 as launch-ready.

---

## A. API security — findings

### Critical / High (fixed in staging)

| ID | Sev | Finding | Evidence | Fix |
|----|-----|---------|----------|-----|
| D1-H1 | **High** | myapi WP login **password-clobber** — existing app hash overwritten with WP password | `myapi/server.py` login WP branch | Stop writing `hashed_password` on WP login for existing users (match webapi) |
| D1-H2 | **High** | myapi `GET /app/health` **unauthenticated** — DB host/name/counts | `myapi/server.py` | Require `get_current_admin` |
| D1-H3 | **High** | myapi missing **session_security** gates + soft-open admin cache on MySQL quota | `get_current_user` / `get_optional_user` | Port webapi fail-closed + `raise_if_session_security_pending` |
| D1-H4 | **High** | webapi `register_shipment_routes(..., get_owned_order=...)` → **TypeError** (API boot break) | `backend/server.py` vs `shipments_api.py` | Remove unsupported kwarg |
| D1-H5 | **High** | Missing `backend/shipping_rates.py` while `server.py` imports it → **boot break** | import `quote_shipping` | Added server-side `shipping_rates.py` (ES/PT rates + safe fallback) |
| D1-H6 | **High→Med** | myapi admin image upload trusted Content-Type/extension | `POST /admin/products/{id}/image` | Magic-byte `assert_safe_image_bytes` + path resolve |

### Medium

| ID | Sev | Finding | Status |
|----|-----|---------|--------|
| D1-M1 | Medium | Redis `*_REQUIRE_REDIS` unset + `ENVIRONMENT` default `development` enables **memory fallback** for MFA/revoke/reset | Documented; `.env.example` already documents staging flags — **production wiring unverified** |
| D1-M2 | Medium | Authenticated order owner can create DPD shipments + set COD amount | Intentional per existing tests; residual COD-fraud / carrier-cost risk |
| D1-M3 | Medium | myapi public `/health` exposed Stripe/Clerk/DPD config flags | **Fixed** — aligned to minimal webapi probe |
| D1-M4 | Medium | Local MariaDB listens on `*:3306` (this machine) | Local observation only; **production exposure unverified** |

### Low

| ID | Sev | Finding | Status |
|----|-----|---------|--------|
| D1-L1 | Low | `POST /orders/track` helpers incomplete (404 path) | No live PII leak confirmed; finish carefully later |
| D1-L2 | Low | Client-trusted `basePriceCents` on pricing resolve | Display-only; orders recalculate server-side |

### Explicitly checked — no confirmed exploit

- Admin routes require `get_current_admin` (scanned)
- Order GET/cancel ownership scoped by `user_id`
- Profile mass-assign cannot set `role`
- Payment amounts recalculated server-side; Stripe owner checks present
- MFA mint paths use `_issue_app_jwt_or_mfa` (Stage 4D)
- Partob image download allowlists `partob.com/media/`

---

## B. Redis

| Check | Result |
|-------|--------|
| Shared Redis design (prefixes, fail-closed code) | **Pass** (unit + Stage 4D) |
| Staging/prod `ENVIRONMENT` + `*_REQUIRE_REDIS=1` + `*_ALLOW_MEMORY=0` | **Unverified on live hosts** |
| Local webapi `.env` Redis flags | Unset → memory allowed under `ENVIRONMENT=development` |
| Local Redis listen | `127.0.0.1:6379` only (this machine) |
| Redis auth / public exposure on production | **Unverified — STOP (needs read-only prod check)** |

No Redis credentials included in this report.

---

## C. MySQL

| Check | Result |
|-------|--------|
| Parameterized queries on reviewed order paths | **Pass** |
| Cross-customer order access | **Pass** (ownership checks) |
| Local MariaDB bind | `*:3306` on this Mac — **local risk**; prod unknown |
| App DB least privilege / backups | **Unverified on production** |
| Destructive migration tests | **Not run** (no disposable DB prepared this session) |

---

## D. Server / network / Cloudflare

| Check | Result |
|-------|--------|
| Production Ubuntu/SSH/UFW/Nginx/TLS | **Not inspected** (no prod access per rules) |
| Cloudflare WAF / bot / origin lock | **Unverified** — do not assume active |
| Local listen sample | Redis localhost; MariaDB all interfaces |

Required before launch (read-only prod checklist — human): confirm Redis not public, MySQL not public, Cloudflare origin restricted, `ENVIRONMENT=production|staging` + REQUIRE flags set on **both** API workers.

---

## Fixes implemented (staging / local)

### webapi (`samphone-main`)
- Removed `get_owned_order=` from `register_shipment_routes` call.
- Added `backend/shipping_rates.py` so API imports/boot.
- Day-1 regression tests: `backend/tests/test_day1_security_remediation.py`.

### myapi (`/Users/yugrajsingh/Downloads/myapi` — **not a git repo**)
- WP login no longer overwrites `hashed_password`.
- `/app/health` admin-only; `/health` stripped of integration inventory.
- Session-security pending enforced; admin cache fails closed on quota.
- Upload magic-byte validation via `assert_safe_image_bytes`.
- Tests: `tests/test_day1_security_remediation.py`.

**myapi SHA-256 after Day 1 fixes (packaging note — no git remote):**

| File | SHA-256 |
|------|---------|
| `server.py` | `f275faf02ba26238356a53089c17d8724257d56d1659268334a2df1eb4d7c55d` |
| `security_hardening.py` | `3ab63edc2c1226eefb0619293c170910175d3234dbaac55b8cf7434462dd9ae7` |
| `tests/test_day1_security_remediation.py` | `f7316dc0e1b0a696aba1f1c1284dfe23b4eb0455941250009ee5af16c22fbc38` |

---

## Tests (actual)

```text
webapi:  pytest tests/test_day1_security_remediation.py  → 3 passed
myapi:   pytest tests/test_day1_security_remediation.py  → 6 passed
webapi:  import server (with JWT_SECRET)                 → boot import ok
```

Stage 2–4E full suite **not re-run end-to-end on Day 1** (deferred to Day 3). Targeted auth Stage 4D previously green in Stage 4E review.

---

## Remaining risks (carry to Day 2/3)

1. **Production Redis REQUIRE / shared topology** unverified.  
2. **Production MySQL/Redis/network exposure** unverified.  
3. **Cloudflare** unverified.  
4. **myapi still unversioned** — packaging lineage blocker (Stage 4E R8).  
5. Customer-created DPD COD shipments (Medium).  
6. Incomplete public order track implementation.  
7. Disposable backup/restore not executed (Day 3).

---

## STOP

Day 1 complete. **No production changes. No deploy.**  
Await Day 2 (website / Android / Stripe / Clerk / CTT-DPD) after human acknowledgment.
