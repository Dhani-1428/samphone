#!/usr/bin/env python3
"""chattr -i index.html, cache-bust theme-bulb asset URLs, restore +i."""
from __future__ import annotations

import re
import shutil
import subprocess
import time
from pathlib import Path

IDX = Path("/var/www/samphone-main/artifacts/samphone/dist/public/index.html")
ROLLBACK = Path("/root/security-rollback-20261223")
V = "20261223dark2"


def main() -> int:
    ROLLBACK.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d%H%M%S")
    subprocess.check_call(["chattr", "-i", str(IDX)])
    shutil.copy2(IDX, ROLLBACK / f"index.html.pre-cachebust-{ts}")
    t = IDX.read_text(encoding="utf-8")
    t2 = re.sub(r"/assets/theme-bulb\.css[^\"'\s>]*", f"/assets/theme-bulb.css?v={V}", t)
    t2 = re.sub(r"/assets/theme-bulb\.js[^\"'\s>]*", f"/assets/theme-bulb.js?v={V}", t2)
    if "dark-mode-text.css" not in t2:
        needle = f'<link rel="stylesheet" href="/assets/theme-bulb.css?v={V}" />'
        add = (
            f'<link rel="stylesheet" href="/assets/theme-bulb.css?v={V}" />\n'
            f'      <link rel="stylesheet" href="/assets/dark-mode-text.css?v={V}" />'
        )
        if needle in t2:
            t2 = t2.replace(needle, add, 1)
        else:
            t2 = t2.replace(
                "</head>",
                f'      <link rel="stylesheet" href="/assets/dark-mode-text.css?v={V}" />\n</head>',
                1,
            )
    IDX.write_text(t2, encoding="utf-8")
    subprocess.check_call(["chattr", "+i", str(IDX)])
    for i, line in enumerate(IDX.read_text(encoding="utf-8").splitlines(), 1):
        if "theme-bulb" in line or "dark-mode-text" in line:
            print(f"{i}:{line.strip()}")
    print("DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
