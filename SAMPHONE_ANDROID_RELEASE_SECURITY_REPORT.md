# Android Release Security Report

**Date:** 2026-12-18 · Source inspection · **No Play publish**

## Location

`/Users/yugrajsingh/Downloads/samphone-app-main/frontend`

## Verified in source

| Control | Evidence |
|---------|----------|
| `allowBackup=false` | `AndroidManifest.xml` + `tools:replace` |
| Cleartext disabled (release) | `usesCleartextTraffic=false` + network security config |
| SecureStore backup exclusion | `secure_store_backup_rules.xml`, `secure_store_data_extraction_rules.xml` |
| Expo config | `app.json` `usesCleartextTraffic: false` |
| Debug cleartext | debug manifests only (expected) |
| Localhost cleartext in **main** netsec | **Fixed** — removed from release `network_security_config.xml`; debug overlay only (`src/debug`) + plugin writes both |

## Not completed this mission

- Clean release AAB/APK build + MobSF scan  
- Confirmation no secrets in bundle  
- Dirty-tree hygiene for Play upload (~268 dirty paths remain outside this netsec fix)  
- R8/minify still off in `app.json` (Medium; enable on a clean release branch)  
- Runtime token storage audit beyond SecureStore config

## Verdict

Source markers **PASS** (improved). Artefact verification **INCOMPLETE** → blocks READY.
