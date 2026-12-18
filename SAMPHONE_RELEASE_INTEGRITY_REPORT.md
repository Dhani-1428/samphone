# Release Integrity Report

**Date:** 2026-12-18 · **Do not deploy dirty tree**

## Repositories

| Tree | Git | Risk |
|------|-----|------|
| `samphone-main` | `main` tracked; **large uncommitted** frontend/backend/payment WIP | Unsafe whole checkout |
| `myapi` | **Not a git repository** | Versioning gap |
| `samphone-app-main` | Separate app tree | Release hygiene needed |

## Safe approach

1. Build **surgical allowlists** (recovery / auth / security only) from known good commits + file SHA256.  
2. Exclude: QR pay, catalogue-only, unrelated frontend, payment migration experiments unless separately approved.  
3. Generate manifest: `sha256sum` of every shipped file; store with rollback tarball.  
4. myapi: initialize git **without** inventing remotes; commit after owner approval; never push without approval.  
5. Match Stage 4D checksum snapshots where applicable (`SAMPHONE_STAGE4D_MYAPI_AUTH_SNAPSHOT.sha256`).

## Known drift

`test_myapi_checksum_manifest_reproducible` fails — expected until myapi is re-snapshotted after intentional security edits (e.g. Clerk audience).

## Verdict

**NOT safe to deploy as a full working tree.** Surgical package required before READY.
