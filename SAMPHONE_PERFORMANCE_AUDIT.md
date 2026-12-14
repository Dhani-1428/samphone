# Samphone performance audit

Read-only. No application code, database schema, Redis, Nginx, systemd, or production config was changed. No migrations, restarts, deploys, or load tests.

Audit date: 14 December 2026.

## Scope and sources

| Surface | What was inspected | What was not available |
|---|---|---|
| Website storefront | Production source and built files under `/var/www/samphone-main/artifacts/samphone`. Live `https://samphone.eu`. | Lighthouse. Field Core Web Vitals (LCP, INP, CLS). |
| Website API | `/var/www/samphone-main/backend`, systemd `samphone-webapi.service`, `127.0.0.1:8006`. | Request-time percentiles. Nginx combined logs do not record `request_time`. |
| Mobile API | `/var/www/myapi`, `127.0.0.1:8000`. | A systemd unit name. The process is a single uvicorn worker whose parent is PID 1. |
| Android | Production tree `/var/www/samphone-android` (native shell only). Expo source is local only: `/Users/yugrajsingh/Downloads/samphone-app-main/frontend`. | A device startup trace, a production JS bundle on the VPS, memory profiles. |
| MySQL | Read-only `SELECT 1`, `SHOW`, `information_schema` sizes, `SHOW INDEX`, and one `EXPLAIN` plus timed `SELECT` of IDs. | Slow-query log lines. Connection-status counters. |
| Redis | `INFO` and key-prefix counts. Values were not read. | — |
| Nginx / VPS | `nginx -T` settings, host load, memory, disk. | Brotli (not configured). |

Local GitHub source (`/Users/yugrajsingh/Downloads/samphone-main`) is called out when it differs from the VPS. Customer traffic uses the VPS.

Secrets, customer rows, Redis values, and product titles from the database were not printed.

## Measurements that exist

These are the only timings used below. Each figure is one sample unless a repeat is listed.

### VPS host

- Load average `0.01`, `0.05`, `0.07` after 57 days uptime.
- RAM: 15 GiB total, about 1.7 GiB used, about 13 GiB available. Swap unused.
- Disk: 193 GB volume, 32 GB used (17%).

### Redis (`127.0.0.1:6379`)

- `used_memory_human` 2.54M. `maxmemory` 0 (no cap). `evicted_keys` 0.
- `keyspace_hits` 833, `keyspace_misses` 313 (about 72.7% of recorded lookups hit).
- `db0`: 30 keys, 28 with a TTL. `expired_keys` 138. `total_commands_processed` 3023. `instantaneous_ops_per_sec` 0 at sample time.
- `mem_fragmentation_ratio` 5.93 on a 2.54 MB dataset. Absolute memory is small.
- Key-name scan: 28 keys share the `samphone` prefix. Values were not read.

### MySQL (remote Hostinger, not a process on this VPS)

- Ping from the VPS: 21.5 ms.
- `slow_query_log` ON. `long_query_time` 3 seconds. Log lines were not downloaded.
- Table sizes: `wp_posts` 52,443 rows, 290.6 MB data, 12.5 MB indexes. `wp_postmeta` 823,021 rows, 923.7 MB data, 141.4 MB indexes. `wp_term_relationships` 39,442 rows. `wp_terms` / `wp_term_taxonomy` about 2,100 rows each.
- `wp_posts` indexes: `PRIMARY`, `idx_posts_type_status_id`, `post_author`, `post_name`, `post_parent`, `type_status_date`.
- `wp_postmeta` indexes: `PRIMARY`, `idx_post_id_meta_key`, `idx_postmeta_key_value`, `meta_key`, `post_id`.
- `EXPLAIN` of published products whose title matches `LIKE '%iphone%'` `LIMIT 12`: `type=ref`, key `type_status_date`, about 36,076 rows examined, `Using index condition; Using where`. Planner time 20.9 ms. Query time 21.2 ms. 12 IDs returned. No row text was printed.
- A leading `%` cannot use a title btree. The type/status index still limits the scan, and that particular query is cheap.

### Website API on the VPS (`127.0.0.1:8006`, no public network)

