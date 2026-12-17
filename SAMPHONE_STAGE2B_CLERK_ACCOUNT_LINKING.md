# SAMPHONE Stage 2B — Clerk account-linking security

**Scope:** local / staging code only.  
**Not done:** production deploy, mass logout, production DB writes, cache flush.

## Verdict

Stage 2B closes the residual Stage 2A finding (C2): the temporary Clerk B2C guest allowlist could remap a Clerk identity onto a different Samphone inbox and issue a JWT when that inbox was already `email_verified=1`.

**Recommendation:** Stage 2B passes staging review. Production still not approved until auth packaging (2 → 2A → 2B) is explicitly signed off. Next feature track: Stage 3 VAT / VIES.

## Critical finding (confirmed)

| ID | Severity | Issue |
|----|----------|--------|
| L1 | **Critical → fixed** | `POST /auth/clerk-sync` called `guest_allowlist_match`, then `email = guest["email"]`. A Clerk session with a synthetic `*@phone.users.samphone.cloud` email (or verified phone matching the allowlist) could open the allowlisted real inbox. If that row was already email-verified, `_issue_app_token_or_verification` issued a normal app JWT **without** Clerk owning that email. |
| L2 | **High → fixed** | Same remap path forced `accountType=b2c` and cleared wholesale fields on the target row — privilege demotion / data corruption of legitimate dealers. |
| L3 | **High → fixed** | `guest_allowlist_match` accepted **body.phone** for synthetic-email users, so a caller-supplied phone could select an allowlist row. |
| L4 | **Medium → fixed** | No permanent `clerk_id ↔ email` binding; one Clerk identity could later attach to another inbox after an email change in Clerk. |
| L5 | **Medium → fixed** | Concurrent `clerk-sync` races on the same identity/inbox were unsynchronized. |

## Investigation answers

1. **Endpoints that could remap email after Clerk auth**
   - `POST /auth/clerk-sync` (primary) — **fixed**
   - `_clerk_admin_row` (admin user merge display) — remap removed
   - Password `/auth/login` guest match does **not** remap; it only adjusts rate limits for known guest emails

2. **Clerk ↔ Samphone ID association**
   - Previously: email only (no durable `clerk_id` on users)
   - Now: Redis binding `samphone:clerklink:clerk:{id}` ↔ `email:{inbox}` plus optional `users.clerk_id` (additive schema)

3. **Different Clerk identity claiming an existing account**
   - Blocked when email already bound to another `clerk_id` (403)

4. **Email changes bypassing ownership**
   - Body email mismatch still 400 (2A)
   - After bind, same `clerk_id` with a new primary email is rejected (403) until ops rebind

5. **Guest → privileged**
   - Guest hint never grants wholesale/admin
   - Guest updates on existing business/admin rows are skipped (preserve wholesale)

6. **Synthetic phone emails for takeover**
   - Never auto-verify; force OTP path; never remap onto a real allowlisted inbox under strict policy

7. **Verified primary email required for linking JWT**
   - Auto-verify + JWT only when Clerk `verification.status=verified` and account email == Clerk email
   - Synthetic / remapped (legacy) → OTP

8. **Concurrent linking**
   - Short-lived Redis/memory locks per clerk id + email (409 if busy)

## Secure policy (implemented)

`CLERK_ACCOUNT_LINKING_POLICY=strict` (default):

- Never trust frontend email as identity proof
- Account key = Clerk-derived email only (verified primary or synthetic placeholder)
- Guest allowlist may hint B2C for that same inbox; **never** rewrite the inbox
- Bind clerk_id permanently; block duplicate identity and silent reassignment
- Preserve wholesale/admin on existing rows
- Security logs redact inbox local-parts; never log tokens

Emergency only: `CLERK_ACCOUNT_LINKING_POLICY=legacy` restores remap (logged).

## Tests

| Suite | Result |
|-------|--------|
| Stage 2 email verification | 14/14 |
| Stage 2A hardening | 12/12 |
| Stage 2B account linking | 12/12 |
| **Combined** | **38/38** |

Stage 2B coverage: matching verified email, mismatched body email, unverified email, existing-account takeover via guest remap, duplicate Clerk identity, concurrent linking, guest conversion (wholesale preserved), email change after linking, synthetic phone, body.phone ignored, silent reassign.

## Files

| Path | Change |
|------|--------|
| `backend/clerk_account_linking.py` | New linking policy module |
| `backend/server.py` | `clerk-sync` uses LinkDecision; no remap |
| `backend/security_hardening.py` | `guest_allowlist_match` ignores body.phone |
| `backend/app_db.py` | Optional `users.clerk_id` |
| `backend/tests/test_clerk_account_linking_stage2b.py` | New |
| `backend/.env.example` | Stage 2B env knobs |
| `myapi/*` | Parity |

## Production gate

- **Not approved for production**
- No mass logout performed
- Schema ALTER is additive and only runs when app MySQL `ensure_schema` is used locally/staging
- Remove or empty `TEMPORARY_CLERK_B2C_LOGINS` when phone-shopper Clerk metadata is cleaned up

## Next

Stage 3 — VAT verification (NIF / EU VAT / VIES / wholesale gate). Keep production untouched until auth stages are signed off.
