# Minimal security release — 2026-12-23

**Do not deploy commit `3b54d53` or copy entire local trees.**  
This package isolates dependency-closed drop-ins and surgical production edits.

## Drop-in files (copy after backup + approval)

| Source (this package) | Destination | Restarts |
|---|---|---|
| `shared/shipments_api.py` | `/var/www/myapi/shipments_api.py` and `/var/www/samphone-main/backend/shipments_api.py` | myapi + webapi |
| `shared/shipment_service.py` | `/var/www/myapi/services/shipment_service.py` and `/var/www/samphone-main/backend/services/shipment_service.py` | myapi + webapi |
| `shared/appdb_backup.py` | `/var/www/myapi/scripts/appdb_backup.py` | none (scripts only) |
| `shared/recaptcha.py` | `/var/www/samphone-main/backend/recaptcha.py` (webapi). myapi: only after confirming `server.py` imports `recaptcha` | webapi (and myapi if used) |

See `SHA256SUMS.txt`.

## Surgical patches (required — do not skip)

Production `server.py` cannot be replaced wholesale.

1. **`patches/PROD_MYAPI_SURGICAL.md`** — clerk-sync pending gates, JWT jti + revoke check, logout route  
2. **`patches/PROD_WEBAPI_SURGICAL.md`** — clerk-sync pending-before-mutate only  

## Environment (separate approval — never commit secrets)

| Variable | Purpose |
|---|---|
| `RECAPTCHA_SECRET_KEY` | Required for CAPTCHA to be truly enabled |
| `RECAPTCHA_SITE_KEY` | Public site key |
| `RECAPTCHA_REQUIRED=1` | Optional force fail-closed even outside production |
| `ENVIRONMENT=production` | With updated `recaptcha.py`, missing secret → 503 on protected actions |

After secrets are set, verify: `/api/security/public-config` → `recaptcha_enabled: true` and a protected POST without token returns 400 (not skip).

## Explicitly excluded

- Full local `server.py` (dirty / incompatible modules)
- `jwt_session.py` / `payment_integrity.py` / `payment_state.py` (not in this minimal cut)
- Frontend / Stage 1 performance / catalog image work
- Payment behavior changes
- Nginx / SSH changes
- Database migrations

## Rollback

Before copy: `cp -a <dest> /root/security-rollback-20261223/<name>.bak`  
Restart previous files + `systemctl restart <service>` only with authorization.