| Request | Time to first byte | Body size |
|---|---|---|
| `GET /api/health` | 0.054 s, 0.046 s, 0.051 s | small |
| `GET /api/products?limit=8` after a public warm-up | about 0.004–0.005 s | — |
| `GET /api/products?limit=24&offset=240` (cache miss) | 0.491 s | 30,753 bytes |
| `GET /api/products-search?q=iphone%2013&limit=12` | 0.662 s, 0.649 s, 0.600 s | about 15 KB |
| `GET /api/products-search?q=galaxy%20s24` | 0.760 s, 0.630 s | — |
| `GET /api/products?limit=1&q=a600` | 3.304 s | 1,330 bytes |
| `GET /api/categories` | 0.055 s, 0.024 s, 0.010 s | 186,812 bytes |
| `GET /api/brands/all/models` warm | 0.011 s | 162,741 bytes |
| `GET /api/banners` | 0.012 s | 3,923 bytes |
| `GET /api/home-rails?limit=18&part=all` | 0.055 s, then 0.006 s, 0.007 s | 194,549 bytes |

Repeated search did not get faster. Repeated product lists and home-rails did.

### Mobile API on the VPS (`127.0.0.1:8000`)

| Request | Time to first byte |
|---|---|
| `GET /api/health` | 0.060 s, 0.053 s, 0.058 s |
| `GET /api/products?limit=8` warm | about 0.003–0.004 s |
| `GET /api/products-search?q=samsung%20a600&limit=12` | 3.834 s (one sample) |
| `GET /api/products-search?q=iphone%2013%20pro%20max` | 1.339 s, 1.339 s |

### Public network (includes internet RTT to the VPS)

| URL | Samples | Size / cache |
|---|---|---|
| `https://samphone.eu/` HTML | 163 ms, 250 ms, 165 ms | 9,429 bytes, `no-store` |
| Homepage JS without a gzip header | 360 ms, 324 ms, 395 ms | 265,442 bytes |
| `https://samphone.cloud/api/health` | 287 ms, 219 ms, 303 ms | 72 bytes |
| `https://samphone.cloud/api/products?limit=8` | 1051 ms, then 171 ms, 168 ms | about 10 KB |
| `https://samphone.eu/cloud-api/products?limit=8` | 891 ms, then 171 ms, 258 ms | `public, max-age=60, stale-while-revalidate=120` |
| Categories (public) | 286 ms, 362 ms, 353 ms | 186,812 bytes |
| All brand models (public) | 284 ms, 363 ms, 359 ms | 206,082 bytes |

### Homepage JavaScript, gzip wire size

`curl` with `Accept-Encoding: gzip` against the live preload set:

| File | Gzip bytes |
|---|---|
| `index-ByUn-rP0.js` | 82,605 |
| `react-dom-h-RguuhH.js` | 56,254 |
| `react-sVsCwg5q.js` | 3,325 |
| `icons-CXM1bu27.js` | 9,529 |
| `radix-CtJojlYt.js` | 35,940 |
| `admin-WU3Gms0_.js` | 225,164 |
| `query-hxYgdSR9.js` | 11,176 |
| `clerk-FYieCw1L.js` | 22,348 |
| `motion-BtKoHOlg.js` | 41,013 |
| `index-BtXG2fr8.css` | 34,139 |

Gzipped JS on that preload list: 487,354 bytes. The admin chunk is about 46% of that. Raw admin file on disk is 704 KB. Raw shop CSS is about 208–210 KB. Gzip is on. An earlier Python client that did not send `Accept-Encoding` saw uncompressed bodies; that was the client, not Nginx.

## What is not measured

- Lighthouse scores.
- Field or lab LCP, INP, and CLS.
- P50 / P95 / P99 from access logs.
- Android cold start, frame times, or memory.
- Contents of the MySQL slow-query log.
- MySQL `Threads_connected` / `Slow_queries` counters.
- Stripe, DPD, and WooCommerce HTTP timings. WooCommerce catalog sync is off (`USE_WOOCOMMERCE=0`). No checkout request was timed.
- Aggressive load tests were not run.

---

## Website

