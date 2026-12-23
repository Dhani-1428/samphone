# Samphone production release checklist

**Date:** 2026-12-23  
**Discipline:** One approved operation at a time. Never assume one approval covers the next.

Frontend public tree remains under `FRONTEND_DEPLOY_LOCK` for full rebuilds.  
Security rollback: `/root/security-rollback-20261223/`.

---

## Status legend

- [ ] pending  
- [x] done in read-only audit / already live  
- **GATE** = stop and wait for explicit user authorization text  

---

## A. Preserve existing live protections

- [x] myapi Clerk-sync pending + jti/revoke/logout markers present  
- [x] webapi Clerk-sync pending-before-mutate present  
- [x] Shipments drop-ins hash-match release on both APIs  
- [x] webapi `recaptcha.py` hash-matches release  
- [x] Unauthenticated shipment routes return 401  
- [x] Do not overwrite these with local full `server.py` trees  

---

## B. CAPTCHA (configuration)

| Step | Status |
|---|---|
| Module installed | [x] |
| Keys empty | [x] confirmed |
| `RECAPTCHA_REQUIRED=0` | [x] keep until cutover approval |
| Operator installs v3 site+secret in webapi `.env` | [ ] |
| Reply **keys installed** | [ ] **GATE** |
| Webapi-only reload + public-config / missing-token checks | [ ] after keys |
| Set `RECAPTCHA_REQUIRED=1` | [ ] **separate GATE** — do not combine with key install |

myapi: no `recaptcha` import on prod — leave untouched.

---

## C. Disaster recovery

### Gate A — binary-safe backup script (no restart)

**Authorize with:**  
`Authorize binary-safe appdb_backup.py drop-in (no restart)`

| Step | Detail |
|---|---|
| Files | `security_release/20261223_minimal/shared/appdb_backup.py` → `/var/www/myapi/scripts/appdb_backup.py` |
| Backup | `cp -a … /root/security-rollback-20261223/myapi-appdb_backup.py.bak` |
| Risk | Script-only; wrong file would affect future dumps only, not live traffic |
| Restart | **None** |
| Verify | SHA256 equals `a5ba04f7…`; `py_compile` |
| Rollback | restore `.bak` |

- [x] **GATE A** applied 2026-12-23 — SHA `a5ba04f7…`; rollback `/root/security-rollback-20261223/myapi-appdb_backup.py.bak`; no restart; myapi+webapi remained active

### Gate B — new dump

**Authorize with:**  
`Authorize new AppDB gzip dump with binary-safe script`

| Step | Detail |
|---|---|
| Command | run prod `appdb_backup.py` to `/root/samphone-db-backups/` |
| Risk | Read load on AppDB; no schema change |
| Verify | gzip `-t`, SHA256 file, table markers |
| Rollback | delete new dump only if approved (keep prior dumps) |

- [ ] after Gate A  

### Gate C — scratch restore proof

**Authorize with:**  
`Authorize scratch-only AppDB restore + verification (not live DB)`

| Step | Detail |
|---|---|
| Tool | `scripts/phase1i_scratch_restore.py` dual gates |
| Dest | new `scratch_*` / `samphone_scratch_*` only |
| Forbidden | `u552904336_samappdb` |
| Verify | counts + binary spot checks; write DR addendum |
| Rollback | drop scratch DB if approved; never touch live |

- [ ] after Gate B  

---

## D. Infrastructure (separate approvals)

| Item | Status | Approval phrase example |
|---|---|---|
| `clerk.samphone.eu` TLS handshake failure | OPEN — RELEASE BLOCKER | `Authorize clerk.samphone.eu TLS diagnosis + fix plan` |
| SSH `PermitRootLogin yes` | OPEN — ACCEPTED RISK for now | `Authorize sshd PermitRootLogin hardening` |
| Nginx / firewall / DB grants changes | not proposed | require named gate + rollback |

Read-only observations already recorded in `SAMPHONE_FINAL_SECURITY_AUDIT.md`.

---

## E. Auth / shipment deeper live tests

Read-only probes done (health, public-config, unauth shipments, login generic error).

Still **TESTING REQUIRED** with disposable accounts (needs approval if creating users or using production credentials):

- Cross-customer order/shipment/label access → 404/401  
- Pending account clerk-sync refusal  
- Revoked JWT rejection after logout  
- Admin vs customer role boundaries  

**Authorize with:**  
`Authorize live auth/shipment negative tests with disposable accounts`

---

## F. Explicitly out of this release

- Full local `server.py` deploy  
- `jwt_session` / `payment_integrity` / `payment_state` drop-ins (dependency-closed follow-up)  
- Frontend full rebuild (needs `FRONTEND_DEPLOY_LOCK` override)  
- Payment behaviour changes  
- Production migrations  

---

## G. Definition of “secure release ready”

All must be true:

1. [x] Auth surgical patches live  
2. [x] Shipment ownership live  
3. [ ] CAPTCHA either enabled+verified **or** explicitly deferred in writing  
4. [ ] Binary-safe dump + successful scratch restore documented  
5. [ ] Clerk TLS path healthy **or** accepted workaround documented  
6. [ ] Checklist gates closed or consciously deferred  

---

## Stop — first approval gate

**Gate A complete.** Next production steps need a new named authorization (Gate B dump, CAPTCHA keys, TLS, etc.).

Recommended next:

```text
Authorize new AppDB gzip dump with binary-safe script
```

Optional parallel (no VPS write by agent): install reCAPTCHA v3 keys in webapi `.env`, then reply `keys installed`.
