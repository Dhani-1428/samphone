# Samphone performance remediation plan

This is a plan. It does not authorize a production change. Implement only after a separate approval, and do one change at a time so a regression can be tied to a single deploy.

Security work from Phase 1 and Phase 1B stays: authentication, rate limits, CSP, logging, and payment checks are not disabled or cached incorrectly.

No database migration is required for the first three items. Items that restart a service or change MySQL are marked.

## Priority order

1. Make public catalogue search cheap and cacheable (both APIs).
2. Stop preloading the admin bundle on the shop.
3. Move the `samphone_id_map` insert off the read path.
4. Android: paint the first screen without the full grid, and stop blocking splash on the slow search.
5. Only then consider a larger MySQL pool. Do not add API workers before step 1.
6. Trim category and model JSON after the menu is proven intact.
7. Leave Redis `maxmemory`, Nginx workers, gzip, and VPS size alone.

## 1. Search path — CRITICAL

**Applies to:** Mobile API (`/var/www/myapi`) and website API (`/var/www/samphone-main/backend`).

**Do:**

- Cache anonymous, retail-priced search responses in Redis with a short TTL (the list cache is already 120 seconds in config; search can use the same or shorter). Key by normalized query, filters, sort, limit, offset, and price audience. Do not store wholesale or user-specific prices under the public key.
- In `GET /products` the existing Redis branch already skips every request with `q`. Either stop sending browse traffic through `q`, or cache that branch with the same rules.
- Change `weighted_search_page` so the default search uses title, SKU, and indexed attributes. Do not `LIKE` the first 6,000 characters of `post_content` and do not run a stack of `EXISTS` subqueries per token unless a later, explicit "search descriptions" mode needs it.
- Keep the current SQL available behind a flag until the test plan's known products still appear.

**Do not:**

- Add a `FULLTEXT` index in this step.
- Raise `--workers`.
- Cache Authorization headers, JWTs, checkout, or Stripe objects.

**Expected impact:** Repeated search from 0.6–3.8 seconds toward a Redis hit (list hits are already about 4 ms) or an uncached title lookup (measured 21 ms for `LIKE '%iphone%'`).

**Risk:** Products that match only inside the long description disappear from default search. Wholesale prices could leak if the cache key ignores the viewer.

**Restart:** API process restart on deploy. No schema migration.

## 2. Admin preload — HIGH

**Applies to:** Production storefront build of `artifacts/samphone`.

**Do:**

- Keep admin out of the modulepreload graph of the shop `index.html`. A second Vite entry, or a dynamic import the entry does not statically analyze, is the mechanism.
- Keep `lazyRetry` on the admin routes.
- Do not merge the local GitHub `App.tsx` static admin imports. Those would make this worse.

**Expected impact:** Remove 225 KB gzip (704 KB raw) from every shop page load. The rest of the preload (React DOM, Radix, Motion, Clerk, shop index) remains, about 262 KB gzip plus 34 KB CSS.

**Risk:** Admin UI chunk 404 if the publish step drops it. Shop must not import it at startup.

**Restart:** Storefront publish only. Nginx and the APIs stay up. No migration.

## 3. Id-map write on read — MEDIUM

**Applies to:** `repositories/product_repository.py` on both APIs (website lines 216, 1120, 1554; mobile lines 224, 903, 1204).

**Do:** Write `samphone_id_map` during catalogue sync, not inside list and search.

**Expected impact:** One remote write removed from every search. The SELECT time remains until item 1 lands.

**Risk:** A product UUID that was only created on first read will 404 until sync writes it. Check `get_product_by_uuid` still resolves the public id.

**Restart:** API deploy. No new migration if the table already exists. Do not run a backfill that writes customer data; a one-off id-map fill from product ids is a separate approved job, not part of the request path.

## 4. Android startup and lists — HIGH

**Applies to:** Local Expo app `samphone-app-main/frontend` only. There is no JS bundle to patch under `/var/www/samphone-android`.

**Do:**

- Show home from the first `home-rails` payload. Prefetch other sections after the splash hides.
- Replace the Android `ScrollView` grid with a windowed list that has been checked on this React Native version. Do not switch back to a `FlatList` that blanks the screen.
- Leave Clerk, JWT handling, and Stripe as they are.

**Expected impact:** First screen is not held for a 1–4 second mobile-API search. Long catalogues do not mount every card.

**Risk:** Blank product lists if the list virtualizer hits the known Fabric bug. Payment and login regressions if startup order changes around Clerk.

**Restart:** A new app binary. No server migration. The app stays slow on search until item 1 is deployed.

## 5. Pool size — MEDIUM, approval required

**Do only after item 1 is in production and still shows queueing.**

Raise `CATALOG_MYSQL_POOL_SIZE` and `CATALOG_MYSQL_CONCURRENCY` together, by a small step, after reading the remote server's `max_connections` and current threads. This audit did not read those counters.

**Do not** set website API workers above 2, or mobile workers above 1, until search is fast. Extra workers multiply slow queries against a pool of 2 and a 21 ms remote ping.

**Restart:** API restart. No schema migration.

## 6. Payload trim — MEDIUM

After the Apple menu is covered by tests (iPhone 13 / 13 Pro / 13 Pro Max and the 18 series, including zero-count models):

- Navbar can consume a smaller models payload than the full 163–206 KB `/brands/all/models` body.
- Categories at 187 KB can be split the same way.

**Restart:** API deploy, possibly a storefront publish. No migration.

## Explicitly not in the first pass

| Idea | Why it waits |
|---|---|
| More uvicorn workers | Hides concurrency symptoms. The slow query still takes seconds and still hits a pool of 2. |
| Bigger VPS | Load 0.01, 13 GiB RAM free, disk 17%. |
| Redis `maxmemory` or flush | 2.54 MB, 0 evictions. A flush would drop the working list cache. |
| Brotli | Gzip is already on. Admin preload and search dominate. |
| Nginx worker or timeout edits | Timeouts are 60 seconds because search can approach that. Shorten them only after search is fast. |
| `FULLTEXT` or new indexes | Schema change. Try the cheaper SQL first. The title filter is already 21 ms with today's indexes. |
| Disabling rate limits, auth, or logging | Out of scope and unsafe. |
| Image recompression | Byte sizes were not measured. Do not block the first fix on it. |

## What can ship without a database migration

- Search SQL text change and Redis cache for public search (API restart on deploy).
- Removing the read-path id-map insert (API restart).
- Storefront build that drops the admin preload (static publish, no API restart).
- Android list and startup changes (app release).
- Smaller JSON for menus (API deploy).

## What needs a separate production approval

- Any `ALTER` / new index / `FULLTEXT`.
- Pool size, worker count, or timeout changes (service restart).
- Redis `maxmemory` or eviction policy (Redis restart).
- Nginx edits.
- Reading or truncating the MySQL slow-query log on the Hostinger host.
- A backfill that writes `samphone_id_map` in bulk.

## Deploy notes when a fix is later approved

- The live site is the VPS tree, not a pull of GitHub `main`. Do not merge GitHub `main` onto the VPS. The VPS history and the GitHub history diverge.
- Patch the VPS API or storefront in place. Rebuild only the storefront for item 2 (`npm run build` in `artifacts/samphone`). Restart only the API unit that was changed, and only when that restart is part of the approved step.
- Mobile API has no unit name in this audit. A restart method must be identified before that deploy, not improvised during it.
- Local GitHub `HomeCloudRails.tsx` is behind production (it still searches with `q=`). Do not copy the local file over the VPS homepage.
- Local and VPS `catalog-taxonomy.ts` also differ (back covers). Do not overwrite taxonomy while optimizing speed.
