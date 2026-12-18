# Server and Cloudflare Hardening Report

**Date:** 2026-12-18 · **No production Nginx/DNS/firewall changes**

## VPS (read-only expectations)

Prior audits documented Ubuntu services `samphone-webapi` / `myapi`, Nginx reverse proxy, MySQL, Redis. This mission did **not** SSH-harden or rewrite systemd on production.

### Proposed systemd tightening (apply only after compatibility test)

```
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ReadWritePaths=/var/www/.../logs /tmp/app-runtime
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
```

Validate app still writes logs, Redis socket/TCP, and MySQL.

### SSH / firewall

Do **not** disable SSH or lock firewall without out-of-band access. Checklist for owner: password auth off, root SSH off, allowlist admin IPs, UFW/nftables documented.

## Cloudflare (plan only)

| Step | Action | Rollback |
|------|--------|----------|
| 1 | Confirm orange-cloud on `samphone.eu` / `www` | DNS grey-cloud |
| 2 | Document origin IP; restrict origin :443 to Cloudflare IP ranges **only after** verified ranges + backup access | Remove allowlist |
| 3 | Nginx: trust Cloudflare real IP module; never trust raw `X-Forwarded-For` from untrusted clients | Revert real_ip config |
| 4 | WAF: challenge login/OTP/register; bypass cache on `/api/*` `/cloud-api/*` | Disable rules |
| 5 | Rate-limit auth endpoints at edge + app | Raise thresholds |

**Do not enable origin firewall lock until Cloudflare IP list and emergency access are verified.**
