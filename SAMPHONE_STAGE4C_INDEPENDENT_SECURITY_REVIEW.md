# SAMPHONE Stage 4C — Independent Authentication Security Review

**Reviewer posture:** independent re-audit of Stage 4B (not a re-run of the Stage 4B author report).  
**References:** `SAMPHONE_STAGE4B_AUTH_REMEDIATION.md`, Stage 4B commit `57dbb1c`, report-hash commit `4e244c1`, Stage 4A `db2bbe5`.  
**Environment:** staging / local only. **No** production access, deploy, merge, Nginx/DNS change, or live session invalidation.  
**Code during audit:** **not modified** (read-only inspection + local tests + checksum inventory).  
**Baselines preserved:** Stages 2, 2A, 2B, 3, 3A, 4, 4B controls were re-tested; this review does not weaken them.

## Verdict

| Gate | Result |
|------|--------|
| Admin MFA on password + Clerk paths (Stage 4A R1) | **Pass** |
| Clerk RS256 cannot authorize APIs after app logout (R6) | **Pass** |
| Clerk sid revoke blocks `clerk-sync` re-mint | **Pass** (Samphone-side only) |
| Redis MFA design + fail-closed + replay (R5) | **Pass** (unit/memory + Redis WATCH code review) |
| Suspend fail-closed + status gate (R3) | **Pass** |
| Password-reset enumeration + cooldown (R4) | **Pass** |
| myapi MFA verify + reset routes + suspend revoke (R2) | **Pass** (local tree) |
| Cross-API JWT claim compatibility | **Pass** |
| Stage 2–4B automated suites | **Pass** (see Tests) |
| myapi reproducible source control (R8) | **Fail** (process) — snapshot checksummed; **still not a git repo** |

**Overall:** Stage 4B Critical/High *code* remediations hold under local/staging assumptions.  
**Not production-approved.** Remaining **production blockers** are operational (myapi versioning, Redis on all workers, frontend logout `clerk_token`), plus one residual Medium path (`POST /auth/register` admin elevation without MFA).

**STOP.** No production changes. Await explicit approval before deploy or further remediation.

---

## Scope & method

1. Static review of webapi (`samphone-main/backend`) at Stage 4B `57dbb1c` for auth modules (working tree hashes match for `mfa.py`, `password_reset.py`, `test_auth_session_stage4b.py`).  
2. Static review of local myapi tree `/Users/yugrajsingh/Downloads/myapi` (no `.git`; no `git init`).  
3. Route/function inventory for every password and Clerk auth path that can mint an app JWT.  
4. Re-run Stage 2–4B pytest suites locally with memory-allowed flags (no production Redis, no live revoke).  
5. Cross-API JWT encode/decode smoke with shared secret.  
6. SHA-256 manifest of the myapi auth snapshot that produced **33** Stage 4+4B passes.

---

## Audit matrix

### 1. Admin MFA

| Path | File / function | MFA before `create_token`? | Result |
|------|-----------------|----------------------------|--------|
| `POST /auth/login` admin shortcut (`email == ADMIN_EMAIL`) | webapi `server.py` `login` ~1882–1886; myapi `server.py` `login` ~1416–1418 | **Yes** — `mfa.login_mfa_required` → `issue_challenge` | **Pass** |
| `POST /auth/admin-login` | webapi `admin_login` ~2169–2171; myapi `admin_login` ~1670–1672 | **Yes** | **Pass** |
| `POST /auth/clerk-sync` admin allowlist | webapi `clerk_sync` ~2249–2251; myapi ~1742–1744 | **Yes** | **Pass** |
| Customer password login with `mfaEnabled` | webapi ~2075; myapi ~1489 | **Yes** | **Pass** |
| `POST /auth/mfa/verify` | webapi `website_routes.website_mfa_verify`; myapi `mfa_verify` | Issues JWT only after `verify_challenge` consume | **Pass** |
| `POST /auth/register` when `_elevate_clerk_admin` → `role=admin` | webapi `register` ~1822–1824 (myapi equivalent) | **No MFA** — JWT returned immediately | **Fail (Medium residual)** |

**Challenge controls (`mfa.py` — identical webapi ↔ myapi):**

| Control | Value / behavior | Result |
|---------|------------------|--------|
| Scope | Challenge binds normalized email + HMAC code hash; token is opaque `token_urlsafe(32)` | **Pass** |
| Expiry | `TTL_SEC = 600` | **Pass** |
| Replay | Successful verify deletes challenge (Redis delete / memory pop) | **Pass** (unit) |
| Rate / brute force | `MAX_TRIES = 8` then 429 + drop | **Pass** (unit) |
| Route rate limit | `auth_mfa_verify` 20/min | **Pass** (code) |
| Staging/prod memory | Disallowed unless `MFA_ALLOW_MEMORY=1`; else 503 | **Pass** |

