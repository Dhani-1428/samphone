# Samphone final production security status

**Date (UTC):** 2026-12-23  
**Mode:** Read-only diagnosis after Gate A. No further production writes in this pass.

Companion reports:

- `SAMPHONE_COMPLETE_DATABASE_RECOVERY_PROOF.md`
- `SAMPHONE_CLERK_TLS_ROOT_CAUSE.md`
- `SAMPHONE_SSH_HARDENING_REPORT.md`
- `SAMPHONE_FINAL_LAUNCH_GO_NO_GO.md`

---

## Executive summary

Auth/shipment surgical controls from the 2026-12-23 release remain live. Binary-safe backup **script** is live (Gate A). **Recovery is still unproven** (old dumps unsafe; need Gate B+C). **`clerk.samphone.eu` TLS is a release blocker** (Clerk edge, not Nginx). **SSH root login remains enabled** with no alternate sudo user. CAPTCHA still configuration-blocked (`RECAPTCHA_REQUIRED=0`, empty keys).

---

## Preserved live controls (spot-check class)

| Control | Class |
|---|---|
| myapi JWT jti/iat + revocation + logout | VERIFIED LIVE (prior audit; not re-broken this pass) |
| Clerk-sync pending checks (myapi + webapi) | VERIFIED LIVE (prior) |
| Shipment ownership / recipient protection (both APIs) | VERIFIED LIVE (prior) |
| webapi `recaptcha.py` present; enforcement off | VERIFIED LIVE / CONFIGURATION BLOCKED |
| Nginx CSP references `clerk.samphone.eu` | VERIFIED LIVE (intent OK; origin TLS broken) |
| Frontend public tree | Untouched this pass (FRONTEND_DEPLOY_LOCK) |

---

## Priority tracker

| P | Item | Status | Class |
|---|---|---|---|
| 1 | Binary-safe backup script | Deployed Gate A | VERIFIED LIVE |
| 1 | New dump + scratch restore proof | Waiting | APPROVAL REQUIRED |
| 2 | `clerk.samphone.eu` TLS | Handshake fail | RELEASE BLOCKER |
| 3 | SSH `PermitRootLogin` | Still `yes`; no sudo alt user | RELEASE BLOCKER / APPROVAL REQUIRED |
| 4 | CAPTCHA keys + enforce | Keys empty; REQUIRED=0 | CONFIGURATION BLOCKED / ACCEPTED RISK if deferred |
| 5 | Full auth/shipment/payment regression | Partial prior probes only | TESTING REQUIRED |

---

## CAPTCHA

- Module installed; public config historically `recaptcha_enabled: false`
- Do **not** set `RECAPTCHA_REQUIRED=1` without keys + separate cutover approval
- myapi: no recaptcha integration per release manifest — leave alone

When keys exist: reply `keys installed` (webapi `.env` only; never print secret).

---

## First production approval gate (this phase)

**Gate B — new AppDB dump only** (read load; no restore; no API restart):

```text
Authorize new AppDB gzip dump with binary-safe script
```

Parallel (operator / Dashboard, not VPS file write by agent):

```text
Authorize Clerk Dashboard certificate deploy / domain retry for clerk.samphone.eu
```

SSH must **not** start with `PermitRootLogin no`. First SSH gate is user creation:

```text
Authorize create sudo user samphoneadmin with SSH key (PermitRootLogin unchanged)
```

---

## Explicit non-actions this pass

- No dump, restore, migration  
- No DNS / cert / Nginx edits  
- No sshd changes  
- No secret installs  
- No frontend deploy  
- No API restarts  
- Failed scratch DB / old dumps **preserved**
