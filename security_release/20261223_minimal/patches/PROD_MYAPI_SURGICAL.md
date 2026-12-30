# Production myapi surgical patch (review before apply)

Target: `/var/www/myapi/server.py`  
Compatible with production modules already present: `security_hardening.revoke_*`, `assert_token_not_revoked`, `session_security`.  
**Does not require** `jwt_session.py`.

Backup first:  
`cp -a /var/www/myapi/server.py /root/security-rollback-20261223/myapi-server.py.bak`

---

## 1) Imports from `security_hardening`

Add to the existing `from security_hardening import (` block:

```python
    assert_token_not_revoked,
    revoke_jti,
    revoke_ttl_seconds_from_claims,
    revoke_user_sessions,
```

---

## 2) `create_token` — add jti/iat (backward compatible)

Replace production:

```python
def create_token(email: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": email, "exp": expire}, JWT_SECRET, algorithm=JWT_ALGORITHM)
```

With:

```python
def create_token(email: str) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(
        {
            "sub": email,
            "exp": expire,
            "iat": now,
            "jti": str(uuid.uuid4()),
        },
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )
```

(`uuid` is already imported on production.)

---

## 3) Enforce revocation on decode

In `_email_from_access_token` / `get_current_user` JWT path, after successful `jwt.decode(...)`:

```python
        assert_token_not_revoked(payload)
```

Apply wherever app JWTs are accepted for authentication.

---

## 4) Logout route

Insert **immediately after** `@api_router.get("/auth/me")` handler (before `/auth/export`):

```python
@api_router.post("/auth/logout")
async def logout(creds: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """Invalidate the current app JWT. Older tokens without jti are cut over by email."""
    if creds is None:
        return {"ok": True, "revoked": False}
    try:
        payload = jwt.decode(
            creds.credentials,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            options={"verify_exp": False},
        )
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc
    jti = str(payload.get("jti") or "").strip()
    email = str(payload.get("sub") or "").strip().lower()
    ttl = revoke_ttl_seconds_from_claims(payload)
    if jti:
        revoke_jti(jti, ttl_sec=ttl)
    if email:
        revoke_user_sessions(email, ttl_sec=ttl)
    if not (jti or email):
        raise HTTPException(status_code=401, detail="Invalid token")
    return {"ok": True, "revoked": True}
```

---

## 5) Clerk-sync pending gates

Inside `clerk_sync`:

**Admin branch** — after `seed_admin_user` succeeds, **before** `update_user` / `create_token`:

```python
        from session_security import raise_if_pending_blocks_login
        raise_if_pending_blocks_login(user)
```

After admin `update_user` / identity bind, **before** token mint:

```python
        raise_if_pending_blocks_login(user)
```

**Existing customer branch** — after `find_user`, **before** building updates / `update_user`:

```python
        if existing:
            from session_security import raise_if_pending_blocks_login
            raise_if_pending_blocks_login(existing)
```

**Before final `create_token` / return** on the non-admin path:

```python
    from session_security import raise_if_pending_blocks_login
    raise_if_pending_blocks_login(user)
```

Never clear `session_security_pending` inside clerk-sync.

---

## Post-apply checks (authorized restart only)

```bash
python3 -m py_compile /var/www/myapi/server.py
systemctl restart myapi.service   # ONLY with explicit authorization
curl -sS -X POST http://127.0.0.1:8000/api/auth/logout   # expect 200 {"ok":true,"revoked":false}
```
