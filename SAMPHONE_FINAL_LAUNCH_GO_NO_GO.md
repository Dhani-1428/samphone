# Samphone final launch — GO / NO-GO

**Assessment date (UTC):** 2026-12-23  
**Decision:** **NO-GO** for “secure + recoverable launch” claim.

Health HTTP 200 on `samphone.eu` does **not** satisfy acceptance criteria.

---

## Acceptance criteria scorecard

| # | Criterion | Result | Class |
|---|---|---|---|
| 1 | Binary-safe production backup script verified | **MET** (Gate A SHA match) | VERIFIED LIVE |
| 2 | Complete isolated DB restore succeeds | **NOT MET** | APPROVAL REQUIRED (B+C) |
| 3 | Wordfence/BLOB integrity proven | **NOT MET** (latest dump still string-escaped `\0` IPs) | RELEASE BLOCKER |
| 4 | Clerk custom-domain TLS works | **NOT MET** (handshake alert 40) | RELEASE BLOCKER |
| 5 | SSH admin access hardened | **NOT MET** (`PermitRootLogin yes`; no sudo alt) | RELEASE BLOCKER |
| 6 | CAPTCHA tested+enforced **or** accepted risk documented | **PARTIAL** — deferred/enforcement off; treat as ACCEPTED RISK only if explicitly signed | CONFIGURATION BLOCKED |
| 7 | Auth + shipment authorization tests pass | **PARTIAL** — prior probes; full negative matrix still TESTING REQUIRED | TESTING REQUIRED |
| 8 | Payment/checkout regression pass | **NOT re-run this pass** | TESTING REQUIRED |
| 9 | No unresolved critical/high vulns | **FAIL** — TLS + unproven DR + root SSH | RELEASE BLOCKER |
| 10 | Recovery procedures documented + reproducible | **Docs yes; proof no** | APPROVAL REQUIRED |

---

## What is already good (do not regress)

- Surgical myapi/webapi auth + shipment protections from 2026-12-23  
- Password SSH disabled; UFW limited  
- Binary-safe backup **generator** now on disk  
- Scratch MariaDB isolated from Hostinger AppDB  
- Frontend deploy lock respected this phase  

---

## Blockers that force NO-GO

1. **DR:** Old dumps corrupt binary Wordfence data; no successful scratch restore after Gate A.  
2. **TLS:** `clerk.samphone.eu` (and `accounts.samphone.eu`) fail TLS; issuer env points at broken host.  
3. **SSH:** Root login still permitted; no proven non-root break-glass admin.

---

## Minimum path to GO

| Order | Gate phrase | Outcome needed |
|---|---|---|
| 1 | `Authorize new AppDB gzip dump with binary-safe script` | New `.sql.gz` with `0x` IP literals + SHA |
| 2 | `Authorize scratch-only AppDB restore + verification (not live DB)` | Full scratch import; HEX match samples |
| 3 | `Authorize Clerk Dashboard certificate deploy / domain retry for clerk.samphone.eu` | External openssl shows valid cert; curl TLS OK |
| 4 | `Authorize create sudo user samphoneadmin with SSH key (PermitRootLogin unchanged)` then verify, then `Authorize sshd PermitRootLogin no after samphoneadmin proven` | Root SSH denied; sudo user works |
| 5 | CAPTCHA: keys + tests, **or** written ACCEPTED RISK sign-off | Documented |
| 6 | Auth/shipment/payment regression suite signed | Pass evidence |

---

## Stop line

**No production changes in this diagnosis pass.**

Next agent action after approval: **Gate B dump only** — unless you authorize a different named gate first (Clerk Dashboard work can proceed in parallel without VPS mutation).
