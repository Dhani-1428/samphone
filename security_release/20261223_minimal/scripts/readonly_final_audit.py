#!/usr/bin/env python3
"""READ-ONLY production security inventory. No writes, no restarts."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path


def sha256(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except Exception as exc:
        return f"ERR:{type(exc).__name__}"


def env_status(path: Path) -> dict:
    if not path.is_file():
        return {"file": "MISSING"}
    text = path.read_text(encoding="utf-8", errors="replace")
    out: dict[str, str] = {}
    for key in (
        "ENVIRONMENT",
        "RECAPTCHA_SITE_KEY",
        "RECAPTCHA_SECRET_KEY",
        "RECAPTCHA_REQUIRED",
        "RECAPTCHA_MIN_SCORE",
    ):
        m = re.search(rf"^{re.escape(key)}=(.*)$", text, re.M)
        if not m:
            out[key] = "MISSING"
            continue
        val = m.group(1).strip().strip("\"'")
        if key in {"RECAPTCHA_SITE_KEY", "RECAPTCHA_SECRET_KEY"}:
            out[key] = f"SET_LEN={len(val)}" if val else "EMPTY"
        else:
            out[key] = val or "EMPTY"
    return out


def markers(path: Path, needles: list[str]) -> dict[str, bool]:
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    return {n: n in text for n in needles}


def http_json(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": "SamphoneSecurityAudit/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            code = resp.getcode()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        code = exc.code
    except Exception as exc:
        return {"error": type(exc).__name__, "detail": str(exc)[:120]}
    try:
        data = json.loads(body) if body else None
    except Exception:
        data = body[:200]
    return {"code": code, "body": data}


def http_post(url: str, payload: dict, timeout: int = 20):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": "SamphoneSecurityAudit/1.0", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            code = resp.getcode()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        code = exc.code
    except Exception as exc:
        return {"error": type(exc).__name__, "detail": str(exc)[:120]}
    try:
        parsed = json.loads(body) if body else None
    except Exception:
        parsed = body[:200]
    return {"code": code, "body": parsed}


def svc(name: str) -> str:
    try:
        return subprocess.check_output(["systemctl", "is-active", name], text=True).strip()
    except Exception:
        return "n/a"


def main() -> int:
    files = {
        "myapi_server": Path("/var/www/myapi/server.py"),
        "myapi_shipments_api": Path("/var/www/myapi/shipments_api.py"),
        "myapi_shipment_service": Path("/var/www/myapi/services/shipment_service.py"),
        "myapi_appdb_backup": Path("/var/www/myapi/scripts/appdb_backup.py"),
        "myapi_recaptcha": Path("/var/www/myapi/recaptcha.py"),
        "webapi_server": Path("/var/www/samphone-main/backend/server.py"),
        "webapi_shipments_api": Path("/var/www/samphone-main/backend/shipments_api.py"),
        "webapi_shipment_service": Path("/var/www/samphone-main/backend/services/shipment_service.py"),
        "webapi_recaptcha": Path("/var/www/samphone-main/backend/recaptcha.py"),
        "frontend_index": Path("/var/www/samphone-main/artifacts/samphone/dist/public/index.html"),
        "release_shipments_api": Path("/tmp/release_shipments_api.py"),
        "release_shipment_service": Path("/tmp/release_shipment_service.py"),
        "release_recaptcha": Path("/tmp/release_recaptcha.py"),
        "release_appdb_backup": Path("/tmp/release_appdb_backup.py"),
    }

    print("=== HASHES ===")
    for name, path in files.items():
        if not path.exists():
            print(f"{name}\tMISSING")
            continue
        st = path.stat()
        print(f"{name}\t{sha256(path)}\tsize={st.st_size}")

    print("=== MARKERS ===")
    print(
        "myapi_server",
        markers(
            files["myapi_server"],
            [
                "raise_if_pending_blocks_login",
                "revoke_user_sessions",
                "/auth/logout",
                "jti",
            ],
        ),
    )
    print(
        "webapi_server",
        markers(
            files["webapi_server"],
            [
                "Refuse pending accounts before any clerk-sync",
                "_raise_pending_before_mutate",
                "raise_if_pending_blocks_login",
            ],
        ),
    )
    print(
        "myapi_ship",
        markers(
            files["myapi_shipments_api"],
            ["require_shipment_access", "get_owned_order", "shipment_request_for_caller"],
        ),
    )
    print(
        "webapi_ship",
        markers(
            files["webapi_shipments_api"],
            ["require_shipment_access", "get_owned_order", "shipment_request_for_caller"],
        ),
    )
    print(
        "myapi_svc",
        markers(
            files["myapi_shipment_service"],
            ["user_can_access_order", "require_shipment_access", "shipment_request_for_caller"],
        ),
    )
    print(
        "webapi_svc",
        markers(
            files["webapi_shipment_service"],
            ["user_can_access_order", "require_shipment_access", "shipment_request_for_caller"],
        ),
    )
    print(
        "backup",
        markers(
            files["myapi_appdb_backup"],
            ["memoryview", "bytearray", "wfblockediplog", "sql_hex", "_field_is_binary"],
        ),
    )

    print("=== ENV (no secrets) ===")
    print("webapi", env_status(Path("/var/www/samphone-main/backend/.env")))
    print("myapi", env_status(Path("/var/www/myapi/.env")))

    print("=== SERVICES ===")
    for name in [
        "samphone-webapi.service",
        "myapi.service",
        "nginx",
        "redis-server",
        "ssh",
        "mariadb",
        "mysql",
    ]:
        print(name, svc(name))

    print("=== HTTP ===")
    print("webapi_health", http_json("http://127.0.0.1:8006/api/health"))
    print("myapi_health", http_json("http://127.0.0.1:8000/api/health"))
    print("public_config", http_json("http://127.0.0.1:8006/api/security/public-config"))
    print("eu_public_config", http_json("https://samphone.eu/api/security/public-config"))
    print(
        "login_no_captcha",
        http_post(
            "http://127.0.0.1:8006/api/auth/login",
            {"email": "nobody@example.com", "password": "x"},
        ),
    )
    print(
        "shipments_unauth",
        http_json("http://127.0.0.1:8006/api/shipments/does-not-exist"),
    )
    print(
        "shipments_unauth_myapi",
        http_json("http://127.0.0.1:8000/api/shipments/does-not-exist"),
    )

    rb = Path("/root/security-rollback-20261223")
    print("=== ROLLBACK ===")
    if rb.is_dir():
        names = sorted(p.name for p in rb.iterdir())
        print("count", len(names))
        for n in names:
            print(n)
    else:
        print("MISSING")

    # infra quick reads
    print("=== INFRA SNIPPETS ===")
    for cmd in [
        ["ss", "-lntp"],
        ["nginx", "-T"],
    ]:
        try:
            out = subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT, timeout=20)
        except Exception as exc:
            print(cmd[0], "ERR", type(exc).__name__)
            continue
        if cmd[0] == "ss":
            for line in out.splitlines():
                if any(x in line for x in [":8000", ":8006", ":6379", ":3306", ":22 ", ":443", ":80 "]):
                    # redact absolute paths in process names only lightly
                    print("LISTEN", line[:220])
        if cmd[0] == "nginx":
            interesting = []
            for line in out.splitlines():
                low = line.lower()
                if any(
                    k in low
                    for k in [
                        "ssl_certificate",
                        "strict-transport",
                        "content-security-policy",
                        "x-frame-options",
                        "access-control-allow-origin",
                        "limit_req",
                        "server_name",
                        "listen 443",
                    ]
                ):
                    interesting.append(line.strip()[:200])
            print("nginx_hits", len(interesting))
            for line in interesting[:40]:
                print("NGX", line)

    # clerk TLS probe without printing cert details beyond status
    try:
        import ssl
        import socket

        ctx = ssl.create_default_context()
        with socket.create_connection(("clerk.samphone.eu", 443), timeout=8) as sock:
            with ctx.wrap_socket(sock, server_hostname="clerk.samphone.eu") as ssock:
                print("clerk_tls", "OK", ssock.version())
    except Exception as exc:
        print("clerk_tls", "FAIL", type(exc).__name__, str(exc)[:160])

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
