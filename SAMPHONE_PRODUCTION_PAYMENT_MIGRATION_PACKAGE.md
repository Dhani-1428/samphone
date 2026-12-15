# Samphone — Production Stripe PaymentIntent migration package

**Status:** PREPARED — **not executed on production**  
**Date (UTC):** 2026-12-15  
**Prerequisite gates:** Fresh AppDB backup **PASS** · Clean restore **PASS** (`SAMPHONE_PAYMENT_MIGRATION_GATE.md`)

This package prepares the production cutover. It does **not** authorize execution.

---

## What this unlocks / does not unlock

| Unlocks | Does not authorize |
| --- | --- |
| Documented production migration sequence | Running DDL/DML on `u552904336_samappdb` |
| Scratch-rehearsable orchestrator | LIVE database changes |
| Rollback + verification checklists | Service restarts / app deploy |
| Request path for separate execution approval | Automatic migration |

---

## Live baseline (read-only, 2026-12-15)

| Metric | Value |
| --- | --- |
| AppDB | `u552904336_samappdb` |
| `stripe_payment_claims` columns | `payment_id`, `user_id`, `status`, `order_id`, `created_at`, `updated_at` |
| Claims | **6** (5 `cs_` PK + 1 `pi_` PK) |
| Each claim has `order_id` | **Yes** |
| `orders.stripe_payment_intent_id` populated | **6** |
| Canonical PI columns | **Absent** |
| Unique canonical PI index | **Absent** |

### Historical CS → PI map (tags only)

Full ids live only in gitignored `.scratch-restore/phase1j_stripe_map.json`.  
Live claim fingerprints still match all five Phase 1J CS tags (**verified 2026-12-15**).

| # | CS tag | PI tag | Amount (cents) | PI status | Refunded |
| ---: | --- | --- | ---: | --- | ---: |
| 1 | `0a2bb65367` | `94dc0d1558` | 165000 | succeeded | 0 |
| 2 | `0f82c81587` | `47dc7066b6` | 165000 | succeeded | 0 |
| 3 | `d759a63849` | `fb19d0b5e3` | 169900 | succeeded | 0 |
| 4 | `9e03b8fa28` | `03156955d1` | 165000 | succeeded | 0 |
| 5 | `7768219e81` | `205ff7fd98` | 101144 | succeeded | 0 |

Before production execution: **re-retrieve** all five Checkout Sessions from Stripe (read-only) and refuse if any session is not `complete`/`paid`, PI not `succeeded`, refunded, or PI tag mismatch.

---

## Preservation semantics

**Preserve all six claims and order relationships** means:

- Claim **cardinality stays 6** throughout.
- Every historical payment remains linked to its order.
- Session ids are retained on `checkout_session_id` / `submitted_payment_id` / `orders.stripe_checkout_session_id`.
- The single existing `pi_` claim is annotated, not deleted.

Phase B **replaces** each `cs_` primary key with its canonical `pi_` primary key inside a **per-row transaction** (INSERT `pi_` → UPDATE order → DELETE `cs_`). This is the Phase 1J-proven shape. It is **not** a bulk delete of history.

---

## Execution sequence (when separately approved)

### 0. Freeze / prep

1. Confirm fresh backup still valid (`…20261215T172342Z` or newer).  
2. Stripe re-retrieve map (read-only) → refresh gitignored map if tags still match.  
3. Maintenance window; no parallel claim-writing deploys.  
4. Dual approval: CLI `--i-approve-production-payment-migration` **and** env `APPROVE_PRODUCTION_PAYMENT_MIGRATION=YES`.

### 1. Phase A — additive DDL

File: `scripts/payment_migration_package/01_phase_a_additive.sql`

- Add `canonical_payment_intent_id`, `checkout_session_id`, `submitted_payment_id` to claims.  
- Add `orders.stripe_checkout_session_id`.  
- Backfill five `cs_` rows with canonical `pi_` + session.  
- Set `canonical_payment_intent_id = payment_id` on the existing `pi_` row.

### 2. Phase B — per-row rewrite (5×)

Orchestrator: `scripts/payment_migration_package/migrate_payment_claims.py`

For each mapped row, one transaction:

1. `SELECT … FOR UPDATE` on `cs_` claim  
2. `INSERT` claim keyed by `pi_` (copy user/status/order; set canonical + session columns)  
3. `UPDATE orders` SET `stripe_payment_intent_id=pi_`, `stripe_checkout_session_id=cs_`  
4. `DELETE` `cs_` claim  
5. `COMMIT` (or `ROLLBACK` on any miss)

After 5/5: claims still **6**, all PK prefix `pi_`.

### 3. Unique constraints

File: `scripts/payment_migration_package/03_unique_indexes.sql`

