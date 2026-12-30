# Production webapi surgical patch (review before apply)

Target: `/var/www/samphone-main/backend/server.py`  
**Do not deploy local `server.py` from commit `3b54d53`.** It contains unrelated dirty changes and imports modules production lacks.

Backup first:  
`cp -a /var/www/samphone-main/backend/server.py /root/security-rollback-20261223/webapi-server.py.bak`

---

## Clerk-sync: pending check before mutation

Production already calls `raise_if_pending_blocks_login` **after** mutations. Change ordering:

### Admin branch

After successful `seed_admin_user` / user load, **before** `update_user`:

```python
        raise_if_pending_blocks_login(user)
```

Keep the existing post-mutation `raise_if_pending_blocks_login(user)` before `create_token`.

### Existing customer branch

After `existing = await data_store.find_user(...)` (and any binding asserts), **before** building `updates` / calling `update_user`:

```python
        if existing:
            from session_security import raise_if_pending_blocks_login
            raise_if_pending_blocks_login(existing)
```

Keep the final pre-token `raise_if_pending_blocks_login(user)`.

Never clear pending via clerk-sync.

---

## Optional drop-in (separate approval)

`shared/recaptcha.py` → `/var/www/samphone-main/backend/recaptcha.py`  
Then configure `RECAPTCHA_SECRET_KEY` / site key via approved env process.  
Until the secret is set, production with `ENVIRONMENT=production` will **fail closed** (503) on CAPTCHA-protected actions — coordinate cutover carefully.

---

## Post-apply

```bash
python3 -m py_compile /var/www/samphone-main/backend/server.py
# restart ONLY with authorization
systemctl restart samphone-webapi.service
```
