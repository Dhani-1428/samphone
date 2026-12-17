# SAMPHONE Stage 4D — Final Admin MFA and Source Control Remediation

**References:** `SAMPHONE_STAGE4C_INDEPENDENT_SECURITY_REVIEW.md` (`f5ff936`), `SAMPHONE_STAGE4C_MYAPI_AUTH_SNAPSHOT.sha256`.  
**Scope:** staging / local only. **No** production access, deploy, DB change, or live session revocation.  
**Preserved:** Stages 2–4C policies; myapi tarball / `.security-backups/` / sibling trees untouched; **no blind `git init`** on myapi.

## Verdict

| Blocker (Stage 4C) | Resolution |
|--------------------|------------|
| `/auth/register` (and elevation) can mint admin JWT without MFA | **Fixed** — `_issue_app_jwt_or_mfa` on register, verify-email, login, admin-login, clerk-sync |
| myapi has no Git lineage | **Mitigated (process)** — preserved archive + versioned `artifacts/myapi-auth-baseline/`; dedicated myapi remote still needs **separate approval** |
| Redis topology / memory flags | **Documented + tested** — staging fail-closed flags in `.env.example`; unit proof of 503 without Redis; **no production config changed** |

**Not production-approved.** Await Stage 4E independent review before Stage 5.

---

## 1. Admin registration MFA bypass — findings and fixes

### Finding

Stage 4C High: any path that elevates an inbox to `role=admin` and then calls `create_token` without MFA yields a privileged app JWT. Concrete surfaces:

| Path | Pre-4D behavior |
|------|-----------------|
| `POST /auth/register` when `_elevate_clerk_admin` → admin | Returned `access_token` immediately (defense gap even though `ADMIN_EMAIL` is reserved) |
| `POST /auth/verify-email` after elevate | Could mint JWT without MFA |
| Password / Clerk admin paths | Already MFA-gated in 4B; consolidated onto one helper in 4D |

### Fix

New helper **`_issue_app_jwt_or_mfa`** (webapi + myapi `server.py`):

- If `mfa.login_mfa_required(user)` → return MFA challenge (`mfa_token`), **no** `access_token`.
- Else → mint HS256 app JWT (only when `REQUIRE_ADMIN_MFA=0` for admins).

Wired into:

- `register` (admin / `is_admin_email`)
- `verify-email` (after `_elevate_clerk_admin`)
- `/auth/login` admin shortcut
- `/auth/admin-login`
- `/auth/clerk-sync` admin allowlist + auto-verify branch
- Existing `_issue_app_token_or_verification` (verified users)

**Pending MFA cannot access admin endpoints:** MFA challenge tokens are opaque OTP session ids, not HS256 app JWTs — `get_current_user` / `get_current_admin` reject them (covered by tests).

**Customer registration:** unchanged — still email-verification pending payload; no admin MFA.

**Existing admin permissions:** preserved after successful MFA verify (`/auth/mfa/verify`).

---

## 2. myapi source control

| Item | Status |
|------|--------|
| Live tree `/Users/yugrajsingh/Downloads/myapi` | Still **not** a git repo |
| `git init` | **Not performed** (requires separate explicit approval + remote plan) |
| Stage 4C checksums | Intact (`SAMPHONE_STAGE4C_MYAPI_AUTH_SNAPSHOT.sha256`); stable modules still match |
| Stage 4D `server.py` | Hash changed `0b668bec…` → `c2b42b90…` (expected) |
| Preserved archive | `.security-backups/myapi-stage4d-baseline-20261217T173917Z/` |
| Versioned baseline in samphone-main | `artifacts/myapi-auth-baseline/` + `SAMPHONE_STAGE4D_MYAPI_AUTH_SNAPSHOT.sha256` |
| Tarball / older backups | Untouched |

**Canonical relationship to webapi:** `jwt_session.py`, `mfa.py`, `password_reset.py` remain byte-identical; `server.py` / `security_hardening.py` stay platform-specific with auth-gate parity.

**Approval still required to:** initialize a dedicated myapi git repository and push a remote.

---

## 3. Shared Redis topology (staging verification — no prod changes)

### Required topology

