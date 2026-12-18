# SAMPHONE — Frontend deployment review

**Date:** 2026-12-18  
**Status:** Ready for **frontend-only** deploy **after your explicit approval**.  
**This mission did not deploy, publish, restart services, or change DNS/Cloudflare/Nginx/DB.**

## Scope to deploy

Frontend build output from `artifacts/samphone` only:

- `dist/public/**` (or host-equivalent static root)
- No backend, no migrations, no catalogue sync, no env/secret changes

## Commit `50ddb82`

**Reused** (already on branch). Routing fix retained; helper extraction + tests layered on top.

## Rollback

1. Redeploy previous known-good frontend artifact (prior `index-*.js` / asset set).
2. Or `git revert` the frontend mission commit(s) on `catalogue/complete-perfection` and rebuild.
3. Do **not** roll back databases or catalogue for this change set.

## Suggested future deploy commands (DO NOT RUN without approval)

```bash
cd /path/to/samphone-main/artifacts/samphone
pnpm install
pnpm build
# Then copy dist/public to the web root using your existing Hostinger/rsync/CI path.
# Example shape only — adjust to your real playbook:
# rsync -av --delete dist/public/ user@host:/var/www/samphone-main/artifacts/samphone/dist/public/
```

Exact production pathing, service users, and CDN purge remain **your** runbook.

## Safety

| Item | Assessment |
|------|------------|
| Auth / Clerk / JWT | Preserved; Account still gated on `authReady` / `user` |
| Payments | Untouched |
| Catalogue data | Untouched |
| Secrets | Not logged; error redaction added |
| Frontend-only | Yes |

## Still needs your approval

1. Production frontend publish / rsync / CDN purge  
2. Any backend/webapi restart (not required for these fixes)  
3. Live signed-in Account verification on production/staging  
4. Optional Lighthouse pass after deploy  
5. Staging catalogue backlog work (untouched; separate stream)

## Remaining risks

- Signed-in Account not live-verified in this environment  
- Main JS still large (~900 KB); further vendor splitting possible later  
- WP `-WxH` derivatives may 404 for some SKUs → `CatalogImage` falls back to original (extra request once)