**Production finding.** The live `index.html` module-preloads the admin chunk (`admin-WU3Gms0_.js`, 225 KB gzip, 704 KB raw) on every storefront page, together with React DOM, Radix, Clerk, and Framer Motion. Vite emits that preload because the admin screens are statically reachable dynamic imports from the entry, even though production `App.tsx` loads them with `lazyRetry`. A shopper downloads the admin UI before they need it.

**Production finding.** Gzip and long-cache static assets are already in place. HTML is `no-cache` (correct for the SPA shell). Fonts preconnect to Google. Clerk is a third-party script on the first load (22 KB gzip plus the Clerk host). No Lighthouse run, so LCP/INP/CLS are not scored. The preload weight is the concrete first-load cost.

**Production finding.** Homepage data is in better shape than the local repo. Production `HomeCloudRails.tsx` prefers one `GET /api/home-rails` response and only backfills empty rails, two requests at a time, and it skips the backfill when at least eight rails are already filled. Measured home-rails: 55 ms then 6 ms, 195 KB. Local GitHub `HomeCloudRails.tsx` still issues search queries (`q=magsafe cover`, `q=tempered glass`). That local behaviour is not what the live site runs.

**Production finding.** Cached catalog reads are fast on the server (product list about 4 ms, banners 12 ms, models 11 ms). The bytes are still large: categories about 187 KB, all models about 163–206 KB, home-rails 195 KB. Those payloads are what the browser parses on navigation, on top of about 150–300 ms of public network time.

**Local-only finding.** Local `App.tsx` imports the admin screens statically. Production already lazy-loads them and still preloads the chunk. Fix the preload on the production build, and do not ship the local static imports.

Images: product photos are remote catalog URLs. This audit did not measure image bytes or format. Do not treat image compression as a proven cause.

## Android app

**Production vs local.** `/var/www/samphone-android` is a thin Android project (manifest, layouts, mipmaps). It does not contain the Expo JavaScript app, a `package.json`, or an APK. Findings below are from the local Expo app only. No device was profiled.

Local app (`samphone-app-main/frontend`):

- Expo SDK 58, React Native 0.88.1, Clerk, Stripe. No `@shopify/flash-list`.
- `app/_layout.tsx` keeps the splash up, calls `prefetchHomeCatalog`, and mounts auth, cart, wishlist, admin, and Clerk providers before the first screen. Push setup is delayed 2.8 seconds (`DelayedPush`), which avoids one startup cost and does not fix the catalog prefetch.
- `prefetchHomeCatalog` loads home rails and then fetches a product page for each empty section.
- `ProductGrid.tsx` renders the whole grid in a `ScrollView` on Android. The file comment says `FlatList` blanks the body on Fabric. iOS uses `FlatList`. Android therefore mounts every card on the catalogue and search screens.
- Search and catalogue calls go to the mobile API on port 8000. That API's search measured 1.3–3.8 seconds on the server, on a single worker. The app will feel that delay. It is not an Android-only problem.

No evidence in this audit of a measured freeze, blank screen, or animation jank. The ScrollView and the slow search API are the mechanisms that can cause them.

## Mobile API (port 8000)

- One uvicorn worker, no `--workers` flag. A search that takes 1.3–3.8 seconds occupies that process. Other app requests wait behind it. Adding workers does not fix the query; it only lets a second slow query run beside the first.
- Public product lists skip Redis when `q` is set (`server.py` around the `if not q` list-cache branch). `GET /products-search` calls `filter_products` in a worker thread and does not wrap the result in Redis.
- Warm `GET /api/products?limit=8` is about 3–4 ms. Health is about 50–60 ms because it checks the catalog database, including a published-product probe. It is a synchronous FastAPI path.
- The repository inserts into `samphone_id_map` on the list/search read path (`product_repository.py` lines 224, 903, 1204). Every search does a write.
- Pool settings on the website env (same remote database): catalog pool size 2, catalog concurrency 2. The mobile API shares that remote host.

## Website API (port 8006)

