# Samphone rollback plan

**Date (UTC):** 2026-12-29  
**Scope:** Website frontend, webapi, myapi, database, mobile, Clerk domains.  
**This revision deployed nothing**, so no rollback is required for this pass.

The 29 December evening security audit also deployed nothing. Gate C evidence and the 19 December scratch restore leftovers remain in place. Do not delete those artifacts as part of rollback housekeeping.

Earlier same-day API patches, if they must be reversed, use the dated copies already stored on the VPS. Do not restore a database dump onto the live AppDB. Do not overwrite the locked frontend.

Clerk TLS on `clerk.samphone.eu` was **not** repaired. EU Clerk domains were **not** removed. If a later approved website-only Clerk decoupling is deployed, follow the Clerk rollback section below. Keep `clerk.samphone.cloud` untouched.

---

## Hard stops

- Do not restore `/root/samphone-frontend-backups/GOLDEN-LIVE-UI-DO-NOT-OVERWRITE` automatically. Inspect first.  
- Do not `rsync --delete` the live public tree.  
- Do not restore a dump onto live AppDB.  
- Do not `chmod -R 777`.  
- Do not disable Stripe, Clerk, DPD, or Woo to “roll back”.  
- Do not delete or disable `clerk.samphone.cloud`.  
- GitHub revert does not change samphone.eu UI.

---

## Frontend (samphone.eu)

**Live path:** `/var/www/samphone-main/artifacts/samphone/dist/public`  
**Lock:** `FRONTEND_DEPLOY_LOCK.txt`  
**Golden copy:** `/root/samphone-frontend-backups/GOLDEN-LIVE-UI-DO-NOT-OVERWRITE`

If a future approved UI deploy breaks the shop:

1. Stop further deploys.  
2. Compare live `index.html` + asset hashes with the last known-good snapshot and the golden copy.  
3. Restore **only** with owner approval, file-by-file or from the golden copy, without `--delete` unless the owner names that flag and the lock.  
4. Confirm HTTP 200, cart, login, product page.  
5. Leave API processes untouched unless the incident is API-side.

Local Mac `pnpm build` output is **not** a rollback source. Layout differs from the frozen live UI.

---

## Website API (webapi / cloud-api)

1. Keep a dated copy of live files before any surgical patch (`/root/security-rollback-YYYYMMDD/` pattern used previously).  
2. If 5xx or checkout failures spike after reload: restore the copied files, reload the same service, confirm `/cloud-api/health`.  
3. Do not replace the live tree with the entire local `backend/` directory.  
4. If a bad process has `USE_MEMORY=1` in production, restart onto MySQL after confirming AppDB connectivity — do not “fix” by truncating tables.

---

## App API (samphone.cloud / myapi)

Same surgical restore as webapi. Confirm `/api/health` `catalog_ok`. Mobile clients must keep HTTPS to `https://samphone.cloud`. Do not change the app API Clerk issuer `https://clerk.samphone.cloud` as part of an EU website rollback.

---

## Clerk

This pass changed no Clerk setting.

If a later approved website-only Clerk removal is deployed and must be reversed:

1. Restore the previous website API files from the pre-change backup, including `server.py`, `website_routes.py`, and `clerk_webhooks.py`.
2. Restore website API env issuer `CLERK_JWT_ISSUER=https://clerk.samphone.eu` only if that issuer was removed.
3. Restore systemd fallback only if it was removed.
4. Restart `samphone-webapi` only.
5. Do **not** restart or edit `myapi` unless a rollback accidentally touched it.
6. Recheck EU email/password login, EU `/auth/me`, app `/api/auth/clerk-sync`, and `https://clerk.samphone.cloud/.well-known/jwks.json`.

If a Clerk Dashboard domain was retired by mistake:

1. Re-add `clerk.samphone.eu` / `accounts.samphone.eu` in the same Clerk production instance.
2. Keep DNS CNAMEs pointed at Clerk, not the VPS.
3. Do not disable TLS verification.
4. Do not rotate or delete the shared Clerk production secret. Mobile authentication depends on it.

Do not repair EU Clerk certificates as a rollback action unless a later proof shows those domains are still required.

---

## Database

**No schema rollback is needed for this pass** (no migration applied).

If a future approved migration fails:

1. Stop API writes if the schema is half-applied.  
2. Apply the matching `*_rollback.sql` if it exists and was tested on staging.  
3. If data was damaged: restore the Gate B (or newer) dump to **scratch**, verify, then follow the owner-approved live restore runbook.  
4. Never import onto live until scratch verification passes.

Gate C isolated restore of the 2026-12-25 dump passed on 2026-12-29. Live restore remains a separate owner-approved operation. Never import onto the live AppDB as part of a drill. The recovered copy does not include changes made after 2026-12-25.

---

## Redis

Redis is cache only. Flushing public catalog keys is safe for correctness (may cause a MySQL spike). Do not flush auth-revocation keys without understanding session impact. If Redis is down, APIs should fail open to MySQL; watch Hostinger connection limits.

---

## Stripe / Woo / DPD

- Stripe: disable a bad webhook endpoint only with owner approval; keep signature verification. Replay events from the Stripe dashboard in **test** first.  
- Woo: a 401 webhook is fail-closed; do not turn verification off.  
- DPD: do not void live labels as a code rollback. App API duplicate-create protection is present on the live myapi shipment file. Website API shipment create still does not reuse an existing guia. The 29 December DPD checks created no live label. The seven-day DPD log scan is incomplete and is not a rollback trigger. Do not change production DPD configuration as part of rollback. Preserve existing customer orders and shipping records. Never create a real shipping label to test a rollback.

---

## SSH / firewall

Do not change `PermitRootLogin`, UFW, or Fail2ban without a second working admin session. Rollback for a lockout is the hosting panel / console, which must be confirmed **before** any sshd edit.

---

## Mobile

Store rollback is a new binary or staged rollout halt. Backend API contracts must stay compatible with already-installed app version 1.0.8 until a forced update exists. Mobile Clerk must continue to use `clerk.samphone.cloud`.

---

## Communication

If live customers are affected: freeze deploys, restore last known-good, then write the incident timeline. Do not experiment on production.
