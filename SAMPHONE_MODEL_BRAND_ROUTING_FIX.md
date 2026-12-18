# SAMPHONE — Model / brand routing fix

**Date:** 2026-12-18  
**Branch:** `catalogue/complete-perfection`

## Defects

| URL | Production behaviour |
|-----|----------------------|
| `/model/apple/iphone-17-pro-max` | Empty product grid (API still returned products) |
| `/model/apple/iphone/iphone-17-pro-max` | OK (~47 products) |
| `/brand/apple/iphone-17-pro-max` | Not Found |

## Commit `50ddb82`

**Status:** Present as HEAD of this branch before this mission’s WIP; **reused and slightly refined**, not re-implemented from scratch.

`50ddb82` already:

1. Set `model = params.model` on two-segment routes (previously family-gated → `undefined` → skipped `fetchCloudProductsForModel`).
2. Registered `/brand/:brand/:model` → redirect to `/model/:brand/:model` **before** `/brand/:slug`.

## This mission’s refinements

- Extracted `resolveModelCatalogParams` + `brandModelRedirectPath` in `src/lib/model-route-params.ts` for testability and a single source of truth.
- `ModelCatalogPage` uses the helper.
- `App.tsx` redirect uses `brandModelRedirectPath`.
- Unit tests cover two-segment, three-segment, missing model, and brand redirect path.

## Catalogue data

**Unchanged.** No sync, DB, or membership pipeline edits.

## Duplicate requests

Model fetch effect still keyed on `[brand, model, audience]` with `alive` cancellation — no intentional double-fetch added.

## SEO / canonical

Redirect preserves brand+model slugs; three-segment URLs unchanged. No intentional canonical meta changes in this pass.

## Tests

`src/lib/model-route-params.test.ts` (node:test).
