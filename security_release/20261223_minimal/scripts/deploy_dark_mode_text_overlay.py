#!/usr/bin/env python3
"""Additive dark-mode text CSS for live public tree (no full frontend rebuild)."""
from __future__ import annotations

import shutil
import time
from pathlib import Path

SRC = Path("/tmp/dark-mode-text.css")
PUBLIC = Path("/var/www/samphone-main/artifacts/samphone/dist/public")
ASSETS = PUBLIC / "assets"
THEME_CSS = ASSETS / "theme-bulb.css"
STANDALONE = ASSETS / "dark-mode-text.css"
INDEX = PUBLIC / "index.html"
ROLLBACK = Path("/root/security-rollback-20261223")


def main() -> int:
    if not SRC.is_file():
        raise SystemExit(f"missing {SRC}")
    ROLLBACK.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d%H%M%S")
    if THEME_CSS.is_file():
        shutil.copy2(THEME_CSS, ROLLBACK / f"theme-bulb.css.bak-{ts}")
    if INDEX.is_file():
        shutil.copy2(INDEX, ROLLBACK / f"index.html.pre-dark-text-{ts}")

    body = SRC.read_text(encoding="utf-8")
    STANDALONE.write_text(body, encoding="utf-8")
    print(f"wrote {STANDALONE}")

    if THEME_CSS.is_file():
        cur = THEME_CSS.read_text(encoding="utf-8")
        if "Additive dark-mode text fix" not in cur:
            THEME_CSS.write_text(cur.rstrip() + "\n\n" + body + "\n", encoding="utf-8")
            print("appended into theme-bulb.css")
        else:
            print("theme-bulb.css already has dark-mode block")

    if INDEX.is_file():
        html = INDEX.read_text(encoding="utf-8")
        if "dark-mode-text.css" in html:
            print("index already links dark-mode-text.css")
        else:
            needle = '<link rel="stylesheet" href="/assets/theme-bulb.css" />'
            add = (
                '<link rel="stylesheet" href="/assets/theme-bulb.css" />\n'
                '      <link rel="stylesheet" href="/assets/dark-mode-text.css" />'
            )
            if needle in html:
                INDEX.write_text(html.replace(needle, add, 1), encoding="utf-8")
                print("index linked dark-mode-text.css")
            else:
                # fallback: before </head>
                INDEX.write_text(
                    html.replace(
                        "</head>",
                        '      <link rel="stylesheet" href="/assets/dark-mode-text.css" />\n</head>',
                        1,
                    ),
                    encoding="utf-8",
                )
                print("index linked dark-mode-text.css via </head>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
