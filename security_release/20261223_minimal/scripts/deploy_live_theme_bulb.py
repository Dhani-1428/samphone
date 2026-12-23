#!/usr/bin/env python3
"""Surgical live deploy: keep exact current UI, enable theme + hanging bulb only.

Override FRONTEND_DEPLOY_LOCK — does NOT rsync a Mac build, does NOT use --delete.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

LIVE = Path("/var/www/samphone-main/artifacts/samphone/dist/public")
BACKUP_ROOT = Path("/root/samphone-frontend-backups")
BUNDLE = LIVE / "assets" / "index-17efix3-na200.js"
INDEX = LIVE / "index.html"
DROP_CSS = Path("/tmp/theme-bulb.css")
DROP_JS = Path("/tmp/theme-bulb.js")

OLD_FORCE = (
    'function hr(){const e=document.documentElement;e.classList.remove("dark"),'
    'e.style.colorScheme="light";try{localStorage.setItem("samphone-theme","light")}'
    "catch{}}function uc({children:e}){return d.useEffect(()=>{hr()},[]),"
    't.jsx(cc.Provider,{value:{theme:"light",toggleTheme:hr},children:e})}'
)

# Real theme provider (same localStorage key + html.dark). Keeps React tree intact.
NEW_THEME = (
    "function hr(){const e=document.documentElement;let s=\"light\";"
    "try{const v=localStorage.getItem(\"samphone-theme\");"
    "if(v===\"dark\"||v===\"light\")s=v}catch{}e.classList.toggle(\"dark\",s===\"dark\");"
    "e.style.colorScheme=s;return s}"
    "function pr(){const e=hr()===\"dark\"?\"light\":\"dark\";"
    "try{localStorage.setItem(\"samphone-theme\",e)}catch{}"
    "document.documentElement.classList.toggle(\"dark\",e===\"dark\");"
    "document.documentElement.style.colorScheme=e;"
    "try{window.dispatchEvent(new CustomEvent(\"samphone-theme-change\",{detail:e}))}catch{}"
    "return e}"
    "function uc({children:e}){const[s,n]=d.useState(()=>hr());"
    "const o=()=>n(pr());"
    "return d.useEffect(()=>{const a=()=>n(hr());"
    "window.addEventListener(\"samphone-theme-change\",a);"
    "return()=>window.removeEventListener(\"samphone-theme-change\",a)},[]),"
    "t.jsx(cc.Provider,{value:{theme:s,toggleTheme:o},children:e})}"
)

OLD_BOOT = """        try {
          document.documentElement.classList.remove("dark");
          document.documentElement.style.colorScheme = "light";
          localStorage.setItem("samphone-theme", "light");
        } catch (e) {}"""

NEW_BOOT = """        try {
          var __t = localStorage.getItem("samphone-theme");
          if (__t !== "dark" && __t !== "light") __t = "light";
          document.documentElement.classList.toggle("dark", __t === "dark");
          document.documentElement.style.colorScheme = __t;
          localStorage.setItem("samphone-theme", __t);
        } catch (e) {}"""


def main() -> int:
    if not LIVE.is_dir() or not BUNDLE.is_file() or not INDEX.is_file():
        raise SystemExit("live public tree missing expected files")
    if not DROP_CSS.is_file() or not DROP_JS.is_file():
        raise SystemExit("drop-in theme-bulb files missing in /tmp")

    ts = time.strftime("%Y%m%d%H%M%S")
    bak = BACKUP_ROOT / f"pre-bulb-overlay-{ts}"
    bak.mkdir(parents=True, exist_ok=True)
    # Copy critical entrypoints + current index bundle only (fast rollback)
    shutil.copy2(INDEX, bak / "index.html")
    shutil.copy2(BUNDLE, bak / "index-17efix3-na200.js")
    print("backup", bak)

    text = BUNDLE.read_text(encoding="utf-8", errors="strict")
    if OLD_FORCE not in text:
        if "function pr(){const e=hr()===" in text or 'samphone-theme-change' in text and "function pr()" in text:
            print("ok: bundle theme already patched")
        else:
            raise SystemExit("bundle theme force-light block not found — abort")
    else:
        text = text.replace(OLD_FORCE, NEW_THEME, 1)
        BUNDLE.write_text(text, encoding="utf-8")
        print("patched: theme provider in index-17efix3-na200.js")

    html = INDEX.read_text(encoding="utf-8", errors="strict")
    html2 = html
    html2 = html2.replace(
        '<html lang="en" style="color-scheme: light">',
        '<html lang="en" style="color-scheme: light dark">',
        1,
    )
    html2 = html2.replace(
        '<meta name="color-scheme" content="light only" />',
        '<meta name="color-scheme" content="light dark" />',
        1,
    )
    if OLD_BOOT in html2:
        html2 = html2.replace(OLD_BOOT, NEW_BOOT, 1)
        print("patched: index bootstrap theme")
    elif "classList.toggle(\"dark\", __t === \"dark\")" in html2:
        print("ok: index bootstrap already patched")
    else:
        raise SystemExit("index bootstrap force-light block not found — abort")

    # Install additive assets
    assets = LIVE / "assets"
    shutil.copy2(DROP_CSS, assets / "theme-bulb.css")
    shutil.copy2(DROP_JS, assets / "theme-bulb.js")
    print("copied theme-bulb assets")

    tag_css = '<link rel="stylesheet" href="/assets/theme-bulb.css" />'
    tag_js = '<script defer src="/assets/theme-bulb.js"></script>'
    if "theme-bulb.css" not in html2:
        html2 = html2.replace("</head>", f"    {tag_css}\n  </head>", 1)
    if "theme-bulb.js" not in html2:
        # After main module so React mounts first; defer still ok in body end
        if "</body>" in html2:
            html2 = html2.replace("</body>", f"    {tag_js}\n  </body>", 1)
        else:
            html2 += "\n" + tag_js + "\n"

    if html2 != html:
        INDEX.write_text(html2, encoding="utf-8")
        print("wrote index.html")
    else:
        print("index.html unchanged after asset tags check")

    # Verify
    assert (assets / "theme-bulb.js").is_file()
    assert (assets / "theme-bulb.css").is_file()
    assert "theme-bulb.js" in INDEX.read_text(encoding="utf-8")
    print("VERIFY_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
