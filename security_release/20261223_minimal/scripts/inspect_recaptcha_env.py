#!/usr/bin/env python3
"""Inspect CAPTCHA env presence without printing secret values."""
from __future__ import annotations

import re
import sys
from pathlib import Path


def classify(val: str) -> str:
    v = (val or "").strip().strip("\"'")
    if not v:
        return "EMPTY"
    bad = ("CHANGEME", "YOUR_", "REPLACE", "xxx", "TODO")
    if any(b.lower() in v.lower() for b in bad):
        return f"PLACEHOLDER_LEN={len(v)}"
    return f"SET_LEN={len(v)}"


def scan_file(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    out: dict[str, str] = {}
    for key in (
        "ENVIRONMENT",
        "RECAPTCHA_SITE_KEY",
        "RECAPTCHA_SECRET_KEY",
        "RECAPTCHA_MIN_SCORE",
        "RECAPTCHA_REQUIRED",
    ):
        m = re.search(rf"^{re.escape(key)}=(.*)$", text, re.M)
        if not m:
            out[key] = "MISSING"
            continue
        raw = m.group(1).strip().strip("\"'")
        if key in {"RECAPTCHA_SITE_KEY", "RECAPTCHA_SECRET_KEY"}:
            out[key] = classify(raw)
        else:
            out[key] = raw or "EMPTY"
    return out


def main() -> int:
    roots = [Path("/root"), Path("/var/www/samphone-main"), Path("/var/www/myapi")]
    files: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        files.extend(root.glob("**/.env"))
        files.extend(root.glob("**/.env.*"))
        files.extend(root.glob("**/recaptcha*.env"))

    seen: set[str] = set()
    nonempty = 0
    for path in files:
        try:
            rp = str(path.resolve())
        except Exception:
            continue
        if rp in seen:
            continue
        seen.add(rp)
        try:
            if path.stat().st_size > 500_000:
                continue
            st = scan_file(path)
        except Exception as exc:
            print(f"SKIP {path}: {type(exc).__name__}")
            continue
        interesting = any(
            st.get(k, "").startswith("SET_LEN=")
            for k in ("RECAPTCHA_SITE_KEY", "RECAPTCHA_SECRET_KEY")
        )
        if interesting or path.name == ".env" and "samphone" in rp or "myapi" in rp:
            print(rp, st)
            if interesting:
                nonempty += 1
    print("NONEMPTY_SECRET_FILES", nonempty)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
