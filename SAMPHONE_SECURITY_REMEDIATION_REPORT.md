# SAMPHONE security remediation report

**Date (UTC):** 2026-12-29  
**Mode:** Audit first. No production remediation was applied.  
**Companion:** `SAMPHONE_FINAL_SECURITY_REPORT.md`

This pass inspected current state and recorded proposed fixes. It did not deploy, restart production APIs, change SSH, install a backup cron, alter DNS, overwrite the locked frontend, or publish apps.

Local working-tree code already contains some safety patches that production is not running. Those local files also contain unrelated catalogue work. Any later API deploy must be a surgical patch of reviewed hunks, not a full tree copy.

Launch order revision, 29 December evening: Clerk TLS repair is no longer the next task. Investigate EU Clerk retirement first. Do not repair unused Clerk domains unless a later proof shows they are still required. Keep `clerk.samphone.cloud`.

---

## Remediation status

| ID | Finding | Local / staging | Production |
|---|---|---|---|
| FSEC-01 | EU Clerk dependency | Investigate retirement. TLS diagnostic only | Do **not** repair yet. Website API still uses `clerk.samphone.eu`. Domains stay |
| FSEC-02 | Non-root SSH | Plan only | Not changed. Approval required |
| FSEC-03 | Backup schedule | Plan only | Not installed. Approval required. Dumps still unencrypted |
| FSEC-04 | Website stock fail-closed | Local source already raises `Insufficient stock` | Live website still clamps |
| FSEC-05 | Website memory fallback | Local source refuses production fallback | Live website still enables `USE_MEMORY` |
| FSEC-06 | Website DPD reuse | Local source returns existing shipment | Live website does not |
| FSEC-07 | Stripe durable replay | Local source uses payment integrity | Live handlers are the older safety-net path |
| FSEC-08 | API run as root | Plan only | Unchanged |
| FSEC-09 | OS security updates | Queue observed | Not applied |
| FSEC-10 | CAPTCHA | Config gap | Still disabled |
| FSEC-11 | Fail2ban | Not installed | Unchanged |
| FSEC-12 | Cloud health verbosity | Proposed | Unchanged |
| FSEC-13 | samphone.pt headers | Proposed | Unchanged |
| FSEC-14 | Redis password | Proposed | Unchanged |
| FSEC-15 | Signed mobile builds | Not produced | Not published |
| FSEC-16 | Legal copy | Owner text required | Unchanged |
| FSEC-17 | Redis revoke requirement | Not verified live | Unchanged |

---

## Safe work allowed next, still without production mutation

1. Keep Gate C evidence and the 19 December scratch restore.
2. Confirm the production mobile Clerk Frontend API host.
3. Prepare a website-API-only EU Clerk decoupling draft. Do not deploy it.
4. Prepare a staging payment and auth matrix with test credentials only.
5. Prepare mocked DPD staging tests. Never create a real label.
6. Rebuild the local Android/iOS release configuration around a private upload key, without store submission.
7. Draft the encrypted backup timer, independent storage, retention, and alert units for approval.

---

## Proposed backup plan, not installed

- Daily AppDB dump using the current binary-safe script.
- SHA256 sidecar and `gzip -t` after each dump.
- Store under root-only directory, then encrypt at rest.
- Copy to independent storage off the VPS.
- Retain 14 daily dumps; keep the Gate C dump until a newer dump has passed isolated restore.
- Alert on dump failure or dump age over 26 hours.
- Monthly isolated restore drill. Never restore onto live AppDB as a drill.
- Do not delete `/root/samphone-scratch-mariadb/restore.exit` or the 19 December logs.

---

## Proposed SSH sequence, not executed

1. Confirm hosting-console recovery.
2. Create a named non-root user with the existing admin public key.
3. Grant sudo.
4. Prove a second SSH session and sudo.
5. Only then consider `PermitRootLogin no`.
6. Do not disable the current root key path until that proof exists.

---

## Proposed live API sequence, not executed

1. Take a fresh dump and confirm SHA256.
2. Copy current live website files to a dated rollback directory.
3. Apply only the reviewed stock, memory-fallback, and DPD-reuse hunks.
4. Reload webapi.
5. Verify health, login error, stock reject, and that the locked frontend timestamps did not change.
6. Repeat later for Stripe integrity only after test-mode replay.

A local PASS is not a live PASS. Every approved production fix must be re-verified on the live host after deployment.

Clerk domain retirement is not part of this API sequence.
