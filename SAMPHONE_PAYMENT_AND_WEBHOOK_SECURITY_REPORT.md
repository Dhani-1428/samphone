# Payment and Webhook Security Report

**Date:** 2026-12-18 · Stripe **test**/unit evidence · No live charges

## Verified locally

| Control | Evidence |
|---------|----------|
| Return URL allowlist | Day 2 remediation + tests |
| Checkout poll without `client_secret` | Day 2 |
| Cancel does **not** auto-refund | Day 2 myapi + webapi |
| Payment integrity / idempotency | `test_phase2_payment_integrity.py` (duplicates, out-of-order, partial refunds) |
| Durable claim under Redis blip | Phase 2 tests |
| Clerk webhooks Svix | `clerk_webhooks.py` + Day 2 |

## Carrier integrations

CTT/DPD paths rely on prior shipment hardening; no live webhook fuzzing this mission. Require mocked signature/idempotency tests before expanding production event surface.

## Residual

- Production Stripe webhook secret presence on workers: **ops verify**.  
- QR shop pay modules exist as untracked dirty-tree work — **exclude from security deploy**.
