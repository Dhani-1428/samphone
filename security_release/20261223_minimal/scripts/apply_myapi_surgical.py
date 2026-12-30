#!/usr/bin/env python3
"""Apply PROD_MYAPI_SURGICAL.md edits to /var/www/myapi/server.py."""
from __future__ import annotations

import re
import sys
from pathlib import Path

TARGET = Path("/var/www/myapi/server.py")


def fail(msg: str) -> None:
    print(f"FATAL: {msg}", file=sys.stderr)
    raise SystemExit(2)


def main() -> int:
    text = TARGET.read_text(encoding="utf-8")
    original = text

    # --- 1) security_hardening imports ---
    if "assert_token_not_revoked" not in text or "revoke_jti" not in text:
        m = re.search(
            r"from security_hardening import \((.*?)\n\)",
            text,
            flags=re.S,
        )
        if not m:
            fail("security_hardening import block not found")
        block = m.group(0)
        needed = [
            "assert_token_not_revoked",
            "revoke_jti",
            "revoke_ttl_seconds_from_claims",
            "revoke_user_sessions",
        ]
        insert_lines = []
        for name in needed:
            if name not in block:
                insert_lines.append(f"    {name},")
        if insert_lines:
            # Insert before closing paren of import
            new_block = block.rstrip()
            if not new_block.endswith(","):
                # ensure trailing comma on last import item inside
                pass
            # put names before the closing )
            inner_end = new_block.rfind(")")
            head = new_block[:inner_end].rstrip()
            if not head.endswith(","):
                head += ","
            head += "\n" + "\n".join(insert_lines) + "\n"
            new_block = head + ")"
            text = text.replace(block, new_block, 1)
            print("patched: security_hardening imports")
        else:
            print("ok: security_hardening imports already present")
    else:
        print("ok: security_hardening revoke helpers already imported")

    # --- 2) create_token jti/iat ---
    old_ct = (
        "def create_token(email: str) -> str:\n"
        "    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)\n"
        '    return jwt.encode({"sub": email, "exp": expire}, JWT_SECRET, algorithm=JWT_ALGORITHM)\n'
    )
    new_ct = (
        "def create_token(email: str) -> str:\n"
        "    now = datetime.now(timezone.utc)\n"
        "    expire = now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)\n"
        "    return jwt.encode(\n"
        "        {\n"
        '            "sub": email,\n'
        '            "exp": expire,\n'
        '            "iat": now,\n'
        '            "jti": str(uuid.uuid4()),\n'
        "        },\n"
        "        JWT_SECRET,\n"
        "        algorithm=JWT_ALGORITHM,\n"
        "    )\n"
    )
    if '"jti": str(uuid.uuid4())' in text and "def create_token(email: str)" in text:
        print("ok: create_token already has jti")
    elif old_ct in text:
        text = text.replace(old_ct, new_ct, 1)
        print("patched: create_token jti/iat")
    else:
        # fuzzy: find function body
        m = re.search(
            r"def create_token\(email: str\) -> str:\n(?:    .*\n)+?(?=\ndef |\nasync def |\nclass )",
            text,
        )
        if not m:
            fail("create_token function not found")
        if "jti" in m.group(0):
            print("ok: create_token already has jti (fuzzy)")
        else:
            text = text[: m.start()] + new_ct + "\n" + text[m.end() :]
            print("patched: create_token jti/iat (fuzzy replace)")

    # --- 3) assert_token_not_revoked after jwt.decode in auth paths ---
    # Prefer _email_from_access_token and get_current_user decode sites.
    def inject_assert_after_decode(src: str) -> tuple[str, int]:
        count = 0
        # After payload = jwt.decode(...) assignments commonly used for access tokens
        pattern = re.compile(
            r"(payload\s*=\s*jwt\.decode\([\s\S]*?\n\s*\))",
            re.M,
        )

        def repl(match: re.Match[str]) -> str:
            nonlocal count
            block = match.group(1)
            # Only touch JWT_SECRET decodes (app tokens), not unrelated
            if "JWT_SECRET" not in block and "JWT_SECRET_KEY" not in block:
                return block
            # Look ahead in original at insertion point — handled by checking following text
            return block

        # Manual walk for safer insertion
        out = []
        i = 0
        while True:
            m = re.search(
                r"payload\s*=\s*jwt\.decode\(",
                src[i:],
            )
            if not m:
                out.append(src[i:])
                break
            start = i + m.start()
            out.append(src[i:start])
            # find matching close paren for decode call — naive brace walk
            j = i + m.end()
            depth = 1
            while j < len(src) and depth:
                if src[j] == "(":
                    depth += 1
                elif src[j] == ")":
                    depth -= 1
                j += 1
            call = src[start:j]
            out.append(call)
            rest = src[j:]
            if ("JWT_SECRET" in call) and ("assert_token_not_revoked(payload)" not in rest[:120]):
                # skip if next non-empty lines already assert
                peek = rest.lstrip("\n")
                if not peek.startswith("        assert_token_not_revoked(payload)") and not peek.startswith(
                    "    assert_token_not_revoked(payload)"
                ):
                    # detect indent from following line or use 8 spaces typical
                    indent_m = re.match(r"(\n)([ \t]*)", rest)
                    indent = indent_m.group(2) if indent_m else "        "
                    if not indent:
                        indent = "        "
                    out.append(f"\n{indent}assert_token_not_revoked(payload)")
                    count += 1
            i = j
        return "".join(out), count

    text2, n = inject_assert_after_decode(text)
    text = text2
    print(f"patched: assert_token_not_revoked insertions={n}")

    # --- 4) logout route ---
    if '@api_router.post("/auth/logout")' in text or "@api_router.post('/auth/logout')" in text:
        print("ok: logout route already present")
    else:
        me_m = re.search(
            r'@api_router\.get\("/auth/me"\)\nasync def[^\n]+\n(?:.*\n)*?(?=\n@api_router\.|\nasync def |\ndef )',
            text,
        )
        if not me_m:
            # try simpler: find /auth/me handler end before /auth/export
            export_i = text.find('@api_router.get("/auth/export")')
            me_i = text.find('@api_router.get("/auth/me")')
            if me_i < 0 or export_i < 0 or export_i < me_i:
                fail("could not locate /auth/me before /auth/export")
            insert_at = export_i
        else:
            insert_at = me_m.end()
            # if export follows, prefer just before export
            export_i = text.find('@api_router.get("/auth/export")', me_m.start())
            if export_i > 0:
                insert_at = export_i

        logout_fn = '''
@api_router.post("/auth/logout")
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
        text = text[:insert_at] + logout_fn + text[insert_at:]
        print("patched: logout route")

    # --- 5) clerk-sync pending gates ---
    # Find clerk_sync function body
    cs = re.search(
        r"(async def clerk_sync\(|def clerk_sync\()",
        text,
    )
    if not cs:
        fail("clerk_sync not found")
    # Work within a large window of the function
    start = cs.start()
    # next top-level route after clerk_sync
    nxt = re.search(r"\n@api_router\.(get|post|put|patch|delete)\(", text[start + 10 :])
    end = start + 10 + nxt.start() if nxt else min(len(text), start + 25000)
    body = text[start:end]
    if body.count("raise_if_pending_blocks_login") >= 3:
        print("ok: clerk_sync pending gates already present")
    else:
        changed = body

        # Existing customer branch: after find existing user assignment patterns
        # Insert before first update_user in non-admin path is fragile; use documented markers.
        # Pattern A: after `existing =` / find_user success block starting `if existing:`
        if "raise_if_pending_blocks_login(existing)" not in changed:
            m = re.search(
                r"(if existing:\n(?:[ \t]+.+\n)*?)([ \t]+)(updates\s*=|update_user\()",
                changed,
            )
            if m:
                indent = m.group(2)
                inject = (
                    f"{m.group(1)}"
                    f"{indent}from session_security import raise_if_pending_blocks_login\n"
                    f"{indent}raise_if_pending_blocks_login(existing)\n"
                    f"{indent}{m.group(3)}"
                )
                # careful: m.group(3) may need original spacing — rebuild
                inject = (
                    m.group(1)
                    + f"{indent}from session_security import raise_if_pending_blocks_login\n"
                    + f"{indent}raise_if_pending_blocks_login(existing)\n"
                    + changed[m.start(3) : m.end(3)]
                )
                # Actually replace from start of match group covering up to group 3 start
                changed = changed[: m.start(3)] + (
                    f"{indent}from session_security import raise_if_pending_blocks_login\n"
                    f"{indent}raise_if_pending_blocks_login(existing)\n"
                ) + changed[m.start(3) :]
                print("patched: clerk_sync existing pending gate")
            else:
                print("WARN: could not find existing-user pending insertion point")

        # Before final create_token in clerk_sync
        if changed.count("raise_if_pending_blocks_login(user)") < 1:
            m = re.search(
                r"([ \t]+)(token\s*=\s*create_token\(|access_token\s*=\s*create_token\()",
                changed,
            )
            if m:
                indent = m.group(1)
                inject = (
                    f"{indent}from session_security import raise_if_pending_blocks_login\n"
                    f"{indent}raise_if_pending_blocks_login(user)\n"
                )
                # avoid duplicate if already immediately above
                before = changed[max(0, m.start() - 200) : m.start()]
                if "raise_if_pending_blocks_login(user)" not in before:
                    changed = changed[: m.start()] + inject + changed[m.start() :]
                    print("patched: clerk_sync pre-token pending gate")
            else:
                print("WARN: could not find create_token in clerk_sync")

        # Admin branch pending checks — look for seed_admin_user then update
        if "seed_admin_user" in changed and changed.count("raise_if_pending_blocks_login") < 2:
            m = re.search(
                r"(seed_admin_user\([^\n]*\n(?:[ \t]+.+\n){0,8}?)([ \t]+)(update_user\(|user\s*=)",
                changed,
            )
            # Simpler: after lines containing seed_admin_user success, insert before next update_user in admin block
            admin_m = re.search(
                r"([ \t]+)(.*?seed_admin_user[\s\S]{0,400}?)(\n\1update_user\()",
                changed,
            )
            if admin_m:
                indent = admin_m.group(1)
                # insert before update_user
                pos = admin_m.start(3)
                before = changed[max(0, pos - 250) : pos]
                if "raise_if_pending_blocks_login(user)" not in before:
                    inject = (
                        f"\n{indent}from session_security import raise_if_pending_blocks_login\n"
                        f"{indent}raise_if_pending_blocks_login(user)\n"
                    )
                    changed = changed[:pos] + inject + changed[pos:]
                    print("patched: clerk_sync admin pending gate")
            else:
                print("WARN: admin pending insertion point not found (may already be covered)")

        text = text[:start] + changed + text[end:]

    if text == original:
        print("NO_CHANGES")
        return 1

    TARGET.write_text(text, encoding="utf-8")
    print("WROTE", TARGET)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
