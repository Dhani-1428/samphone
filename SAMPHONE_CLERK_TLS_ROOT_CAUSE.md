# Samphone Clerk TLS diagnostic — `clerk.samphone.eu`

**Date (UTC):** 2026-12-29  
**Mode:** Read-only. No DNS, certificate, Nginx, Clerk Dashboard, auth, or service restart changes.  
**Result:** **BLOCKED**

TLS verification was not disabled. No private keys, tokens, or secret values are recorded here.

---

## 1. Root cause

`clerk.samphone.eu` resolves correctly to Clerk’s Frontend API on Cloudflare, but that edge does not present a certificate for this hostname. The TLS handshake fails with alert 40 before any certificate is served.

This is a Clerk custom-domain certificate / hostname provisioning problem. It is not a VPS Nginx or Certbot problem. The same Cloudflare edge successfully serves `clerk.samphone.cloud`.

`accounts.samphone.eu` has the same failure.

---

## 2. Evidence

### DNS

| Name | Result |
|---|---|
| `samphone.eu` NS | `artemis.dns-parking.com`, `hermes.dns-parking.com` |
| `samphone.eu` CAA | Empty |
| `clerk.samphone.eu` | CNAME `frontend-api.clerk.services` → `worker.clerkprod-cloudflare.net` |
| `clerk.samphone.eu` A | `104.18.34.146`, `172.64.153.110` |
| `accounts.samphone.eu` | CNAME `accounts.clerk.services` → same Cloudflare edge |
| `clerk.samphone.cloud` | CNAME `frontend-api.clerk.services` → same Cloudflare edge |
| `clkmail` / DKIM on `samphone.eu` | Present, pointing at Clerk mail hosts |

DNS for the Frontend API is in place. CAA is not blocking issuance.

### TLS

| Host | Result |
|---|---|
| `https://clerk.samphone.eu` | Handshake failure, alert 40, no peer certificate |
| `https://accounts.samphone.eu` | Handshake failure, alert 40 |
| `https://clerk.samphone.eu/.well-known/jwks.json` | Unreachable, curl exit 35 |
| TLS 1.2 to `clerk.samphone.eu` | Alert 40 |
| TLS 1.3 to `clerk.samphone.eu` | Alert 40 |
| `https://clerk.samphone.cloud` | TLS 1.3, certificate `CN=clerk.samphone.cloud`, verification OK |
| `clerk.samphone.cloud` certificate | Issuer Google Trust Services WE1, valid 2026-12-01 to 2027-03-01, chain length 3 |
| Same Cloudflare IP with SNI `clerk.samphone.cloud` | Handshake succeeds |

No certificate, expiry, or chain can be inspected for `clerk.samphone.eu` because the server never sends one.

### HTTP on port 80

| Host | Result |
|---|---|
| `http://clerk.samphone.eu` | `409 Conflict`, Cloudflare, body `error code: 1001` |
| `http://accounts.samphone.eu` | `409 Conflict`, Cloudflare, body `error code: 1001` |
| `http://clerk.samphone.cloud` | `301` to HTTPS |

Cloudflare documents error 1001 as a DNS resolution error returned with HTTP 409. Combined with the missing TLS certificate, this matches an incomplete Clerk custom-hostname / SSL deployment.

### Reverse proxy and renewal

- Nginx vhosts are `samphone.eu`, `samphone.cloud`, and default only.
- No `server_name clerk.samphone.eu`.
- Certbot certificates exist for `samphone.eu` and `samphone.cloud` only.
- Traffic for `clerk.samphone.eu` never reaches the VPS.
- CSP on `samphone.eu` still allows `https://clerk.samphone.eu`.

### Application configuration, secrets redacted

| Service | Clerk issuer |
|---|---|
| Website API | `https://clerk.samphone.eu` |
| App API | `https://clerk.samphone.cloud` |

The live website homepage bundle does not reference `clerk.samphone.eu`. Website shopper login uses the website API email/password endpoint. The website API still names the broken Clerk issuer, so any Clerk token verification against that host cannot fetch JWKS.

The Android/iPhone production Clerk host is `clerk.samphone.cloud`, which currently has a valid certificate.

Clerk Dashboard status could not be read in this pass. Local Clerk CLI authentication was not usable, and no Dashboard change was attempted.

Bounded 24-hour API log greps for `clerk` returned no matching lines.

---

## 3. Proposed correction

Smallest safe correction, not applied:

1. Open the Clerk Dashboard production instance that owns `samphone.eu`.
2. Confirm Domains shows Frontend API `clerk.samphone.eu` and Account Portal `accounts.samphone.eu`.
3. Confirm the DNS checklist is verified.
4. If certificates are pending or failed, use **Deploy certificates** or retry issuance.
5. Wait for issuance. Do not change Hostinger DNS unless the Dashboard shows a missing or incorrect record.
6. Re-test TLS from an external client.

Do not:

- Point `clerk.samphone.eu` at the VPS
- Disable TLS verification
- Loosen CSP
- Change live issuer configuration without a matching Dashboard and frontend change
- Restart production services for this repair

Approval phrase:

```text
Authorize Clerk Dashboard certificate deploy / domain retry for clerk.samphone.eu
```

---

## 4. Files or services affected

If approved, the change would be on Clerk’s side:

- Clerk production custom domain / certificate deployment
- Possibly Hostinger DNS only if Dashboard verification fails

No VPS Nginx, Certbot, API `.env`, frontend, or customer-account change is required for the certificate repair itself.

---

## 5. Rollback

No production change was applied in this diagnostic pass, so no rollback is required now.

If a later approved Dashboard retry fails, leave DNS and API configuration unchanged and keep launch **NO-GO**. Do not fall back to a development Clerk host without a separate product decision.

---

## 6. Verification results

| Check | Result |
|---|---|
| HTTPS certificate validity for `clerk.samphone.eu` | FAIL, no certificate presented |
| Correct hostname | DNS hostname is correct; TLS hostname cannot be validated |
| Complete certificate chain | Not available |
| TLS handshake | FAIL, alert 40 |
| JWKS endpoint | FAIL |
| Authentication endpoints on Clerk EU host | Not reachable over HTTPS |
| Login and logout with staging accounts | Not run; Clerk EU HTTPS is down |
| Callback URLs and session handling | Not verified on the broken host |
| Working comparison host `clerk.samphone.cloud` | PASS |

Public launch remains **NO-GO**.