- systemd `samphone-webapi.service`: 2 uvicorn workers, `--limit-concurrency 400`, `--backlog 2048`, `--timeout-keep-alive 5`. The database pool is 2 connections and catalog concurrency is 2. The 400 concurrency limit is not the ceiling that matters. Two slow searches can saturate the pool.
- Redis is used for public product lists (only when `q` is empty), product detail, categories, brands, brand models, and banners (`server.py` `redis_cache.get_or_set_public` / `products_list_key_parts`).
- `GET /products-search` has no Redis wrapper. Three identical iPhone 13 searches stayed at 0.60–0.66 seconds.
- `GET /products?q=a600` took 3.304 seconds. The list handler treats `q` as uncached search.
- `GET /home-rails` is cached in process memory in the local tree (`_home_rails_cache`, 180 seconds for anonymous). The live samples (55 ms then 6 ms) match a warm in-process cache on the worker that received the request. Two workers do not share that dict. Redis is not what served those 6 ms samples.
- Health is the same database probe as the mobile API, about 50 ms locally, about 220–300 ms from the public internet.
- Email, Stripe, and DPD calls were not on these catalogue requests. Checkout latency was not measured. Do not change those paths in a catalogue fix.

## MySQL

MySQL is remote. A trivial ping is 21.5 ms, so every uncached round trip pays that before query work.

The simple title filter is not the 3 second problem. It uses `type_status_date`, looks at about 36,076 published-product index rows, and returns in 21 ms.

The slow endpoints are the weighted catalogue search: title, SKU, excerpt, the first 6,000 characters of `post_content`, and several `EXISTS` checks per token, then hydration, then `INSERT` into `samphone_id_map`. `wp_postmeta` is 823,021 rows and 924 MB. That is the query shape behind `/products-search` and `/products?q=`. This audit did not `EXPLAIN` the full generated SQL, because it is built in Python. The endpoint times versus the 21 ms title query are the evidence.

Indexes already exist on posts (type/status, name, parent) and postmeta (post id + meta key, meta key + value). A missing primary key is not the finding. A `FULLTEXT` index was not proposed as a change and was not created.

Pagination of a cold product page (`offset=240`) was 0.491 seconds. That is a real uncached list cost, much smaller than search.

No lock-wait or long-transaction sample was taken. Pool size 2 is a concurrency limit, not proof of pool exhaustion. There is no connection-counter sample.

## Redis

Redis is up and is helping the paths that use it. Warm public product lists are a few milliseconds. Hit rate on the counters that exist is about 73%, with no evictions.

It is underused on the slow path. Search and any list with `q` skip it, and those are the requests that take 0.6–3.8 seconds. Thirty keys and 2.54 MB is a small catalogue cache, not a full one. Home-rails on the website API is process-local, so a second worker and a restart both go cold.

Do not cache sessions, passwords, payment intents, or Stripe/Clerk secrets. Public catalogue JSON is the appropriate cache.

## Nginx

- `worker_processes auto`, `worker_connections 4096`, `sendfile on`.
- `gzip on` for JS and CSS. Confirmed with a gzip request. Brotli is not enabled.
- Hashed assets: `Cache-Control` public, `max-age=2592000`, `immutable`.
- HTML: `no-cache, no-store, must-revalidate`.
- `/uploads/` expires in 7 days.
- `/cloud-api/` proxies to `127.0.0.1:8006` with `proxy_read_timeout 60s`. Auth and preview routes keep their existing rate limits.
- `server_tokens off`.

Nginx is not the bottleneck. A cached API call is about 4 ms on localhost and about 170–250 ms from outside, which is network RTT plus a small response. Search time is upstream of Nginx.

## VPS

The VPS is not overloaded. Load is about 0.01, most RAM is free, disk is 17% used, and Redis is idle at sample time. Raising CPU or RAM would not change a 3 second remote SQL search or a 225 KB admin download.

The bottleneck split:

- First visit JS weight: the storefront preload, especially admin.
- Repeat catalogue browsing: already fast when Redis or the in-process list cache hits.
- Search, `q=` lists, and the Android catalogue: remote MySQL query shape, on a pool of 2, and on one mobile worker.
- Public TTFB floor: about 150–300 ms of network, even for a 72-byte health body.

---

## Findings

### CRITICAL — Catalogue search blocks browsing and the only mobile worker

