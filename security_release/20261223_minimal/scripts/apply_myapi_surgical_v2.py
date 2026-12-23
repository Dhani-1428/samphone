#!/usr/bin/env python3
"""Apply PROD_MYAPI_SURGICAL.md to /var/www/myapi/server.py (exact production anchors)."""
from __future__ import annotations

import sys
from pathlib import Path

TARGET = Path("/var/www/myapi/server.py")


def fail(msg: str) -> None:
    print(f"FATAL: {msg}", file=sys.stderr)
    raise SystemExit(2)


def main() -> int:
    text = TARGET.read_text(encoding="utf-8")
    original = text
    steps = 0

    # 1) imports
    old_imp = """from security_hardening import (
    SecurityHeadersMiddleware,
    auth_attempt_limit,
    cors_origins,
    GENERIC_AUTH_FAILURE,
    admin_password_ok,
    assert_admin_lockout,
    assert_login_lockout,
    clear_admin_lockout,
    clear_login_lockout,
    client_ip,
    guest_allowlist_match,
    login_lockout,
    normalize_login_identity,
    production_mode,
    rate_limit,
    record_admin_failure,
    record_login_failure,
    reject_honeypot,
    reserve_account_create,
    reject_public_clerk_bootstrap,
    safe_http_error,
    verify_woo_webhook_signature,
)"""
    new_imp = """from security_hardening import (
    SecurityHeadersMiddleware,
    auth_attempt_limit,
    cors_origins,
    GENERIC_AUTH_FAILURE,
    admin_password_ok,
    assert_admin_lockout,
    assert_login_lockout,
    assert_token_not_revoked,
    clear_admin_lockout,
    clear_login_lockout,
    client_ip,
    guest_allowlist_match,
    login_lockout,
    normalize_login_identity,
    production_mode,
    rate_limit,
    record_admin_failure,
    record_login_failure,
    reject_honeypot,
    reserve_account_create,
    reject_public_clerk_bootstrap,
    revoke_jti,
    revoke_ttl_seconds_from_claims,
    revoke_user_sessions,
    safe_http_error,
    verify_woo_webhook_signature,
)"""
    if "assert_token_not_revoked" in text and "revoke_jti" in text:
        print("ok: imports")
    elif old_imp in text:
        text = text.replace(old_imp, new_imp, 1)
        steps += 1
        print("patched: imports")
    else:
        fail("import block mismatch")

    # 2) create_token
    old_ct = """def create_token(email: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": email, "exp": expire}, JWT_SECRET, algorithm=JWT_ALGORITHM)
"""
    new_ct = """def create_token(email: str) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(
        {
            "sub": email,
            "exp": expire,
            "iat": now,
            "jti": str(uuid.uuid4()),
        },
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )
"""
    if '"jti": str(uuid.uuid4())' in text:
        print("ok: create_token")
    elif old_ct in text:
        text = text.replace(old_ct, new_ct, 1)
        steps += 1
        print("patched: create_token")
    else:
        fail("create_token mismatch")

    # 3) revoke check in _email_from_access_token (app JWT path only)
    old_email = """def _email_from_access_token(token: str) -> str:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return str(payload.get("sub") or "").strip().lower()
    except JWTError:
        clerk = _verify_clerk_session_token(token)
        return str(clerk.get("email") or "").strip().lower()
"""
    new_email = """def _email_from_access_token(token: str) -> str:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        assert_token_not_revoked(payload)
        return str(payload.get("sub") or "").strip().lower()
    except JWTError:
        clerk = _verify_clerk_session_token(token)
        return str(clerk.get("email") or "").strip().lower()
"""
    if "assert_token_not_revoked(payload)" in text and "_email_from_access_token" in text:
        # may already be present from partial apply
        if old_email in text:
            text = text.replace(old_email, new_email, 1)
            steps += 1
            print("patched: _email_from_access_token revoke")
        else:
            print("ok: _email_from_access_token revoke")
    elif old_email in text:
        text = text.replace(old_email, new_email, 1)
        steps += 1
        print("patched: _email_from_access_token revoke")
    else:
        fail("_email_from_access_token mismatch")

    # also get_optional_user JWT path
    old_opt = """async def get_optional_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    if creds is None:
        return None
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        email = payload.get("sub")
    except JWTError:
        return None
"""
    new_opt = """async def get_optional_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    if creds is None:
        return None
    try:
        payload = jwt.decode(creds.credentials, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        assert_token_not_revoked(payload)
        email = payload.get("sub")
    except JWTError:
        return None
"""
    if old_opt in text:
        text = text.replace(old_opt, new_opt, 1)
        steps += 1
        print("patched: get_optional_user revoke")
    elif "assert_token_not_revoked(payload)" in text:
        print("ok: get_optional_user revoke (or already patched)")
    else:
        print("WARN: get_optional_user revoke not applied")

    # 4) logout route before /auth/export
    if '@api_router.post("/auth/logout")' in text:
        print("ok: logout")
    else:
        marker = '@api_router.api_route("/auth/export", methods=["GET", "HEAD"])'
        if marker not in text:
            fail("auth/export marker missing")
        logout = '''@api_router.post("/auth/logout")
async def logout(creds: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """Invalidate the current app JWT. Older tokens without jti are cut over by email."""
    if creds is None:
        return {"ok": True, "revoked": False}
    try:
        payload = jwt.decode(
            creds.credentials,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            options={"verify_exp": False},
        )
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc
    jti = str(payload.get("jti") or "").strip()
    email = str(payload.get("sub") or "").strip().lower()
    ttl = revoke_ttl_seconds_from_claims(payload)
    if jti:
        revoke_jti(jti, ttl_sec=ttl)
    if email:
        revoke_user_sessions(email, ttl_sec=ttl)
    if not (jti or email):
        raise HTTPException(status_code=401, detail="Invalid token")
    return {"ok": True, "revoked": True}


'''
        text = text.replace(marker, logout + marker, 1)
        steps += 1
        print("patched: logout")

    # 5) clerk_sync pending gates
    # Admin: before update_user after seed
    old_admin_update = """        try:
            user = await data_store.update_user(
                email,
                {
                    "role": "admin",
                    "accountType": "b2b",
                    "isWholesale": True,
                    "wholesaleStatus": "approved",
                    "name": user.get("name"),
                },
                db,
            ) or user
        except Exception:
            pass
        token = create_token(email)
        return {"access_token": token, "user": user_public(user)}
"""
    new_admin_update = """        from session_security import raise_if_pending_blocks_login
        raise_if_pending_blocks_login(user)
        try:
            user = await data_store.update_user(
                email,
                {
                    "role": "admin",
                    "accountType": "b2b",
                    "isWholesale": True,
                    "wholesaleStatus": "approved",
                    "name": user.get("name"),
                },
                db,
            ) or user
        except Exception:
            pass
        raise_if_pending_blocks_login(user)
        token = create_token(email)
        return {"access_token": token, "user": user_public(user)}
"""
    if "raise_if_pending_blocks_login(user)" in text and old_admin_update not in text:
        print("ok: admin pending (likely present)")
    elif old_admin_update in text:
        text = text.replace(old_admin_update, new_admin_update, 1)
        steps += 1
        print("patched: admin clerk-sync pending")
    else:
        fail("admin clerk-sync block mismatch")

    # Existing customer: before updates mutation
    old_existing = """    existing = await data_store.find_user(email, db)
    send_pending = False
    is_new_signup = False
    if existing:
        updates: dict = {
"""
    new_existing = """    existing = await data_store.find_user(email, db)
    send_pending = False
    is_new_signup = False
    if existing:
        from session_security import raise_if_pending_blocks_login
        raise_if_pending_blocks_login(existing)
        updates: dict = {
"""
    if "raise_if_pending_blocks_login(existing)" in text:
        print("ok: existing pending")
    elif old_existing in text:
        text = text.replace(old_existing, new_existing, 1)
        steps += 1
        print("patched: existing clerk-sync pending")
    else:
        fail("existing clerk-sync block mismatch")

    # Final token mint on non-admin path
    old_final = """    token = create_token(user["email"])
    return {"access_token": token, "user": user_public(user)}


@api_router.get("/auth/clerk-email-status")
"""
    new_final = """    from session_security import raise_if_pending_blocks_login
    raise_if_pending_blocks_login(user)
    token = create_token(user["email"])
    return {"access_token": token, "user": user_public(user)}


@api_router.get("/auth/clerk-email-status")
"""
    if old_final in text:
        text = text.replace(old_final, new_final, 1)
        steps += 1
        print("patched: final clerk-sync pending")
    elif "raise_if_pending_blocks_login(user)" in text and "/auth/clerk-email-status" in text:
        print("ok: final pending")
    else:
        fail("final clerk-sync token block mismatch")

    if text == original:
        print("NO_CHANGES")
        return 1

    TARGET.write_text(text, encoding="utf-8")
    print(f"WROTE {TARGET} steps={steps}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
