# Samphone final launch — GO / NO-GO

**Assessment date (UTC):** 2026-12-29 evening security re-inspection  
**Decision:** **NO-GO**

Website, Android, and iPhone must pass together. A healthy homepage or a local source patch is not a launch pass.

This pass changed no production data, DNS, SSH, frontend, backups, or store listings.

---

## Scorecard

| # | Criterion | Result | Class |
|---|---|---|---|
| 1 | Gate C isolated restore | **MET**. Preserved 2026-12-29 proof. 157 tables, 1,114,568 rows | VERIFIED SCRATCH |
| 2 | Latest dump integrity | **MET**. 2026-12-25 dump SHA256 unchanged | VERIFIED LIVE FILE |
| 3 | Scheduled backups | **NOT MET**. No dump cron. Latest dump still 25 December 2026. Dump is gzip, not encrypted | RELEASE BLOCKER |
| 4 | Clerk TLS `clerk.samphone.eu` | **BLOCKED**. Handshake failure. JWKS unreachable | RELEASE BLOCKER |
| 5 | Clerk TLS `clerk.samphone.cloud` | **MET**. Valid cert and JWKS | VERIFIED LIVE |
| 6 | Website API Clerk issuer | **NOT MET**. Still `https://clerk.samphone.eu` | RELEASE BLOCKER until repaired or proven unused |
| 7 | Non-root SSH admin | **NOT MET**. Root login enabled. No UID ≥ 1000 users. Empty sudo group | RELEASE BLOCKER |
| 8 | Firewall / API bind | **MET**. UFW 22/80/443. APIs and Redis on localhost | VERIFIED LIVE |
| 9 | Live website stock fail-closed | **NOT MET**. Live clamp `max(0, current - qty)` remains | HIGH |
| 10 | Live app stock fail-closed | **MET** at file level | VERIFIED LIVE FILE |
| 11 | Live website memory-fallback refusal | **NOT MET**. Live webapi still sets `USE_MEMORY=1` | HIGH |
| 12 | Live app memory-fallback refusal | **MET** at file level | VERIFIED LIVE FILE |
| 13 | Live website DPD duplicate reuse | **NOT MET** | HIGH |
| 14 | Live app DPD duplicate reuse | **MET** at file level | VERIFIED LIVE FILE |
| 15 | Unauthenticated DPD pickup lookup | **MET**. 401 on EU and cloud | VERIFIED LIVE |
| 16 | Stripe webhook signature required | **MET**. Missing signature → 400 | VERIFIED LIVE |
| 17 | Live Stripe durable replay path | **NOT MET**. Live handlers are the older safety-net implementation | HIGH |
| 18 | Staging payment and auth matrix | **NOT MET**. Not run | TESTING REQUIRED |
| 19 | Staging DPD create / label / tracking | **NOT MET**. No live label created | TESTING REQUIRED |
| 20 | CAPTCHA | **NOT MET**. Disabled | CONFIG / OWNER |
| 21 | Legal terms | **NOT MET**. Owner copy still required | OWNER / LEGAL |
| 22 | Locked frontend preserved this pass | **MET**. No overwrite | VERIFIED |
| 23 | Android signed build | **NOT MET** | NO-GO store |
| 24 | iOS signed build | **NOT MET** | NO-GO store |
| 25 | `SYSTEM_ALERT_WINDOW` release manifest | **MET** for main manifest. Debug manifests still declare it | SOURCE |
| 26 | OS security updates fully applied | **NOT MET**. 148 pending packages, including OpenSSL | HIGH |
| 27 | Fail2ban | **NOT MET**. Not installed | MEDIUM |
| 28 | 249-agent review / OSV | **NOT RUN**. Separate approval required | NOT APPROVED |
| 29 | Seven-day DPD log scan | **INCOMPLETE**. Not repeated | INCOMPLETE |
| 30 | Public indexing | **KEEP BLOCKED** on samphone.eu | OWNER GATE |

---

## Why this is NO-GO

1. `clerk.samphone.eu` TLS is still broken, and the website API still names that issuer.
2. Administration is still root-only.
3. There is no verified backup schedule, and the newest dump is from 25 December.
4. The live website API still has the stock clamp, in-memory fallback, and non-idempotent DPD create.
5. Live Stripe handlers do not run the local durable payment-integrity path.
6. Staging payment, auth, and DPD flows were not completed.
7. Android and iPhone signed release builds were not produced.
8. CAPTCHA, legal copy, OS updates, and store readiness remain open.
9. Public launch, frontend publish, and store submission remain unapproved.

Gate C still stands. Recovery of the 25 December dump is proven. That does not replace a current backup schedule.

---

## What stayed unchanged

- Live catalogue, prices, stock, accounts, orders, and payment records
- Locked frontend
- DNS and domain routing
- `robots.txt` Disallow on samphone.eu
- Production database schema
- SSH configuration
- Backup files, including the 19 December scratch restore leftovers

---

## Minimum path to GO

1. Clerk Dashboard repair of `clerk.samphone.eu`, then live TLS/JWKS proof.
2. Non-root sudo SSH user proven in a second session.
3. Approved scheduled backup, encrypted storage, retention, alert, and a newer isolated restore.
4. Surgical live website API patches, then live verification.
5. Staging auth, Stripe test-mode payments, and mocked DPD flows.
6. Owner legal copy and CAPTCHA decision.
7. Signed Android and iOS builds, tested, not submitted until approval.
8. Keep `robots.txt` `Disallow: /` until separate public-launch approval.

## Next approval needed

Clerk TLS on `clerk.samphone.eu`, then a non-root sudo SSH account, then a backup schedule. Do not restore onto the live database. Do not deploy yet.