1. **Where:** `GET /api/products-search` and `GET /api/products?q=` on both APIs. Implementation: `server.py` search handler and `repositories/product_repository.py` weighted search (`weighted_search_page` / `filter_products`).
2. **Cause:** Search does not use Redis (`if not q` on the list cache; search handler has no cache). The SQL is a multi-predicate `LIKE` plus per-token `EXISTS`, including post content, then an `INSERT` into `samphone_id_map` on the read path.
3. **Evidence:** Website API search 0.600–0.760 s repeated. `q=a600` 3.304 s. Mobile API search 1.339 s repeated and 3.834 s once. Simple title `LIKE` on the same database: 21.2 ms. Warm list without `q`: about 4 ms.
4. **Change later:** Serve public search from a short-TTL Redis entry. Run the cheap title/SKU lookup first. Stop scanning `post_content` and stacked `EXISTS` for the default search. Move the id-map insert off the request path.
5. **Impact:** Search and in-app catalogue queries drop from seconds toward the 21 ms title query plus one cache read. The single mobile worker stops stalling other requests for the duration of a search.
6. **Risk:** Search ranking can change if content matches are dropped. A cache must vary by query, filters, page, and price audience (retail vs wholesale). Never cache a viewer-specific price into the public key. The id-map insert is a behaviour change for uuid lookup if nothing else writes the map.
7. **Test:** Repeat the same search three times. Compare a known product that matches only in the description. Confirm wholesale prices are not served to anonymous users.
8. **Migration / restart:** No schema change if the SQL text and Redis key change only. Deploying the API restarts uvicorn. A `FULLTEXT` index would be a separate schema change.

### HIGH — Admin JavaScript is preloaded on every shop page

1. **Where:** Production `artifacts/samphone/index.html` modulepreload of `admin-WU3Gms0_.js`. Source: admin routes imported from the shop entry (`App.tsx`). Vite `manualChunks` splits React, Radix, and Motion, and does not keep admin off the entry graph.
2. **Cause:** The admin chunk is reachable from the entry, so Vite preloads it.
3. **Evidence:** 225,164 gzip bytes, 704 KB raw, in the live preload list. Shop gzip JS on that list totals 487,354 bytes.
4. **Change later:** Build admin as a separate entry that the shop document does not preload. Keep production `lazyRetry`. Do not copy the local static admin imports into production.
5. **Impact:** About 225 KB less JavaScript on first load, before any route chunk.
6. **Risk:** Admin route must still load when an admin opens it. A bad split shows a loading state or a failed chunk, not a shop outage, if the shop entry no longer imports it.
7. **Test:** Shop `index.html` has no admin preload. Opening `/admin` still loads the admin chunk. Checkout and login still load.
8. **Migration / restart:** No database change. Needs a storefront build and publish of `dist/public`. No API restart.

### HIGH — Android catalogue mounts every product

1. **Where:** Local `samphone-app-main/frontend/src/components/ProductGrid.tsx`. Startup: `app/_layout.tsx`, `src/homeCatalog.ts` `prefetchHomeCatalog`.
2. **Cause:** Android uses a `ScrollView` that mounts the full list. Splash waits on a home prefetch that fans out product requests to the slow mobile API.
3. **Evidence:** Code inspection. No device trace. Mobile search on that API measured 1.3–3.8 s on one worker.
4. **Change later:** Virtualize the Android grid without returning to the Fabric blank-list bug (windowing or a list that has been verified on this RN version). Let the first screen paint from the first page, and prefetch the rest after splash hides.
5. **Impact:** Faster first screen and smoother catalogue scrolling. Startup no longer waits on the slowest search.
6. **Risk:** The existing comment says `FlatList` blanks the body on Fabric. A replacement has to be checked on a device. Clerk and Stripe setup stay as they are.
7. **Test:** Cold start to home on Android. Scroll a long catalogue. Search. Log in. Pay a test order.
8. **Migration / restart:** App release only. No database migration. No server restart required for the UI change. The API search fix is what removes the multi-second wait.

### MEDIUM — Read path writes `samphone_id_map`

