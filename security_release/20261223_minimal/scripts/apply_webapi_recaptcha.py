#!/usr/bin/env python3
"""Install webapi recaptcha drop-in and keep fail-open until a real secret exists."""
from __future__ import annotations

import hashlib
import shutil
import time
from pathlib import Path

DROPIN = Path("/tmp/recaptcha_dropin.py")
DEST = Path("/var/www/samphone-main/backend/recaptcha.py")
ENVP = Path("/var/www/samphone-main/backend/.env")
WANT = "b8413dc3cd12128d1408c90c1cbefb6db55fb2ff4e3f9f102533824aa7e38fe4"
BAK = Path("/root/security-rollback-20261223")


def main() -> int:
    got = hashlib.sha256(DROPIN.read_bytes()).hexdigest()
    if got != WANT:
        raise SystemExit(f"drop-in hash mismatch {got}")

    BAK.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d%H%M%S")
    shutil.copy2(DEST, BAK / "webapi-recaptcha.py.bak")
    shutil.copy2(DEST, BAK / f"webapi-recaptcha.py.pre-{ts}")
    shutil.copy2(ENVP, BAK / f"webapi-env.pre-recaptcha-{ts}")
    shutil.copy2(DROPIN, DEST)
    DEST.chmod(0o644)
    print("installed", hashlib.sha256(DEST.read_bytes()).hexdigest())

    lines = ENVP.read_text(encoding="utf-8", errors="replace").splitlines(True)
    recaptcha: dict[str, str] = {}
    out: list[str] = []
    wrote = False

    for line in lines:
        raw = line.rstrip("\n")
        if raw.strip() and not raw.lstrip().startswith("#") and "=" in raw:
            k, v = raw.split("=", 1)
            k = k.strip()
            if k.startswith("RECAPTCHA_"):
                recaptcha[k] = v
                continue
        out.append(line if line.endswith("\n") else line + "\n")

    secret = (recaptcha.get("RECAPTCHA_SECRET_KEY") or "").strip().strip("\"'")
    recaptcha.setdefault("RECAPTCHA_SECRET_KEY", "")
    recaptcha.setdefault("RECAPTCHA_SITE_KEY", "")
    recaptcha.setdefault("RECAPTCHA_MIN_SCORE", "0.5")
    # Empty secret + ENVIRONMENT=production would 503 protected routes.
    if not secret:
        recaptcha["RECAPTCHA_REQUIRED"] = "0"
    elif recaptcha.get("RECAPTCHA_REQUIRED", "").strip() == "0":
        recaptcha.pop("RECAPTCHA_REQUIRED", None)

    block = [
        f"{k}={recaptcha[k]}\n"
        for k in (
            "RECAPTCHA_SITE_KEY",
            "RECAPTCHA_SECRET_KEY",
            "RECAPTCHA_MIN_SCORE",
            "RECAPTCHA_REQUIRED",
        )
        if k in recaptcha
    ]
    # Insert after ENVIRONMENT line when possible.
    final: list[str] = []
    for line in out:
        final.append(line)
        if not wrote and line.startswith("ENVIRONMENT="):
            final.append("\n")
            final.extend(block)
            wrote = True
    if not wrote:
        final.append("\n# reCAPTCHA\n")
        final.extend(block)

    ENVP.write_text("".join(final), encoding="utf-8")
    for k in ("RECAPTCHA_SITE_KEY", "RECAPTCHA_SECRET_KEY", "RECAPTCHA_MIN_SCORE", "RECAPTCHA_REQUIRED"):
        if k not in recaptcha:
            continue
        v = recaptcha[k]
        if "SECRET" in k or "SITE" in k:
            print(f"{k}: set={bool(v.strip())} len={len(v.strip())}")
        else:
            print(f"{k}={v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