**Config note:** `REQUIRE_ADMIN_MFA=0` disables admin MFA by design — treat as operational misconfig risk, not a Stage 4B regression.

---

### 2. Clerk session revocation

| Check | Evidence | Result |
|-------|----------|--------|
| App auth dependency rejects Clerk RS256 | `_email_from_access_token` (webapi ~1229–1247, myapi ~982–995): RS256 / non-HS256+kid → 401; then `assert_token_not_revoked` | **Pass** |
| `get_optional_user` | Uses HS256 `decode_access_token` only; RS256 fails → `None` (no privilege) | **Pass** |
| Logout revokes app jti + user cutover | `logout` → `revoke_jti` + `revoke_user_sessions` | **Pass** |
| Logout marks Clerk sid | `revoke_clerk_session(sid)`; sid from body `clerk_token` or `lookup_clerk_session` | **Pass** (if sid known) |
| `clerk-sync` checks sid | `assert_clerk_session_not_revoked(clerk_sid)` before mint | **Pass** |
| Fresh sid after reauth | New sid not in `jwt:clerksidrev:*` → allowed (unit `test_revoked_session_recreation_blocked_via_clerk_sid`) | **Pass** |
| Clerk Browser/API revoke | **Not** called — Clerk cookie may remain until Clerk expiry | **Residual (documented)** |

**Honest residual:** Without `clerk_token` on logout and without a prior `remember_clerk_session` map, Samphone cannot mark the Clerk sid. App JWTs are still user-revoked; a later `clerk-sync` with the *same* live Clerk session could mint a **new** app JWT unless the sid was recorded. Frontend should send `clerk_token` on logout.

---

### 3. Redis MFA

| Check | Evidence | Result |
|-------|----------|--------|
| Storage key | `samphone:mfa:chal:{sha256(token)[:40]}` | **Pass** |
| Atomic consume | `_verify_redis_challenge` WATCH → validate → MULTI delete (5 retries) | **Pass** (design) |
| Concurrent verify | Memory path under `_MEM_LOCK`; unit replay after success | **Pass** (memory) |
| Redis outage issue | No client + memory disallowed → 503 | **Pass** (unit `test_mfa_memory_disallowed_without_redis_fails_closed`) |
| Redis outage mid-verify | Exception path → 503 when memory disallowed | **Pass** (code) |
| Live multi-worker Redis integration | **Not executed** this review (staging Redis not used; no prod) | **Gap (expected)** |

**Residual:** Password-reset OTP consume (`password_reset.verify_and_consume`) is **not** WATCH-atomic (get → check → delete). MFA is stronger than reset on this axis. Redis-py pipeline-after-WATCH should be validated once against real Redis in staging.

---

### 4. Account suspension

| Check | Evidence | Result |
|-------|----------|--------|
| Suspend endpoint revokes sessions | `admin_suspend_wholesale` → `revoke_user_sessions` (+ optional `revoke_clerk_session`) webapi ~5327–5330; myapi ~3626–3629 | **Pass** |
| Revoke failure | `revoke_user_sessions` raises 503 when Redis required and write fails; rolls back sticky memory cutover | **Pass** (unit) |
| Authz gate | `_assert_user_not_suspended` in `get_current_user`; MFA verify also rejects suspended non-admins | **Pass** |
| Soft-success | Suspend handler does not swallow revoke errors | **Pass** |
| Admin exempt from wholesale suspend gate | By design (`role == admin`) | **Pass** (intentional) |

Existing tokens die only after successful user-revoke persistence (correct fail-closed: no “suspended but JWT still works” soft-success).

---

### 5. Password reset

| Check | Evidence | Result |
|-------|----------|--------|
| Known vs unknown request | Route always `{ok: true}` for well-formed emails; only issues OTP when user+password hash exists | **Pass** |
| Cooldown | Redis `SET NX EX` 60s; silent return (no client 429) | **Pass** (unit + code) |
| HTTP status on request | 200 `{ok:true}` even on cooldown / missing user | **Pass** |
| OTP expiry | `TTL_SEC = 600` | **Pass** |
| Replay / tries | Consume deletes; `MAX_ATTEMPTS = 5` | **Pass** |
| Confirm revokes sessions | `revoke_user_sessions` before password write (both APIs) | **Pass** |
| Timing equality | Not instrumented this review; response shape is equal | **Partial** (shape OK; micro-timing not measured) |

