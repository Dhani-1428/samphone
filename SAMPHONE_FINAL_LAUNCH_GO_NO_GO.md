# Samphone final launch — GO / NO-GO

**Assessment date (UTC):** 2026-12-29 evening, revised launch order  
**Decision:** **NO-GO**

Website, Android, and iPhone must pass together. A healthy homepage or a local source patch is not a launch pass.

This pass changed no production data, DNS, SSH, frontend, backups, Clerk domains, or store listings. The full security audit was not repeated.

---

## Scorecard

| # | Criterion | Result | Class |
|---|---|---|---|
| 1 | Gate C isolated restore | **MET**. Preserved 2026-12-29 proof. 157 tables, 1,114,568 rows | VERIFIED SCRATCH |
| 2 | Latest dump integrity | **MET**. 2026-12-25 dump SHA256 unchanged | VERIFIED LIVE FILE |
| 3 | Scheduled encrypted backups | **NOT MET**. No dump cron. Latest dump still 25 December 2026. Dump is gzip, not encrypted | RELEASE BLOCKER |
| 4 | EU Clerk retirement | **NOT READY**. Shopper login is email/password, but website API still uses issuer `https://clerk.samphone.eu` | INVESTIGATE |
| 5 | Clerk TLS `clerk.samphone.eu` | **BROKEN**. Handshake failure. Not the next repair task unless later proof shows the issuer is still required | DO NOT REPAIR YET |
| 6 | Clerk TLS `clerk.samphone.cloud` | **MET**. Valid cert and JWKS. Must stay | VERIFIED LIVE |
| 7 | Website API Clerk issuer unused | **NOT MET**. Issuer, Clerk sync, JWT fallback, and shared publishable-key host `clerk.samphone.eu` remain | RELEASE BLOCKER until proven unused |
| 8 | Non-root SSH admin | **NOT MET**. Root login enabled. No UID ≥ 1000 users. Empty sudo group | RELEASE BLOCKER |
| 9 | Firewall / API bind | **MET**. UFW 22/80/443. APIs and Redis on localhost | VERIFIED LIVE |
| 10 | Live website stock fail-closed | **NOT MET**. Live clamp `max(0, current - qty)` remains | HIGH |
| 11 | Live app stock fail-closed | **MET** at file level | VERIFIED LIVE FILE |
| 12 | Live website memory-fallback refusal | **NOT MET**. Live webapi still sets `USE_MEMORY=1` | HIGH |
| 13 | Live app memory-fallback refusal | **MET** at file level | VERIFIED LIVE FILE |
| 14 | Live website DPD duplicate reuse | **NOT MET**. Create path calls DPD without returning an existing shipment | HIGH |
| 15 | Live app DPD duplicate reuse | **MET** at file level | VERIFIED LIVE FILE |
| 16 | Unauthenticated DPD pickup lookup | **MET**. 401 on EU and cloud | VERIFIED LIVE |
| 17 | Stripe webhook signature required | **MET**. Missing signature → 400 | VERIFIED LIVE |
| 18 | Live Stripe durable replay path | **NOT MET**. Live handlers are the older safety-net implementation | HIGH |
| 19 | Staging payment and auth matrix | **NOT MET**. Not run | TESTING REQUIRED |
| 20 | Staging DPD create / label / tracking | **NOT MET**. No live label created | TESTING REQUIRED |
| 21 | CAPTCHA | **NOT MET**. Disabled | CONFIG / OWNER |
| 22 | Legal terms | **NOT MET**. Owner copy still required | OWNER / LEGAL |
| 23 | Locked frontend preserved this pass | **MET**. No overwrite | VERIFIED |
| 24 | Android signed build | **NOT MET** | NO-GO store |
| 25 | iOS signed build | **NOT MET** | NO-GO store |
| 26 | `SYSTEM_ALERT_WINDOW` release manifest | **MET** for main manifest. Debug manifests still declare it | SOURCE |
| 27 | OS security updates fully applied | **NOT MET**. 148 pending packages, including OpenSSL | HIGH |
| 28 | Fail2ban | **NOT MET**. Not installed | MEDIUM |
| 29 | 249-agent review / OSV | **NOT RUN**. Separate approval required | NOT APPROVED |
| 30 | Seven-day DPD log scan | **INCOMPLETE**. Not repeated | INCOMPLETE |
| 31 | Public indexing | **KEEP BLOCKED** on samphone.eu | OWNER GATE |
| 32 | Live password-reset API | **NOT MET**. `POST /cloud-api/auth/password-reset/request` → 404 | LAUNCH GAP |

---

## Why this is NO-GO

1. EU Clerk cannot be retired yet. The website API still depends on `clerk.samphone.eu` as issuer, and both APIs still carry a publishable key for that host.
2. Administration is still root-only.
3. There is no verified encrypted backup schedule, and the newest dump is from 25 December.
4. The live website API still has the stock clamp, in-memory fallback, and non-idempotent DPD create.
5. Live Stripe handlers do not run the local durable payment-integrity path.
6. Staging payment, auth, and DPD flows were not completed.
7. Android and iPhone signed release builds were not produced.
8. CAPTCHA, legal copy, OS updates, password-reset API, and store readiness remain open.
9. Public launch, frontend publish, and store submission remain unapproved.

Gate C still stands. Recovery of the 25 December dump is proven. That does not replace a current backup schedule.

Clerk TLS repair is no longer the first launch step. Broken EU Clerk certificates stay untouched until retirement is proven safe or a later proof shows the issuer is still required.

---

## What stayed unchanged

- Live catalogue, prices, stock, accounts, orders, and payment records
- Locked frontend
- DNS and domain routing
- `robots.txt` Disallow on samphone.eu
- Production database schema
- SSH configuration
- Clerk production domains and `clerk.samphone.cloud`
- Mobile authentication
- Backup files, including the 19 December scratch restore leftovers

---

## Minimum path to GO

1. Prove whether EU Clerk can be retired: confirm the production mobile Clerk host, then approve website-API-only decoupling. Do not repair EU Clerk TLS as the default path. Do not remove domains yet.
2. Non-root sudo SSH user proven in a second session.
3. Approved encrypted scheduled backup, independent storage, retention, alert, and a newer isolated restore.
4. Surgical live website API patches for stock, memory fallback, and DPD reuse, then live verification.
5. Durable Stripe webhook protection on both APIs after test-mode replay.
6. Staging auth, Stripe test-mode payments, and mocked DPD flows.
7. Owner legal copy and CAPTCHA decision.
8. Signed Android and iOS builds, tested, not submitted until approval.
9. Keep `robots.txt` `Disallow: /` until separate public-launch approval.

## Next approval needed

Confirm the production mobile Clerk Frontend API host, then approve a website-API-only EU Clerk decoupling plan. Do not retire Clerk domains, change DNS, or repair `clerk.samphone.eu` certificates in that step. After that proof, the next production approvals are non-root SSH, then encrypted backups. Do not restore onto the live database. Do not deploy yet.
