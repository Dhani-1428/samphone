# SAMPHONE Stage 3A — VAT / VIES independent security review

**Scope:** staging / local review + hardening only.  
**Not done:** production deploy, production DB writes, live VIES against prod.

**Baselines:** Stage 2B `staging-auth-stage2b-412be5d` · Stage 3 `9b1fd53`

## Verdict

Stage 3A **passes staging security review** after hardening. Production remains **not approved**.

| Area | Result |
|------|--------|
| VAT change after verify | **Fixed** — normalized compare; approved dealers demoted to pending |
| Duplicate override | Admin-only + security log + `vat_verification_events` audit |
| VIES fail-safe | Empty/malformed/fault/timeout → unavailable (never valid) |
| Clerk sync / profile bypass | Re-verify on change; WP B2B VAT gated; personal NIF normalized only |
| Existing wholesale retention | Same VAT no-op; identity change clears wholesale |
| Concurrent same-VAT claim | Process + Redis claim lock → 409 |
| Disposable migration | SQL up/down paired; live rehearsal script (opt-in) |
| Tests | **11/11 Stage 3A** · **62/62** combined (2+2A+2B+3+3A) |

## Findings

| ID | Sev | Finding | Resolution |
|----|-----|---------|------------|
| V1 | high | Profile/clerk could keep `wholesaleStatus=approved` after changing to a different VAT | Demote to pending + clear `isWholesale` on normalized VAT identity change |
| V2 | high | Concurrent register/profile could both pass duplicate check before insert | `acquire_vat_claim_lock` (memory + Redis NX) |
| V3 | medium | WP login copied `vatNumber` onto accounts without verification | B2B path runs `_run_vat_verification`; personal stores format status only |
| V4 | medium | Admin `override_vat_check` logged to app log only | Also writes `admin_override_approve` audit event |
| V5 | medium | VIES empty / SOAP fault could be ambiguous | Fail closed → `available=False` |
| V6 | low | Claim lock logged while holding `_MEM_LOCK` → deadlock | Log after release; fixed in 3A |
| V7 | info | PT website approval sync can still promote EU wholesale | Intentional cross-site sync; not Stage 3 inventing approval from VAT |

## Review answers

1. **Change verified VAT without re-verify?** No for business accounts — normalized change triggers VIES/format again. Cosmetically identical strings (`PT 502…` vs `PT502…`) are not a change.
2. **Duplicate overrides?** Only `get_current_admin` + `override_vat_check`; audited.
3. **VIES errors?** Timeout / HTTP / empty / malformed / fault → unavailable; never grants wholesale.
4. **Clerk/profile bypass?** Business VAT changes must pass verification; approved dealers are demoted on identity change.
5. **Existing wholesale retained incorrectly?** Only when VAT identity unchanged. New accounts still need admin approve.
6. **Concurrent same VAT?** 409 while claim lock held; duplicate detection remains for completed rows.

## Migration / rollback

| File | Purpose |
|------|---------|
| `backend/migrations/stage3_vat_verification.sql` | Additive up |
| `backend/migrations/stage3_vat_verification_rollback.sql` | Drop Stage 3 only |
| `backend/scripts/stage3a_disposable_migrate.py` | Opt-in disposable MySQL up→down→destroy |

```bash
# Disposable only — never production
STAGE3A_DISPOSABLE_MYSQL=1 DB_HOST=... DB_USER=... DB_PASSWORD=... \
  python backend/scripts/stage3a_disposable_migrate.py
```

Local rehearsal without credentials: script prints `skipped` + validates SQL pairing (default).

## Production gate

**Do not deploy.** Still need:
- Explicit packaging approval for auth 2/2A/2B + VAT 3/3A
- Staging VIES soak against real EU test numbers
- Disposable migrate rehearsal against a Hostinger-like MySQL clone
- Frontend surfacing of `vat_verification_failed` / demotion messaging

## Files touched in 3A

- `backend/vat_verification.py` — locks, demote helpers, VIES fail-closed, override audit
- `backend/server.py` — profile / clerk-sync / WP / approve wiring
- `backend/migrations/stage3_vat_verification*.sql`
- `backend/scripts/stage3a_disposable_migrate.py`
- `backend/tests/test_vat_verification_stage3a.py`
