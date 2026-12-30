#!/usr/bin/env python3
"""Replace live theme-bulb overlay dark-text + long-cord rules; enlarge bulb in JS."""
from __future__ import annotations

import re
import time
from pathlib import Path

ASSETS = Path("/var/www/samphone-main/artifacts/samphone/dist/public/assets")
CSS = ASSETS / "theme-bulb.css"
JS = ASSETS / "theme-bulb.js"
STANDALONE = ASSETS / "dark-mode-text.css"
SRC = Path("/tmp/dark-mode-text.css")
ROLLBACK = Path("/root/security-rollback-20261223")
MARKER = "Additive dark-mode text fix"


def main() -> int:
    ROLLBACK.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d%H%M%S")
    body = SRC.read_text(encoding="utf-8")
    STANDALONE.write_text(body, encoding="utf-8")

    if CSS.is_file():
        (ROLLBACK / f"theme-bulb.css.bak-{ts}").write_text(CSS.read_text(encoding="utf-8"), encoding="utf-8")
        cur = CSS.read_text(encoding="utf-8")
        if MARKER in cur:
            # Drop previous additive block(s)
            cur = re.split(r"\n/\*\s*\n\s*Additive dark-mode text fix", cur, maxsplit=1)[0]
            # also handle without newline variants
            if MARKER in cur:
                idx = cur.find("/*")
                # find last Additive marker
                pos = cur.rfind(MARKER)
                if pos >= 0:
                    start = cur.rfind("/*", 0, pos)
                    if start >= 0:
                        cur = cur[:start].rstrip()
        CSS.write_text(cur.rstrip() + "\n\n" + body + f"\n/* patched {ts} */\n", encoding="utf-8")
        print("CSS_OK", CSS.stat().st_size)
    else:
        print("CSS_MISSING")

    if JS.is_file():
        (ROLLBACK / f"theme-bulb.js.bak-{ts}").write_text(JS.read_text(encoding="utf-8"), encoding="utf-8")
        js = JS.read_text(encoding="utf-8")
        js2 = js
        js2 = re.sub(
            r"var cordH = [^;]+;",
            "var cordH = 110 + px * 0.75;",
            js2,
            count=1,
        )
        js2 = re.sub(
            r"wrap\.style\.top = [^;]+;",
            'wrap.style.top = (3 + cordH) + "px";',
            js2,
            count=1,
        )
        js2 = js2.replace('width="24" height="30"', 'width="36" height="44"')
        js2 = js2.replace('width="18" height="22"', 'width="36" height="44"')
        # pull trigger a bit higher so short yanks don't toggle accidentally with long cord
        js2 = re.sub(r"maxPull >= \d+", "maxPull >= 40", js2)
        js2 = re.sub(r"Math\.min\(\d+,", "Math.min(80,", js2)
        if js2 != js:
            JS.write_text(js2, encoding="utf-8")
            print("JS_OK")
        else:
            print("JS_NOCHANGE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
