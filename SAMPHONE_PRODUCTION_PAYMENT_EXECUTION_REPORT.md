# Samphone — Production payment cutover execution report

**Date (UTC):** 2026-12-15  
**Authorization:** User `approve` after coordinated A–D + both-API Phase E sequence  
**LIVE_MYSQL (`u552904336_NbzPn`):** **Not touched**

---

## Final pre-cutover backup

| Field | Value |
| --- | --- |
| File | `/root/samphone-db-backups/appdb-u552904336_samappdb-20261215T180407Z.sql.gz` |
| SHA-256 | `e56fc84049cf716f9a68c1e66c944f7fa74c8bdc73cf2f1c68b04b6068976929` |
| Prior reviewed backup (still valid) | `…20261215T172342Z` / `2ca0a3cc…b1f534` |
| verify_ok | True |

---

## Phases A–D (AppDB `u552904336_samappdb`)

| Step | Result |
| --- | --- |
| Dual approval (`APPROVE_PRODUCTION_PAYMENT_MIGRATION=YES` + CLI flag) | Yes |
| Preflight | claims=6, cs=5, pi=1, map 5/5, orders=19 |
| Phase A DDL + backfill | OK |
| Phase B rewrite | 5/5 OK (tags only) |
| Unique indexes | OK |
| Verify | claims=6, cs_pk=0, pi_pk=6, canonical=6, orders=19 |

Stripe map wiped from `/tmp` after success.

---

## Phase E (both APIs)

| API | Path | Port | Cutover |
| --- | --- | --- | --- |
| Mobile | `/var/www/myapi` | `:8000` | `phase_e_stripe_canonical.py` + create_order resolve/reserve + `app_db` `pi_`-only reserve |
| Website | `/var/www/samphone-main/backend` | `:8006` | Same pattern; existing reserve patched to require `pi_` |

Pre-cutover file backups: `/root/samphone-phase-e-backups/20261215T180724Z/`

Services restarted in the same window: `myapi.service`, `samphone-webapi.service`.

---

## Post-cutover verification

| Check | Result |
| --- | --- |
| `:8000` / `:8006` HTTP products | **200 / 200** |
| Historical claims | **6**, all `pi_` PK, **0** `cs_` PK |
| Canonical filled | **6** |
| Claim↔order links | **6** |
| Orders | **19** (unchanged) |
| Unique canonical PI index | Present; duplicate insert → **1062** |
| `reserve_stripe_payment("cs_…")` | **Rejected** on both APIs |
| Duplicate `reserve` same `pi_` | First True / second **False** |

---

## Residual / follow-ups

- Full live card checkout + refund E2E not exercised in this window (no live charge created).
- Wider Samphone launch security items remain out of band.
- After first Phase B commit, recovery is forward-repair or restore from the **180407Z** (or 172342Z) backup — not ad-hoc reverse DDL.

---

## Verdict

**Coordinated cutover COMPLETED** for AppDB A–D + Phase E on `:8000` and `:8006`.  
Payment claims are canonical-`pi_` only at the DB and reservation layer. LIVE catalog DB unchanged.
