# SAMPHONE Stage 4B — Critical Authentication Remediation

**References:** `SAMPHONE_STAGE4_AUTH_SESSION_SECURITY.md`, `SAMPHONE_STAGE4A_AUTH_SECURITY_REVIEW.md` (`db2bbe5`), Stage 4 `c7af792` / `e43a08c`.  
**Scope:** staging / local implementation + tests only. **No** production DB, deploy, Nginx, DNS, or live session revocation.  
**Preserved:** Stages 2, 2A, 2B, 3, 3A, 4 policies (controls tightened, not weakened).

## Verdict

Stage 4A **Critical** and **High** findings addressed in webapi + myapi local trees.  
**Not production-approved.** Await independent review.

| Stage 4A ID | Severity | Resolution |
|-------------|----------|------------|
| R1 Admin MFA bypass via `/auth/login` | Critical | Fixed — admin password success on `/auth/login` now returns MFA challenge (both APIs) |
| R6 Clerk RS256 after app logout | Medium→treated as Critical in 4B brief | Fixed — app JWT only for API auth; Clerk sid revoke on logout; clerk-sync checks sid |
| R2 myapi parity | High | Fixed — `/auth/mfa/verify`, password-reset routes, suspend revoke (local tree) |
| R3 Suspend soft-success | High | Fixed — fail-closed revoke; suspended status rejected in `get_current_user` |
| R4 Password-reset enumeration | High | Fixed — cooldown no longer raises client-visible 429; Redis NX cooldown |
| R5 Distributed MFA | Medium/High | Fixed — Redis-backed MFA with WATCH consume; memory only when allowed |
| R8 myapi not a git repo | High (process) | **Inspected; not initialized** — see myapi section |

---

## 1. Admin MFA bypass (R1)

**Change:** After admin password success on `POST /auth/login`, both APIs call `mfa.login_mfa_required` → `issue_challenge` instead of `create_token`.  
`/auth/admin-login` and admin `/auth/clerk-sync` already gated; customer MFA prefs also enforced on myapi login.

**Files:** `backend/server.py`, `myapi/server.py`

---

## 2. Clerk session after app logout (R2 / R6)

**Behavior (honest):**

- App logout revokes app `jti` **and** user-wide sessions.
- Optional `clerk_token` in logout body (or remembered sid map) marks that **Clerk sid** unusable for **Samphone** `clerk-sync` → app JWT.
- This does **not** call Clerk’s server revoke API — the Clerk browser session may remain until Clerk expires it.
- `_email_from_access_token` **rejects** RS256/Clerk bearers; only HS256 app JWTs authorize APIs.
- `clerk-sync` calls `assert_clerk_session_not_revoked(sid)` before minting; successful sync `remember_clerk_session`.

**Stage 2B linking** unchanged (`clerk_account_linking`).

**Files:** `backend/security_hardening.py`, `backend/server.py`, `myapi/security_hardening.py`, `myapi/server.py`

---

## 3. myapi source-control findings (R8)

| Question | Finding |
|----------|---------|
| Why not a git repo? | Tree under `/Users/yugrajsingh/Downloads/myapi` has **no `.git`**. Appears maintained as an extracted/mobile API workspace (sibling `myapi-backend-download.tar.gz`, local `.security-backups/`, `.gitignore` present). |
| Source of truth | **Independently maintained** mobile API tree (parity modules synced carefully from webapi; `server.py` kept platform-specific). |
| Remotes / history | None in-tree. Tarball/backups are local artifacts, not a remote. |
| Safe to `git init`? | **Not done.** Per Stage 4B rules: ownership/history not sufficient to claim a new remote without explicit approval. |
| Resolution this stage | Implement + test fixes **in place**; document that versioning/push of myapi requires a separate approved repo/bootstrap step that will not wipe unrelated local work. |

**myapi auth routes added/updated:**

- `POST /auth/mfa/verify`
- `POST /auth/password-reset/request`
- `POST /auth/password-reset/confirm`
- Suspend → `revoke_user_sessions` (+ clerk sid)
- Login MFA for admin shortcut + customer prefs

---

## 4. Suspension fail-closed (R3)

- `revoke_user_sessions` failure → **503** (no “deferred success”).
- `get_current_user` / MFA verify reject `wholesaleStatus == suspended` (admins exempt).

---

## 5. Password-reset enumeration (R4)

- `issue_challenge` cooldown returns silently (Redis `SET NX` when available).
- Request route always `{ok: true}` for well-formed emails; never re-raises 429 from cooldown.

---

## 6. Distributed MFA (R5)

- Challenges stored in Redis (`samphone:mfa:`); HMAC-hashed codes.
- Atomic consume via Redis `WATCH`/`MULTI`.
- Staging/prod: memory disallowed unless `MFA_ALLOW_MEMORY=1`.
- Staging no longer logs OTP by default (`MFA_LOG_CODES` opt-in for local only).

---

## Exact changed files

### samphone-main (webapi)

- `backend/mfa.py` (rewrite)
- `backend/password_reset.py`
- `backend/security_hardening.py`
- `backend/server.py`
- `backend/website_routes.py`
- `backend/.env.example`
- `backend/tests/test_auth_session_stage4b.py` (new)
- `SAMPHONE_STAGE4B_AUTH_REMEDIATION.md` (this file)

### myapi (local, not git)

- `mfa.py`, `password_reset.py`, `security_hardening.py`, `server.py`
- `tests/test_auth_session_stage4b.py`

### Database

**None.**

---

## Tests

### Commands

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
```

### Actual results

| Suite | Result |
|-------|--------|
| Webapi Stage 2–4 + 4B | **95 passed** |
| myapi Stage 4 + 4B | **33 passed** |

Coverage includes: admin MFA gate, MFA replay/brute-force, clerk sid revoke, logout-style revoke, password-reset silent cooldown, suspend fail-closed, concurrent MFA consume, MFA Redis-required fail-closed.

---

## Remaining risks

1. **myapi unversioned** — staging deploy lineage still depends on manual copy until a repo is approved.
2. **Clerk cookie** may remain client-side after app logout until Clerk expires it; Samphone blocks app JWT minting for that sid only.
3. **Frontend** should send `clerk_token` on logout when available so sid revoke is reliable without a prior `remember_clerk_session` map.
4. **Multi-worker Redis** for MFA/revoke must be configured on staging (`MFA_ALLOW_MEMORY=0`, `JWT_REVOKE_ALLOW_MEMORY=0`).
5. **Android SecureStore** still out of tree.
6. **sessionStorage XSS** residual unchanged (not weakened).

---

## Rollback

```bash
# samphone-main — revert Stage 4B commit(s) on staging branch
git revert <STAGE4B_COMMIT_HASH>

# Or restore Stage 4 modules from c7af792 / pre-4B paths:
git checkout c7af792 -- \
  backend/mfa.py backend/password_reset.py backend/security_hardening.py \
  backend/server.py backend/website_routes.py backend/.env.example
rm -f backend/tests/test_auth_session_stage4b.py

# myapi — restore from .security-backups/ or prior copies (no git history)
```

No DB migration to roll back.

---

## Staging commit hashes

- Prior Stage 4A review: `db2bbe5`
- Stage 4B remediation: *(filled after commit)*

---

## Stop

Staging implementation and tests complete. **Do not deploy.** Await independent review and explicit production approval.
