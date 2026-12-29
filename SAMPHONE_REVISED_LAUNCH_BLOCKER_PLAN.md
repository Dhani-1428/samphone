# SAMPHONE revised launch blocker plan

**Date (UTC):** 2026-12-29  
**Decision:** **NO-GO**  
**Mode:** Inspect and plan only. Full security audit was not repeated.

No production deploy, DNS change, SSH change, backup install, Clerk domain removal, mobile authentication change, customer-data change, or database migration was made.

The original `SAMPHONE_PRODUCTION_LAUNCH_PLAN.md`, `SAMPHONE_FINAL_LAUNCH_GO_NO_GO.md`, and `SAMPHONE_ROLLBACK_PLAN.md` files were locked by macOS in this session. The revised text is in:

- `SAMPHONE_PRODUCTION_LAUNCH_PLAN_REVISED.md`
- `SAMPHONE_FINAL_LAUNCH_GO_NO_GO_REVISED.md`
- `SAMPHONE_ROLLBACK_PLAN_REVISED.md`

Companion evidence: `SAMPHONE_FINAL_SECURITY_REPORT.md`, `SAMPHONE_EU_CLERK_REMOVAL_AUDIT.md`, `SAMPHONE_SECURITY_REMEDIATION_REPORT.md`.

---

## Business decision

Investigate removal of unused EU Clerk integration. Do **not** repair `clerk.samphone.eu` certificates as the next task.

Keep `clerk.samphone.cloud` and mobile authentication.

---

## Priority 1 — Can EU Clerk be retired safely?

**Not yet.**

Re-verified 2026-12-29 ~18:18 UTC:

- Live login is email/password. Invalid login returns 400.
- Homepage loads Clerk stubs, not the Clerk SDK.
- Website API issuer is still `https://clerk.samphone.eu`.
- Website API systemd fallback is still `https://positive-perch-42.clerk.accounts.dev`.
- Website `/auth/clerk-sync` is live and rejects a dummy token with 401.
- Live account chunk still contains Clerk sync helpers.
- Both API publishable keys still decode to host `clerk.samphone.eu`.
- App API issuer remains `https://clerk.samphone.cloud`.
- `clerk.samphone.cloud` TLS and JWKS work.
- `clerk.samphone.eu` and `accounts.samphone.eu` TLS still fail.
- `accounts.samphone.eu` had no current code reference; DNS remains.

Shopper login does not use Clerk. The website API still depends on the EU Clerk issuer. Domain retirement stays blocked until the production mobile Frontend API host is confirmed and a website-API-only decoupling is approved and proven.

Do not repair EU Clerk TLS unless a later proof shows those domains are still required.

---

## Revised required order

| Priority | Task | Current state |
|---|---|---|
| 1 | Verify whether EU Clerk can safely be retired | Investigated. **Not safe to retire yet** |
| 2 | Secure non-root SSH, prove access before changing root login | Still root-only. Empty sudo group. No UID ≥ 1000 users |
| 3 | Encrypted scheduled backups, independent storage, restore test | Latest dump 25 December 2026. No dump cron. Gzip, not encrypted. Gate C still PASS |
| 4 | Live website API stock, memory fallback, DPD duplicate prevention | Still clamp, still `USE_MEMORY=1`, create path still does not reuse an existing shipment |
| 5 | Durable Stripe webhook protection on both APIs | Unsigned webhooks rejected. Live handlers still older safety-net path |
| 6 | Staging auth, payments, and DPD | Not run. No public staging host found |
| 7 | Signed Android and iOS security and release testing | Not built |

Also still open: password-reset API 404, CAPTCHA off, legal copy, OS updates, Fail2ban, APIs running as root, public indexing blocked.

---

## Actions requiring separate approval

1. Confirm the production Android/iOS Clerk publishable-key / Frontend API host.
2. Website-API-only change that stops depending on `clerk.samphone.eu`, without touching `samphone.cloud`.
3. Clerk Dashboard retirement of `clerk.samphone.eu` and `accounts.samphone.eu`, only after item 1 proof.
4. DNS changes.
5. Create a non-root sudo SSH administrator and prove access.
6. Disable root SSH login, only after item 5 proof and console recovery.
7. Install encrypted scheduled backups and independent storage.
8. Take a fresh production dump.
9. Isolated restore of that newer dump. Never onto live AppDB.
10. Staging deploy of website API stock / memory / DPD fixes.
11. Live surgical website API deploy of those fixes.
12. Staging Stripe test-mode replay of durable webhook protection.
13. Live Stripe integrity deploy on both APIs.
14. Staging authentication, payment, and mocked DPD tests that use test accounts.
15. Password-reset API repair.
16. Signed Android and iOS builds.
17. Store submission.
18. Frontend publish, only with a named `FRONTEND_DEPLOY_LOCK` override.
19. Public indexing / robots Allow.
20. 249-agent review or OSV scan.
21. CAPTCHA enforcement or signed accepted risk.
22. Owner-supplied legal copy.

Not approved: production mutation, DNS, deploy, customer-data changes, migrations, Clerk domain removal, mobile auth changes.

---

## Next approval needed

Confirm the production mobile Clerk Frontend API host, then approve a website-API-only EU Clerk decoupling plan. Do not retire Clerk domains, change DNS, or repair `clerk.samphone.eu` certificates in that step.

After that proof, the next production approvals are non-root SSH, then encrypted backups.

Coordinated launch of `samphone.pt`, `samphone.eu`, Android, and iPhone remains **NO-GO**. Existing products, stock, customer accounts, and orders were preserved.
