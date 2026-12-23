# Samphone Clerk TLS root cause — `clerk.samphone.eu`

**Date (UTC):** 2026-12-23  
**Mode:** READ-ONLY. No DNS, certificate, Nginx, or Clerk Dashboard changes.

---

## Verdict

| Finding | Class |
|---|---|
| TLS handshake to `https://clerk.samphone.eu` fails (alert 40, no peer cert) | RELEASE BLOCKER |
| Same failure for `accounts.samphone.eu` | RELEASE BLOCKER |
| VPS Nginx does **not** terminate `clerk.samphone.eu` | VERIFIED LIVE (expected) |
| DNS CNAME chain points at Clerk Frontend API | VERIFIED LIVE |
| Apex CAA empty (not blocking issuers) | VERIFIED LIVE |
| APIs configured with `CLERK_JWT_ISSUER=clerk.samphone.eu` + `pk_live_…` | VERIFIED LIVE |
| Repair requires Clerk Dashboard / DNS operator action | APPROVAL REQUIRED |

---

## Evidence

### Handshake (external Mac + VPS)

```text
openssl s_client -connect clerk.samphone.eu:443 -servername clerk.samphone.eu
→ sslv3 alert handshake failure / alert number 40
→ no peer certificate available
→ Cipher is (NONE)
```

Same on IPv4 (`104.18.34.146`) and IPv6.  
`curl https://clerk.samphone.eu/` → exit 35, HTTP code 000.

Baseline: `https://samphone.eu/` → HTTP 200, TLS verify OK.  
`https://clerk.accounts.dev/` → cert `CN=clerk.accounts.dev` (Google Trust Services WE1), HTTP 200.

### DNS

| Name | Record |
|---|---|
| Zone NS | `artemis.dns-parking.com` / `hermes.dns-parking.com` (Hostinger) |
| `clerk.samphone.eu` | CNAME → `frontend-api.clerk.services` → Cloudflare (`worker.clerkprod-cloudflare.net`) A/AAAA |
| `accounts.samphone.eu` | CNAME → `accounts.clerk.services` (same CF edge behaviour) |
| `clkmail` / DKIM | Present → `mail.*/dkim*.uevto5hjmeo9.clerk.services` |
| Apex CAA | empty |

### HTTP on port 80

`curl -I http://clerk.samphone.eu/` → **409 Conflict**, `Server: cloudflare`, CF-RAY present.

### Nginx on VPS

- Enabled vhosts: `samphone.eu`, `samphone.cloud`, `default`
- **No** `server_name clerk.samphone.eu`
- CSP on `samphone.eu` **allows** `https://clerk.samphone.eu` in script/frame/connect — correct intent, but origin TLS is broken upstream of the VPS

### Application config (secrets redacted)

| Location | Observation |
|---|---|
| webapi + myapi `.env` | `CLERK_JWT_ISSUER` host = `clerk.samphone.eu`; publishable key prefix `pk_live_` |
| Live frontend assets | Multiple bundles reference `clerk.samphone.eu` |

---

## Root cause

**Not a VPS Nginx/certbot problem.** Traffic never hits `/var/www` for this hostname.

DNS correctly delegates the Frontend API subdomain to Clerk’s Cloudflare edge. That edge **does not present a certificate for `clerk.samphone.eu`**, so TLS fails before HTTP. Typical causes (Clerk docs):

1. Production certificates not deployed / still pending in Clerk Dashboard (“Deploy certificates”).
2. Custom domain verification incomplete or stuck.
3. Less likely here: Cloudflare **orange-cloud proxy on the customer zone** — this zone is Hostinger DNS-parking (not CF). The CF hop is Clerk’s own edge.
4. CAA blocking — **ruled out** (empty CAA on apex).

HTTP **409 Conflict** from Cloudflare is consistent with an incomplete Clerk custom-domain/SSL provisioning state, not a Samphone app bug.

---

## Minimal repair plan (no weaken TLS / no CSP loosening)

1. **Operator:** Clerk Dashboard → Production → Domains  
   - Confirm Frontend API domain = `clerk.samphone.eu`  
   - Confirm DNS checklist green  
   - Click **Deploy certificates** / retry issuance if pending  
2. **Wait** for cert provisioning (minutes; rarely up to 48h).  
3. **Verify (external):**

```bash
echo | openssl s_client -4 -connect clerk.samphone.eu:443 -servername clerk.samphone.eu 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates
curl -sS -o /dev/null -w "%{http_code} %{ssl_verify_result}\n" https://clerk.samphone.eu/
```

Expect: certificate issued for `clerk.samphone.eu` (or valid SAN), HTTP not handshake-fail.  
4. Repeat for `accounts.samphone.eu` if Account Portal is used.  
5. Smoke: website login / Clerk JS load from `clerk.samphone.eu`.

**Do not:** disable cert validation, loosen CSP to hide failures, point CNAME at the VPS, or “fix” by switching issuer env without Dashboard alignment.

### Temporary risk mitigation (only if approved separately)

If launch cannot wait: document ACCEPTED RISK or approve a coordinated fallback to Clerk’s default `*.accounts.dev` Frontend API **and** matching env + frontend publishable domain — that is a product change, not a silent VPS tweak.

---

## Approval gate (no agent DNS/cert write)

```text
Authorize Clerk Dashboard certificate deploy / domain retry for clerk.samphone.eu
```

Agent role after approval: re-test TLS from external client; update status reports. DNS edits at Hostinger only if Dashboard shows missing/wrong records — each edit needs its own named approval.