```
[webapi workers :8006] ──┐
                         ├──▶  Redis (single instance / cluster)
[myapi workers  :8000] ──┘         │
                                   ├─ samphone:authrevoke:*
                                   ├─ samphone:mfa:*
                                   ├─ samphone:pwreset:*
                                   └─ email-verify / clerk-link prefixes
```

Both APIs **must** share:

- Same `REDIS_URL`
- Same `JWT_SECRET`, `JWT_ISSUER`, `JWT_AUDIENCE`
- Same revoke / MFA prefixes
- `ENVIRONMENT=staging` (or prod) with memory fallbacks **off**

### Staging flags (documented in `backend/.env.example`)

```
JWT_REVOKE_ALLOW_MEMORY=0
JWT_REVOKE_REQUIRE_REDIS=1
MFA_ALLOW_MEMORY=0
MFA_REQUIRE_REDIS=1
PASSWORD_RESET_ALLOW_MEMORY=0
PASSWORD_RESET_REQUIRE_REDIS=1
EMAIL_VERIFY_ALLOW_MEMORY=0
EMAIL_VERIFY_REQUIRE_REDIS=1
```

### Verification this stage

- Unit: MFA / revoke / password-reset **503** when Redis missing and memory disallowed.
- Unit: independent module instances do **not** share memory revoke maps (documents why Redis is mandatory).
- **Production Redis / Nginx / env were not modified.**

---

## Exact files changed

### samphone-main (webapi)

- `backend/server.py` — `_issue_app_jwt_or_mfa`; register / verify-email / login / admin-login / clerk-sync
- `backend/.env.example` — Stage 4D Redis topology comments
- `backend/tests/test_auth_session_stage4d.py` — new
- `artifacts/myapi-auth-baseline/**` — versioned myapi auth snapshot
- `SAMPHONE_STAGE4D_MYAPI_AUTH_SNAPSHOT.sha256`
- `SAMPHONE_STAGE4D_FINAL_AUTH_REMEDIATION.md` (this file)
- `.security-backups/myapi-stage4d-baseline-*` (local preserve; may be gitignored)

### myapi (local tree, not git)

- `server.py` — same MFA helper wiring
- `tests/test_auth_session_stage4d.py` — new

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
  tests/test_auth_session_stage4d.py \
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
  tests/test_auth_session_stage4d.py \
  tests/test_clerk_account_linking_stage2b.py \
  tests/test_vat_verification_stage3.py \
  tests/test_vat_verification_stage3a.py \
  -q --tb=line
```

### Actual results

| Suite | Result |
|-------|--------|
| Webapi Stage 2–4D | **105 passed** |
| myapi Stage 4–4D + 2B/3 | **79 passed** |

Stage 4D coverage includes: admin register without MFA → challenge; successful MFA → JWT; inbox elevation; Clerk admin gate; pending MFA ≠ bearer; customer path; Stage 4C checksum stability; Redis fail-closed; cross-API jwt identity; memory split-brain documentation.

---

## Remaining risks

1. **myapi still lacks its own git remote** — deploy lineage depends on `artifacts/myapi-auth-baseline/` + manual sync until approved.  
2. **Staging Redis must be wired in real staging env files** — this stage only documents + unit-tests; no server env edited on VPS.  
3. **Clerk cookie** residual (sid revoke still Samphone-side).  
4. **Frontend** should send `clerk_token` on logout.  
5. Live multi-worker Redis integration not executed here.  
6. `REQUIRE_ADMIN_MFA=0` remains an intentional kill-switch — treat as misconfig in staging/prod.

---

## Rollback

```bash
# samphone-main — revert Stage 4D commit(s)
git revert <STAGE4D_COMMIT_HASH>

# Or restore pre-4D helpers from Stage 4B:
git checkout 57dbb1c -- backend/server.py backend/.env.example
rm -f backend/tests/test_auth_session_stage4d.py

# myapi — restore server.py from Stage 4C-era archive or
#   .security-backups/myapi-stage4d-baseline-*/server.py (prefer last known-good)
# Do not delete tarballs.
```

No DB migration to roll back.

---

## Staging commit hashes

- Stage 4C review: `f5ff936`
- Stage 4B remediation: `57dbb1c`
- Stage 4D remediation: `181b53aa2504cc3e5244235bb4b30b4984155e32`

---

## Stop

Staging remediation and tests complete. **Do not deploy.** Next: Stage 4E independent final authentication review before Stage 5.
