# SAMPHONE — Frontend Baseline (pre-change)

**Date:** 2026-12-18  
**Constraint:** Inspection complete before further edits in this mission.

## Git / branch

| Item | Value |
|------|--------|
| Branch | `catalogue/complete-perfection` |
| HEAD | `50ddb82` |
| Remote | tracking `origin/catalogue/complete-perfection` |
| Commit `50ddb82` present | **Yes** (HEAD) — model route param fix + `/brand/:brand/:model` redirect |

### Working tree (not discarded)

- Deleted files under `attached_assets/` (unrelated screenshots/pastes).
- Modified `pnpm-lock.yaml`.
- Many untracked historical `SAMPHONE_*` / backup / artifact dirs (left alone).

## Architecture snapshot

| Layer | Technology |
|-------|------------|
| Build | Vite 7 + `@vitejs/plugin-react` + Tailwind v4 plugin |
| Package manager | pnpm (workspace `@workspace/samphone`) |
| Routing | **wouter** v3 (`Switch` / `Route` / `Redirect`) |
| Auth | Clerk via `ClerkGate` + `ClerkProvider`; app JWT via `AuthContext` / `ClerkCloudBridge` |
| Data | `samphone-cloud.ts` → `/cloud-api` / `/api`; React Query present |
| Images | `normalizeCatalogImageUrl` → `preferOriginalUpload` (strips `-WxH`); `CatalogImage` |

### Routing notes (already partially fixed in `50ddb82`)

- `/model/:brand/:model` and `/model/:brand/:family/:model` both map to `ModelCatalogPage`.
- Pre-`50ddb82` bug: two-segment URLs set `model=undefined`, skipping API fetch.
- `/brand/:brand/:model` redirect added in `50ddb82` (must stay ahead of `/brand/:slug`).

### Account crash surface

- Production (`account-*.js`) shows: “This page could not be shown.” / “Reload to fetch…” / Try again / Back to the shop.
- Local `AppErrorBoundary` is a thin class (no built-in copy); `Account.tsx` supplies `AccountRouteFallback` with milder copy.
- Typed gaps already visible: `OrderLine` lacks `productId` / extended `StoredOrder` fields that Account maps from cloud orders — TS errors on Account reorder path.
- Signed-out `/account` path is gated on `!user` after `authReady` (verified live earlier).

## Build / test baseline (measured)

### Typecheck

`pnpm typecheck` — **FAIL** (pre-existing errors across Footer, Navbar, BookRepair, Checkout, Account, ProductPage, RegisterAuthExtras, samphone-cloud). Account-related: `orderNumber` / `productId` not on types.

### Unit tests

`pnpm test:search` — **15/15 pass**.

### Production build

`pnpm build` — **OK** (~2.4s).

| Asset | Size | gzip |
|-------|------|------|
| `index-*.js` (main) | **1260.27 kB** | **383.42 kB** |
| `index-*.css` | 235.58 kB | 35.38 kB |
| `react-dom-*.js` | 176.69 kB | 55.65 kB |
| `motion-*.js` | 123.48 kB | 40.70 kB |
| `radix-*.js` | 108.04 kB | 36.35 kB |

**Bottleneck:** Local `App.tsx` uses **static imports for all routes** (no `React.lazy`). Live production `index-C0r9tieV.js` still uses lazy route chunks + `samphone-chunk-reload` recovery. Local baseline therefore overstates JS transfer vs current production HTML, but understates route-level splitting debt if this tree is what gets published.

Vite `manualChunks` only splits react / react-dom / framer-motion / radix.

### Image performance (prior HTTP probe)

See `SAMPHONE_WEBSITE_IMAGE_SPEED_AUDIT.md` (n=20): median original **~200 KB** vs WP **300×300 ~35 KB**; `preferOriginalUpload` forces originals; `WooProductCard` uses `loading="eager"`.

### Cannot run / limitations

- No signed-in Clerk session in this agent environment → Account crash must be fixed by static analysis + defensive coding + unit tests, not live signed-in E2E.
- Hostinger MySQL probes paused (quota); not required for frontend-only work.
- Lighthouse CI not configured in-repo; before/after will use build asset sizes + HTTP image probes + documented local preview where possible.
- ESLint script not defined on this package (`package.json` has typecheck / test:search / build only).

## Performance bottlenecks identified (pre-fix)

1. `preferOriginalUpload` on all catalog URLs.  
2. Grid cards `loading="eager"`.  
3. No `srcset` / sizes on `CatalogImage`.  
4. Monolithic route graph (no lazy) in this branch’s `App.tsx`.  
5. `samphone-cloud.ts` statically imported across many pages (Vite warns dynamic+static).  
6. Account type/runtime mismatch risk on order lines.

## Next steps (post-baseline)

1. Harden Account + types + error boundary (no auth weakening).  
2. Confirm/extend `50ddb82` routing + tests.  
3. Sized image strategy + lazy grids + restore route code-splitting carefully.  
4. Reports + local verification — **no production deploy**.