**Residual:** Non-prod logs reset codes (`password_reset._send_reset_email`). Confirm errors are generic (“Invalid or expired reset code”) but attempt rate limits still apply.

---

### 6. myapi source control

| Question | Finding |
|----------|---------|
| Is myapi a git repo? | **No** (`.git` absent). **`git init` not run.** |
| Snapshot used for 33 passing tests | Live tree `/Users/yugrajsingh/Downloads/myapi` as of audit (`mfa.py` / `password_reset.py` / Stage4B test mtimes 2026-12-17 ~17:07–17:08 UTC) |
| Relation to tarball | `~/Downloads/myapi-backend-download.tar.gz` SHA-256 `ed06b8a6…b820` — **older extract** (Sep 2025), **not** the Stage 4B test tree |
| Backups | `.security-backups/` (phase1 / master-auth) left **untouched**; checksums inventoried |
| Sibling | `~/Downloads/myapi 2` older copy — not used for tests |
| Reproducible manifest | `SAMPHONE_STAGE4C_MYAPI_AUTH_SNAPSHOT.sha256` (+ timestamped twin) |

**Exact SHA-256 of auth modules used for the 33 tests:**

| File | SHA-256 |
|------|---------|
| `jwt_session.py` | `7f0a0d9ad5a9536bf8fb8e5664e58e561ad13405e51cc3e6ba66cbf5d88c0e1a` |
| `mfa.py` | `ab8107bba292095d678b1344c7737a159639b5753fe93ba2ef4d6768c39c5eb2` |
| `password_reset.py` | `7a85405a2aa5a6f46ac6043237311cdb71edd6644f1d6daa29277bd34b8d6e44` |
| `security_hardening.py` | `182456cdf24ed988193b683157d33be5ea40d66850394cd3fb86cedfc50912a2` |
| `server.py` | `0b668bec604e0b099feb18831a12dd96ed458184df04de8772579bd1f78e56f1` |
| `tests/test_auth_session_stage4.py` | `a9eb00569ea8961d9fc42b5911c098143e35e7a963742c880fcab8f2332f07bf` |
| `tests/test_auth_session_stage4b.py` | `e36cf7a2452a888a2e1b4259058f4c4553c3c9696297a7c74286c46afebda966` |

Parity note: `jwt_session.py`, `mfa.py`, `password_reset.py` are **byte-identical** to webapi. `security_hardening.py` differs (CORS allowlist + Woo webhook helper); **JWT revoke / Clerk sid helpers are present and aligned**.

**Result:** reproducibility evidence **Pass**; versioned remote lineage **Fail** → production process blocker.

---

### 7. Cross-API compatibility

| Check | Result | Evidence |
|-------|--------|----------|
| JWT create/validate (iss/aud/iat/jti/sub/exp, HS256) | **Pass** | Identical `jwt_session.py`; cross encode/decode smoke `CROSS_JWT_OK` |
| Session revocation key namespace | **Pass** | Shared `samphone:authrevoke:` prefix (requires shared Redis + secret in real deploy) |
| Admin MFA challenge/verify modules | **Pass** | Identical `mfa.py`; both expose `/auth/mfa/verify` |
| Suspension revoke + gate | **Pass** | Both APIs call `revoke_user_sessions` on suspend; both `_assert_user_not_suspended` |
| Password reset | **Pass** | Identical module; both routes present on myapi |

---

## Stage 4A finding disposition

| ID | Stage 4A | Stage 4C |
|----|----------|----------|
| R1 Admin MFA `/auth/login` | Critical Fail | **Pass** |
| R2 myapi parity | High Fail | **Pass** (local) |
| R3 Suspend soft-success | High Partial | **Pass** |
| R4 Reset enumeration 429 | High Partial | **Pass** |
| R5 Distributed MFA | Medium/High | **Pass** (design + unit) |
| R6 Clerk RS256 after logout | Medium Critical-treated | **Pass** (app JWT path) |
| R8 myapi not git | High process | **Still Fail** |

---

## Tests

### Commands (local only)

