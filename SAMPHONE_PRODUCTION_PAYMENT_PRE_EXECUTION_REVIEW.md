# Samphone — Production payment migration pre-execution review

**Date (UTC):** 2026-12-15  
**Scope:** Read-only checks only. **No production DDL/DML. No deploy. No service restart.**  
**Overall:** **READY FOR EXECUTION APPROVAL WITH CONDITIONS** — not launch-ready; not auto-executed.

---

## 1. Fresh backup filename + SHA-256

| Field | Value |
| --- | --- |
| File | `/root/samphone-db-backups/appdb-u552904336_samappdb-20261215T172342Z.sql.gz` |
| Sidecar SHA-256 | `2ca0a3ccf39f7a62d19159628314f8c7ad8b9fe6cec1e9fa66d8274a26b1f534` |
| Recomputed SHA-256 | **Match** |
| gzip -t | **OK** |
| Newest AppDB dump | **This file** (newer than 2026-12-07 dumps) |

**PASS**

---

## 2. Live schema vs migration package

| Check | Live now | Package expects pre-exec |
| --- | --- | --- |
| AppDB | `u552904336_samappdb` | Same |
| Claim columns | `payment_id,user_id,status,order_id,created_at,updated_at` | Same (no canonical cols yet) |
| Claim indexes | PRIMARY, user, status | Same |
| `orders.stripe_payment_intent_id` | Present | Present |
| `orders.stripe_checkout_session_id` | **Absent** | Added in Phase A |
| Claims | **6** (5 `cs_` / 1 `pi_`) | Same |
| Claim→order links | **6/6** | Preserve |
| Orders | **19** | Preserve |

Package DDL/orchestrator matches this shape. Blind re-run after partial apply is refused by orchestrator (`COLUMNS_ALREADY_PRESENT`).

**PASS** (schema review)

---

## 3. Five Checkout Sessions → PaymentIntents (Stripe re-retrieve)

Read-only Stripe retrieve of the five mapped sessions (full ids only in gitignored map; wiped from VPS `/tmp` after run).

| # | CS tag | PI tag | Session | PI | Amount | Refunded | Map match |
| ---: | --- | --- | --- | --- | ---: | ---: | --- |
| 1 | `0a2bb65367` | `94dc0d1558` | complete/paid | succeeded | 165000 | 0 | Yes |
| 2 | `0f82c81587` | `47dc7066b6` | complete/paid | succeeded | 165000 | 0 | Yes |
| 3 | `d759a63849` | `fb19d0b5e3` | complete/paid | succeeded | 169900 | 0 | Yes |
| 4 | `9e03b8fa28` | `03156955d1` | complete/paid | succeeded | 165000 | 0 | Yes |
| 5 | `7768219e81` | `205ff7fd98` | complete/paid | succeeded | 101144 | 0 | Yes |

**MISMATCHES: 0** → **PASS**

Orchestrator stops if any mapped `cs_` is missing on DB, Phase B row misses, or final verify ≠ 6/`pi_` PK.

---

## 4. Stop-on-failure behavior (package)

| Guard | Present |
| --- | --- |
| Dual production approval (CLI + env) | Yes |
| Refuses non-AppDB / LIVE targets | Yes |
| Preflight requires claims=6, cs=5, pi=1, all map CS present | Yes |
| Per-row Phase B transaction + rollback on miss | Yes |
| Refuses if canonical columns already exist | Yes |
| Verify requires cs_pk=0, pi_pk=6, canonical=6 | Yes |

**PASS** (controls)

---

## 5. Six claims + order relationships

| Metric | Live |
| --- | --- |
| Claims | 6 |
| With `order_id` | 6 |
| CS↔order (cs_ PK) | 5 |
| Existing pi_ claim linked | 1 |

Scratch migprep rehearsal previously proved cardinality stays 6 after rewrite.

**PASS** (baseline intact)

---

## 6. API compatibility (critical condition)

Two live APIs:

| API | Process | Role |
| --- | --- | --- |
| Website | `samphone-webapi` `:8006` | samphone.eu `/cloud-api` |
| Mobile | `myapi` `:8000` | samphone.cloud |

### Website (`:8006`) — live code

- Calls `reserve_stripe_payment(pay_id, …)` with the **client-submitted** id.
- **No** `resolve_canonical_payment` on the live VPS tree.
- `reserve_stripe_payment` does **not** require `pi_` prefix (accepts `cs_`).

### Mobile (`:8000`) — live code

- `data_store.reserve_stripe_payment` exists, but **`app_db.reserve_stripe_payment` is missing** on VPS myapi.
- `payment_integrity` module **missing** on VPS myapi (import fails).
- Local Phase 1K cutover (resolve + `pi_`-only reserve) is **not deployed** to either live tree.

### Implication

A **database-only** migration is **not** application payment-safe:

- After Phase B, historical rows are `pi_` PKs (good).
- Until app cutover, website can still insert **new** `cs_` claim PKs.
- MariaDB unique index on `canonical_payment_intent_id` allows multiple `NULL`s, so new `cs_` rows without canonical fill are **not** blocked by that index alone.

**Condition for execution:** plan a **same-window** (or immediately following) deploy of Phase 1K-compatible code on **both** website and mobile APIs so all new claims use canonical `pi_` only. Do **not** treat DB migration alone as completing payment security.

**API compatibility today:** **FAIL / NOT DEPLOYED** (blocker for “migration = done”; not a blocker for preparing the DB step if app deploy is explicitly sequenced as Phase E in the same change window).

---

## 7. Rollback + unsafe reverse point

Documented in `scripts/payment_migration_package/99_rollback.md`.

| Point | Reversibility |
| --- | --- |
| Before any DDL | Safe stop |
| After Phase A only (columns added, no PK rewrite) | Columns can be dropped if app unused |
| **After first successful Phase B commit** | **Unsafe to reverse by hand** — prefer restore from verified backup `…20261215T172342Z` |
| After unique indexes | Drop indexes, then restore if Phase B applied |

**PASS** (documented). Unsafe point: **first Phase B commit**.

---

## Decision matrix

| # | Condition | Result |
| ---: | --- | --- |
| 1 | Backup filename + SHA-256 | **PASS** |
| 2 | Package vs live schema | **PASS** |
| 3 | Stripe CS→PI remapping | **PASS** (0 mismatches) |
| 4 | Stop on mapping/cardinality/uniqueness failure | **PASS** (orchestrator) |
| 5 | Six claims + order links intact pre-exec | **PASS** |
| 6 | Both APIs compatible with migrated schema **as deployed today** | **FAIL** — Phase 1K not on VPS |
| 7 | Rollback + unsafe point documented | **PASS** |

### Verdict

**Do not execute blindly.**

**Authorized next step when you explicitly approve:**

1. **Production DB migration** (Phases A–D) using this package + backup `…20261215T172342Z` / SHA-256 above, **and**  
2. **Immediate Phase E** deploy of `pi_`-only claim cutover to **website (`:8006`) and mobile (`:8000`)**, then  
3. Phase F duplicate-payment / checkout tests.

If you approve **DB-only** without app deploy, record that new `cs_` claims can still be written until Phase E — that is an accepted interim risk, not full payment safety.

---

## Explicit non-actions this review

- No production SQL  
- No LIVE changes  
- No service restarts  
- No application deploy  

**Samphone is closer, not launch-ready.**
