# SAMPHONE Stage 3 — VAT / NIF / VIES verification

**Scope:** local / staging code only.  
**Not done:** production deploy, production DB writes, mass logout.

**Baseline preserved:** git tag `staging-auth-stage2b-412be5d` (Stage 2B reviewed staging result).

## Verdict

Stage 3 implements layered business-tax verification for wholesale applications.

**Production: not approved.**

## Core product rule

| Layer | Meaning | Grants wholesale? |
|-------|---------|-------------------|
| Format + checksum | Syntactic NIF/VAT validity | **No** |
| VIES `valid=true` | EU registry reports the number as registered | **No** (still needs admin approve) |
| VIES unavailable / timeout | Soft state — format may still be OK | **No** |
| Admin `wholesaleStatus=approved` | Human approval after review | **Yes** (pricing gate) |

A valid Portuguese NIF format does **not** prove an active VAT-registered business or wholesale entitlement.

## What was built

1. **Portuguese NIF** — 9-digit mod-11 checksum + first-digit rules; bare NIF accepted as `PT…`
2. **EU VAT formats** — country-specific patterns/checksums for common markets (PT, ES, FR, DE, IT, NL, BE, IE, …) plus generic EU fallback
3. **VIES `checkVat`** — SOAP client with timeout; failures → `vies_unavailable` (never treated as valid)
4. **Duplicate VAT detection** — normalized match across users → manual review / approve override
5. **Verification status + audit history** — user fields + `vat_verification_events` (+ in-memory audit for tests)
6. **Wholesale gate** — register / profile / clerk-sync reject `format_invalid` / `vies_invalid`; admin approve blocked for unsafe states unless `override_vat_check`
7. **Safe VIES handling** — timeouts/HTTP/XML errors → unavailable; injectable responses for staging tests

## Status values

`unverified` · `format_invalid` · `format_valid` · `vies_valid` · `vies_invalid` · `vies_unavailable` · `duplicate_detected` · `manual_review`

## API (staging)

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/auth/vat/validate` | Format (+ optional VIES); `grantsWholesale` always false |
| GET | `/auth/vat/status` | Stored status for current user |
| GET | `/admin/vat/{user_id}/history` | Audit events |
| POST | `/admin/wholesale/{id}/approve` | Requires VAT gate; `override_vat_check` for reviewed exceptions |

## Env

```
VAT_VERIFICATION_ENABLED=1
VAT_VIES_ENABLED=1
VAT_VIES_TIMEOUT_SEC=8
VAT_REQUIRE_VIES_FOR_APPROVE=0   # soft default
```

## Tests

| Suite | Result |
|-------|--------|
| Stage 3 VAT/VIES | 13/13 |
| Stage 2 + 2A + 2B | 38/38 |
| **Combined auth+VAT** | **51/51** |

## Files

| Path | Change |
|------|--------|
| `backend/vat_verification.py` | NEW — format, VIES, gates, audit |
| `backend/server.py` | register / profile / clerk-sync / approve / endpoints |
| `backend/app_db.py` | additive columns + events table + duplicate lookup |
| `backend/data_store.py` / `memory_store.py` | persistence helpers |
| `backend/wholesale.py` | admin list includes VAT status fields |
| `backend/tests/test_vat_verification_stage3.py` | NEW |
| `backend/.env.example` | Stage 3 knobs |
| `myapi/vat_verification.py` | module parity |

## Production gate

- Do **not** deploy until auth (2/2A/2B) + Stage 3 packaging is explicitly approved
- Schema changes are additive `ensure_schema` only — not applied to production by this work
- Live VIES calls should be exercised in staging against known test numbers before any prod cutover

## Remaining / follow-ups

- Full myapi route parity for `/auth/vat/*` and approve override (module + tests synced; wire routes when myapi staging is next)
- Frontend RegisterBusiness can surface `vat_verification_failed` / status chips
- Optional: queue async VIES refresh jobs for `vies_unavailable` rows