- `uq_stripe_claims_canonical_pi` on `stripe_payment_claims(canonical_payment_intent_id)`  
- `uq_orders_canonical_pi` on `orders(stripe_payment_intent_id)`  
- `uq_orders_checkout_session` on `orders(stripe_checkout_session_id)`  

These make concurrent duplicate payments fail with MySQL/MariaDB **1062**.

### 4. Post-migration verification

File: `scripts/payment_migration_package/04_verify.sql` plus application probes (after Phase 1K deploy, separate approval):

| Check | Expect |
| --- | --- |
| Claims total | 6 |
| `cs_` PK remaining | 0 |
| `pi_` PK | 6 |
| Canonical set | 6 |
| Orders total | unchanged (19 at package time) |
| Duplicate canonical / order PI / order CS | 0 rows |
| Concurrent duplicate claim | 1 winner / N×1062 |

### 5. Application cutover (separate deploy approval)

Phase 1K code already prepared locally: claim **only** by canonical `pi_`; store `cs_` as audit.  
**Do not deploy app cutover before Phase B + unique indexes**, or a resolved `pi_` can double-claim against a leftover `cs_` PK.

---

## Rollback

See `scripts/payment_migration_package/99_rollback.md`.

| Stage | Action |
| --- | --- |
| Pre-DDL | Stop |
| Phase A only | DROP additive columns (if app unused) |
| After Phase B | Prefer restore from verified AppDB backup (Wordfence schema-only filter) |
| After indexes | DROP unique indexes, then Tier 1/2 |

---

## Concurrency / duplicate-payment safety

Proven on `scratch_samphone_1j_rehearsal` (2026-12-15 re-check):

- Unique index on canonical PI  
- 12-thread concurrent insert of same canonical PI → **1** success / **11**× `1062`  
- Baseline six claims preserved on control DB  

Production inherits the same DB constraint after Step 3.

---

## Package files

| Path | Role |
| --- | --- |
| `SAMPHONE_PRODUCTION_PAYMENT_MIGRATION_PACKAGE.md` | This document |
| `scripts/payment_migration_package/01_phase_a_additive.sql` | Additive DDL |
| `scripts/payment_migration_package/03_unique_indexes.sql` | Uniqueness |
| `scripts/payment_migration_package/04_verify.sql` | Read-only verifies |
| `scripts/payment_migration_package/99_rollback.md` | Rollback tiers |
| `scripts/payment_migration_package/migrate_payment_claims.py` | Orchestrator (scratch / dual-approved prod) |
| `.scratch-restore/phase1j_stripe_map.json` | Full CS/PI map (**gitignored**) |

### Orchestrator usage (scratch)

```bash
export SCRATCH_DB_PASSWORD=…
python3 scripts/payment_migration_package/migrate_payment_claims.py \
  --mode preflight \
  --map .scratch-restore/phase1j_stripe_map.json \
  --dest-db scratch_samphone_migprep_YYYYMMDD \
  --password-env SCRATCH_DB_PASSWORD
```

Production mode refuses unless both approval gates are set and `--dest-db=u552904336_samappdb`.

---

## Scratch package rehearsal (2026-12-15)

| Item | Result |
| --- | --- |
| Source clone | `scratch_samphone_fresh_wf_20261215` → `scratch_samphone_migprep_20261215` |
| Orchestrator | `migrate_payment_claims.py --mode scratch-rehearse` |
| Phase A / B / indexes | **OK** (5/5 CS→PI rewrites) |
| Verify | claims=6, cs_pk=0, pi_pk=6, canonical=6, orders=19 |
| Production | **Untouched** |

---

## Residual limitations (out of band)

- 12 Wordfence binary tables remain schema-only in clean restores (separate recovery limitation).  
- LIVE_MYSQL (`u552904336_NbzPn`) is out of scope.  
- Mobile/website app cutover is Phase 1K — separate deploy approval after this DDL.

---

## Pre-execution review

See `SAMPHONE_PRODUCTION_PAYMENT_PRE_EXECUTION_REVIEW.md` (2026-12-15):

- Backup filename + SHA-256 **PASS**
- Live schema match **PASS**
- Stripe CS→PI remapping **PASS** (0 mismatches)
- Live APIs **not** yet Phase 1K-compatible on VPS → DB migration alone ≠ payment-safe

## Approval request (execution)

Reply explicitly if you authorize production execution, for example:

> I approve production payment migration on `u552904336_samappdb` using backup `appdb-u552904336_samappdb-20261215T172342Z.sql.gz` (SHA-256 `2ca0a3cc…b1f534`): Phase A → Phase B (5 rows) → unique indexes → verify, followed immediately by Phase 1K app deploy on website `:8006` and mobile `:8000`. No LIVE changes.

Until that message: **no production payment SQL.**