1. **Where:** `product_repository.py` on both servers. Website API lines 216, 1120, 1554. Mobile API lines 224, 903, 1204.
2. **Cause:** `INSERT ... ON DUPLICATE KEY UPDATE` runs while building a search or list response.
3. **Evidence:** Those statements are in the production files. They sit on the same path as the slow search.
4. **Change later:** Write the map when a product is synced, not when it is read.
5. **Impact:** Removes a remote write from every search. Size of the saving was not measured separately from the SELECT.
6. **Risk:** Product UUID lookup breaks if the map is missing and the read path was the only writer.
7. **Test:** Open a product by public id before and after a search that used to insert the row.
8. **Migration / restart:** No new schema if the table already exists. API deploy restarts the process.

### MEDIUM — Large catalogue JSON on navigation

1. **Where:** `GET /api/categories`, `GET /api/brands/all/models`, `GET /api/home-rails`.
2. **Cause:** Payloads are 163–206 KB even when the server answers in 6–55 ms.
3. **Evidence:** Sizes listed in the measurement tables. Public fetches of categories and models were about 280–360 ms, mostly network.
4. **Change later:** Send the menu the navbar needs, not the full taxonomy, and keep the full list for the brand page. Do this after search and the admin chunk.
5. **Impact:** Less parse and download work on first navigation. Server time is already low when cached.
6. **Risk:** The navbar model menu recently started keeping models with a zero count. A trimmed payload must still include those models.
7. **Test:** Apple menu still lists iPhone 13, 13 Pro, 13 Pro Max, and the 18 series. Brand pages still list parts.
8. **Migration / restart:** No.

### MEDIUM — Catalog pool of 2 on a remote database

1. **Where:** Website API environment `CATALOG_MYSQL_POOL_SIZE=2`, `CATALOG_MYSQL_CONCURRENCY=2`, `APP_MYSQL_POOL_SIZE=2`. Mobile API uses the same remote host.
2. **Cause:** Two catalogue operations can run at once. Extra uvicorn workers would wait on the same pool and the same remote server.
3. **Evidence:** Config values. Ping 21.5 ms. No `Threads_connected` sample, so exhaustion is not proven.
4. **Change later:** Only after search is cheap. Then a modest pool increase can be tried. Do not raise workers first.
5. **Impact:** Better overlap for the remaining uncached reads. It will not turn a 3 second query into a fast one.
6. **Risk:** Too many connections to the remote Hostinger limit. Needs the host's max-connections figure, which was not read.
7. **Test:** Concurrent search plus product list, then check error rate. No customer data in the output.
8. **Migration / restart:** Environment change and API restart. No schema migration. Needs production approval.

### LOW — Health checks the database

1. **Where:** `GET /api/health` on both APIs. `server.py` `api_health` calls the catalogue health helper.
2. **Cause:** The handler is synchronous and asks MySQL whether the catalogue is up, including a published-product probe.
3. **Evidence:** About 50 ms on localhost. Public health about 220–300 ms. Ping alone is 21.5 ms.
4. **Change later:** Keep a separate readiness URL for the database. Let the load-balancer health URL stay in memory.
5. **Impact:** Small. This is not the shopper path.
6. **Risk:** A shallow health check can hide a dead database. Keep the deep check on a different path.
7. **Test:** Shallow URL stays fast. Deep URL still reports `catalog_ok`.
8. **Migration / restart:** API deploy only.

### LOW — Redis fragmentation and no memory cap

1. **Where:** Redis on the VPS.
2. **Cause:** `maxmemory` is 0. Fragmentation ratio is 5.93.
3. **Evidence:** 2.54 MB used, 0 evictions, 30 keys.
4. **Change later:** Leave it. A cap and a policy matter after the catalogue cache grows, and they are a production config change.
5. **Impact:** None at this size.
6. **Risk:** A small `maxmemory` with `allkeys-lru` would evict the catalogue cache.
7. **Test:** Not worth a change in the first pass.
8. **Migration / restart:** Redis restart if it is ever changed. Not recommended now.

### Not a finding

- VPS CPU, RAM, and disk are not saturated.
- Gzip works. Static assets are cached for 30 days.
- Warm product lists, banners, and brand models are already fast.
- Rate limits, auth, CSP, and HSTS were not weakened and should stay.
- WooCommerce is not on the request path (`USE_WOOCOMMERCE=0`).
- Increasing uvicorn workers is not the first fix.
