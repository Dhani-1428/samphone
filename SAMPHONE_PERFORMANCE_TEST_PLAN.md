# Samphone performance test plan

Use this after an approved fix. Do not run it as a load test against production. Three sequential samples are enough. Do not print tokens, passwords, or customer rows.

Record the same numbers before and after, from the VPS itself (`127.0.0.1`) and once from outside. Localhost shows the server. The public call includes network time and will stay roughly 150–300 ms even when the server is fast.

## Baseline already recorded (14 December 2026)

Do not replace this baseline with guesses. Re-measure and compare to these figures.

| Check | Baseline |
|---|---|
| VPS load | 0.01, 0.05, 0.07 |
| RAM available | about 13 GiB of 15 GiB |
| Redis keys / memory | 30 keys, 2.54 MB, 0 evictions |
| MySQL ping | 21.5 ms |
| Title `LIKE '%iphone%'` limit 12 | 21.2 ms, index `type_status_date` |
| Website `GET /api/products?limit=8` warm | about 4 ms |
| Website `GET /api/products-search?q=iphone%2013&limit=12` | 0.600–0.662 s, three times, not faster on repeat |
| Website `GET /api/products?limit=1&q=a600` | 3.304 s |
| Website `GET /api/home-rails?limit=18&part=all` | 0.055 s then about 0.006 s, 194,549 bytes |
| Mobile `GET /api/products-search?q=iphone%2013%20pro%20max` | 1.339 s twice |
| Mobile `GET /api/products-search?q=samsung%20a600&limit=12` | 3.834 s once |
| Live shop JS preload, gzip | 487,354 bytes, of which admin is 225,164 |
| Public `https://samphone.eu/` HTML | 163–250 ms, `no-store` |
| Public warm `/cloud-api/products?limit=8` | about 170–258 ms |

Missing then, and still required after a fix if you want the score: Lighthouse, field LCP/INP/CLS, Android startup trace, Nginx `request_time` percentiles (the log format does not store it today).

## Website

1. `curl -sI` the live `index.html` and confirm `Cache-Control` is still no-store for HTML.
2. Download the HTML and list `modulepreload` URLs. After the admin fix, `admin-*.js` must be absent from that list. After opening the admin route in a browser, the admin chunk must still load and the admin screen must render.
3. `curl -H 'Accept-Encoding: gzip' -o /dev/null -w '%{size_download}'` each remaining preload. Shop gzip JS should fall by about the admin file's 225 KB. CSS should stay gzipped.
4. Hard-refresh the homepage. Rails should appear from one home-rails call. The network panel should not fan out a search per rail when home-rails already filled them.
5. Open a product, the cart, and checkout as far as the payment sheet. Stripe must still load. Do not complete a live charge unless a test key is in use.
6. Sign in. Prices for a wholesale account must not match a cached anonymous response. Check the Redis key or the `X-Catalog-Cache` behaviour: anonymous and wholesale are different buckets.
7. Apple menu and `/brand/apple`: iPhone 13, 13 Pro, 13 Pro Max, and the 18 series still listed, including models with no products.
8. Samsung Galaxy A600: "SAMSUNG GALAXY A600 HEADPHONE JACK" stays under parts. A 3.5 mm adapter or earbuds stay under accessories.
9. Optional, when a Lighthouse run is available: run it once on the homepage and once on a product page, mobile and desktop. Record LCP, INP, CLS. There is no previous score to compare; this becomes the first score.

## Android

No VPS file proves the Expo app. Test a release or dev build from `samphone-app-main`.

1. Cold start to the first home row. Time splash hide. It should not wait on a multi-second search after the startup change.
2. Scroll a catalogue of more than one screen. The list must not go blank (the Fabric `FlatList` failure this code already avoids).
3. Search "iphone 13". Time to first results. After the API fix this should follow the server search time, not a 1–4 second stall.
4. Sign in with Clerk. Open cart. Start a test payment and cancel. Auth and Stripe must behave as before.
5. If Android Studio or a device trace is available, record time-to-interactive once. This audit has no previous trace.

## Mobile API

From the VPS, three times each, `curl` to `127.0.0.1:8000`:

- `GET /api/health` — still reports `catalog_ok` without printing secrets. Time may stay near 50 ms until health is split.
- `GET /api/products?limit=8` — stay within a few milliseconds when warm.
- `GET /api/products-search?q=iphone%2013%20pro%20max&limit=12` — second and third call should be near the Redis-hit list time if caching shipped. First call should be near the title-query range (tens of milliseconds), not 1.3 seconds.
- `GET /api/products-search?q=samsung%20a600&limit=12` — the 3.8 second sample should not recur.
- While one search runs, a second `GET /api/products?limit=8` should not wait out the search. Today one worker can stall it.

Confirm a product that only matches inside `post_content` is either still found (if that match was kept) or listed in the change notes as intentionally dropped.

## Website API

Same three-call pattern on `127.0.0.1:8006`:

- `GET /api/products-search?q=iphone%2013&limit=12` — repeat must not stay at 0.60–0.66 seconds.
- `GET /api/products?limit=1&q=a600` — must not stay at 3.3 seconds.
- `GET /api/products?limit=24&offset=240` — record the cache-miss time. Baseline is 0.491 seconds.
- `GET /api/home-rails?limit=18&part=all` — body stays useful; time stays at a few milliseconds when warm.
- `GET /api/categories` and `GET /api/brands/all/models` — if payloads are trimmed, confirm the menu tests in the website section still pass.
- Response headers for a public list should still be cacheable (`public, max-age=60` was observed on `/cloud-api/products`). Authenticated responses stay private.

## MySQL

Read-only checks only, unless an approved migration is the change under test.

- Repeat the title `LIKE` timing. It should stay around 21 ms. A search fix should not make this slower.
- `EXPLAIN` the new search statement. It should not show a scan of `wp_postmeta` (823,021 rows) for a normal title query.
- Do not add indexes during this test.
- If a later approved migration adds an index, `EXPLAIN` before and after, and run the three search URLs again.

## Redis

- `INFO keyspace` and `INFO stats` before and after a few searches. Hits should rise when the same search repeats. Evictions should stay 0.
- Key count may grow past 30. That is expected.
- Confirm no key name contains a token, email, or card id. Public catalogue keys only.
- Restart one API worker and repeat a product list. The Redis list cache should still hit. The in-process home-rails cache will miss once per worker; that is current behaviour unless home-rails is moved to Redis.

## Nginx and VPS

- After a storefront publish, hashed asset URLs change and old assets remain cacheable. HTML must still be no-store.
- Rate limits stay: `/cloud-api/` burst 80, `/cloud-api/auth/` burst 10, preview unlock burst 5.
- `gzip` still present on JS and CSS.
- Load average should stay near idle. A spike during a single browse is a reason to stop and look at the new SQL.
- Do not change `worker_processes`, timeouts, or TLS settings as part of the test.

## Regression gates (must pass before the next fix)

- Login and session still work on the site and in the app.
- Anonymous users do not see wholesale prices.
- Cart and the payment sheet still open.
- A600 headphone jack stays a part.
- iPhone 13 and 18 series stay in the menus.
- API logs still write. Rate limits still answer 429 when exceeded. Do not turn them off to make a test pass.
- No schema migration and no Redis/Nginx edit unless that specific item was approved.

## What this plan does not do

- No concurrent flood, no `ab`/`wrk` against the public site.
- No `SELECT` that prints product or customer rows. ID counts only.
- No comparison to a Lighthouse score that was never captured.