```bash
cd /Users/yugrajsingh/Downloads/samphone-main/backend
ENVIRONMENT=development JWT_REVOKE_ALLOW_MEMORY=1 PASSWORD_RESET_ALLOW_MEMORY=1 MFA_ALLOW_MEMORY=1 \
  .venv/bin/python -m pytest \
  tests/test_auth_session_stage4.py \
  tests/test_auth_session_stage4b.py \
  tests/test_email_verification_stage2.py \
  tests/test_email_verification_stage2a.py \
  tests/test_clerk_account_linking_stage2b.py \
  tests/test_vat_verification_stage3.py \
  tests/test_vat_verification_stage3a.py \
  -q --tb=line

cd /Users/yugrajsingh/Downloads/myapi
ENVIRONMENT=development JWT_REVOKE_ALLOW_MEMORY=1 PASSWORD_RESET_ALLOW_MEMORY=1 MFA_ALLOW_MEMORY=1 \
  .venv/bin/python -m pytest \
  tests/test_auth_session_stage4.py \
  tests/test_auth_session_stage4b.py \
  -q --tb=line

# Additional myapi Stage 2B/3 present in tree
ENVIRONMENT=development JWT_REVOKE_ALLOW_MEMORY=1 \
  .venv/bin/python -m pytest \
  tests/test_clerk_account_linking_stage2b.py \
  tests/test_vat_verification_stage3.py \
  tests/test_vat_verification_stage3a.py \
  -q --tb=line
```

### Actual results (this review)

| Suite | Result |
|-------|--------|
| Webapi Stage 2–4 + 4B | **95 passed** (1 multipart deprecation warning) |
| myapi Stage 4 + 4B | **33 passed** |
| myapi Stage 2B + 3 + 3A | **36 passed** |
| Cross-API JWT encode/decode | **OK** |
| HTTP TestClient full `/auth/login` admin bypass | **Not present** — Stage 4B tests mirror the gate at module level (`login_mfa_required` + challenge shape); route wiring confirmed by static review |
| Live multi-worker Redis | **Not executed** |
| Production / live session revoke | **Not executed** (forbidden) |
| Android native | **Out of tree** |

---

## Remaining risks

1. **myapi unversioned** — no git remote; staging/prod lineage depends on manual copy until an approved repo/bootstrap.  
2. **Clerk cookie** may survive app logout; Samphone blocks sid only when recorded.  
3. **Frontend** must send `clerk_token` on logout for reliable sid revoke.  
4. **`POST /auth/register` admin elevation** can mint an admin app JWT without MFA (Medium).  
5. **Password-reset consume** not Redis-WATCH atomic (race window under parallel confirms).  
6. **Multi-worker** requires Redis with `MFA_ALLOW_MEMORY=0`, `JWT_REVOKE_ALLOW_MEMORY=0`, shared `JWT_SECRET` / issuer / audience / revoke prefix.  
7. **sessionStorage XSS** / Android SecureStore residual unchanged.  
8. Unit suites use memory flags — they do not prove production Redis wiring.

---

## Production blockers

| Blocker | Severity | Notes |
|---------|----------|-------|
| myapi not under version control / no deploy artifact hash pipeline | **High** | Block mobile API production promote until repo or signed artifact process exists |
| Staging/prod workers without shared Redis for MFA + revoke | **High** | Memory mode forbidden; misconfig → 503 or split-brain |
| Explicit production approval still required | **Process** | Stage 4C does **not** approve deploy |
| Optional: register-path admin MFA gap | **Medium** | Fix before treating “all admin mint paths MFA-gated” as absolute |

Non-blockers for Stage 4B claim closure (still residual): Clerk cookie lifetime; missing HTTP TestClient route test; reset timing side-channel measurement.

---

## Exact webapi Stage 4B surface (commit `57dbb1c`)

- `backend/mfa.py`  
- `backend/password_reset.py`  
- `backend/security_hardening.py`  
- `backend/server.py`  
- `backend/website_routes.py`  
- `backend/.env.example`  
- `backend/tests/test_auth_session_stage4b.py`  
- `SAMPHONE_STAGE4B_AUTH_REMEDIATION.md`  

Verified: working-tree SHA-256 of `mfa.py` / `password_reset.py` / `test_auth_session_stage4b.py` **matches** `git show 57dbb1c:…`.

---

## Artifacts produced this review (no production touch)

- `SAMPHONE_STAGE4C_INDEPENDENT_SECURITY_REVIEW.md` (this file)  
- `SAMPHONE_STAGE4C_MYAPI_AUTH_SNAPSHOT.sha256`  
- `SAMPHONE_STAGE4C_MYAPI_AUTH_SNAPSHOT_20261217T173340Z.sha256`  

No source/backup/tarball overwritten or deleted. No `git init` on myapi.

---

## Stop

Stage 4C independent review complete. **Do not deploy. Do not invalidate production sessions.** Await explicit approval before remediation of residuals or any staging/production promote.
