#!/usr/bin/env python3
"""Surgical webapi clerk-sync pending-before-mutate patch.

Target: /var/www/samphone-main/backend/server.py
Does NOT deploy local server.py. Idempotent where possible.
"""
from __future__ import annotations

import sys
from pathlib import Path

TARGET = Path("/var/www/samphone-main/backend/server.py")


def fail(msg: str) -> None:
    print(f"FAIL: {msg}", file=sys.stderr)
    raise SystemExit(2)


def main() -> int:
    if not TARGET.is_file():
        fail(f"missing {TARGET}")

    text = TARGET.read_text(encoding="utf-8")
    original = text
    steps = 0

    # --- Admin: pending check before update_user (after seed) ---
    old_admin = """        if not user:
            raise HTTPException(status_code=503, detail=AUTH_DB_UNAVAILABLE_DETAIL)
        user = {
            **user,
            "role": "admin",
            "email": email,
            "accountType": "b2b",
            "isWholesale": True,
            "wholesaleStatus": "approved",
            "name": (clerk.get("name") or user.get("name") or "Admin"),
        }
        try:
            user = await data_store.update_user(
"""
    new_admin = """        if not user:
            raise HTTPException(status_code=503, detail=AUTH_DB_UNAVAILABLE_DETAIL)
        # Refuse pending accounts before any clerk-sync mutation.
        raise_if_pending_blocks_login(user)
        user = {
            **user,
            "role": "admin",
            "email": email,
            "accountType": "b2b",
            "isWholesale": True,
            "wholesaleStatus": "approved",
            "name": (clerk.get("name") or user.get("name") or "Admin"),
        }
        try:
            user = await data_store.update_user(
"""
    admin_marker = (
        "Refuse pending accounts before any clerk-sync mutation.\n"
        "        raise_if_pending_blocks_login(user)\n"
        "        user = {\n"
        '            **user,\n'
        '            "role": "admin",'
    )
    if admin_marker in text:
        print("ok: admin pending-before-mutate")
    elif old_admin in text:
        text = text.replace(old_admin, new_admin, 1)
        steps += 1
        print("patched: admin pending-before-mutate")
    else:
        fail("admin clerk-sync block mismatch")

    # --- Existing customer: pending check before updates / update_user ---
    old_existing = """    send_pending = False
    is_new_signup = False
    if existing:
        updates: dict = {
            "name": display_name or existing.get("name") or email.split("@")[0],
            "phone": phone or existing.get("phone") or "",
        }
"""
    new_existing = """    send_pending = False
    is_new_signup = False
    if existing:
        from session_security import raise_if_pending_blocks_login as _raise_pending_before_mutate

        # Clerk sync is not password recovery and must not mutate a pending account.
        _raise_pending_before_mutate(existing)
        updates: dict = {
            "name": display_name or existing.get("name") or email.split("@")[0],
            "phone": phone or existing.get("phone") or "",
        }
"""
    if "_raise_pending_before_mutate(existing)" in text:
        print("ok: existing pending-before-mutate")
    elif old_existing in text:
        text = text.replace(old_existing, new_existing, 1)
        steps += 1
        print("patched: existing pending-before-mutate")
    else:
        fail("existing clerk-sync block mismatch")

    # Final pre-token gate must remain (do not remove)
    if "raise_if_pending_blocks_login(user)" not in text:
        fail("final pre-token pending gate missing")
    else:
        print("ok: final pre-token pending gate present")

    if text == original:
        print("NO_CHANGES")
        return 1

    TARGET.write_text(text, encoding="utf-8")
    print(f"WROTE {TARGET} steps={steps}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
