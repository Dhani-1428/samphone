#!/usr/bin/env python3
"""Surgical patch: open CAMERA LENS → Parts; boxed/protector kits → Accessories."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

PATH = Path("/var/www/samphone-main/artifacts/samphone/dist/public/assets/account-17efix3-na200.js")

OLD_WT_TT = (
    r"function wt(e){return/\b(front\s*camera|rear\s*camera|back\s*camera|camera\s*module)\b/i.test(e)?!1:"
    r"/\b(?:camera|c[aâ]mara|c[aâ]mera)\s*lens\s*pack\b/i.test(e)}"
    r"function tt(e){return/\b(front\s*camera|rear\s*camera|back\s*camera|camera\s*module)\b/i.test(e)||wt(e)?!1:"
    r"/\b(3[\s-]*in[\s-]*1|lens\s*complete|camera\s*lens\s*complete|lens\s*protect|protector|kit)\b/i.test(e)?"
    r"/\b((?:camera|c[aâ]mara|c[aâ]mera)\s*lens|lente\s*c[aâ]mara|lens\s*ring|camera\s*glass|lens\s*glass)\b/i.test(e):"
    r"/\b((?:camera|c[aâ]mara|c[aâ]mera)\s*lens|lente\s*c[aâ]mara|lens\s*ring)\b/i.test(e)&&!/\bpack\b/i.test(e)}"
)

# tt = packaged kits/covers only; wt = open OEM rings + packs (excludes tt)
NEW_WT_TT = (
    r"function tt(e){return/\b(front\s*camera|rear\s*camera|back\s*camera|camera\s*module)\b/i.test(e)||"
    r"/\b(?:camera|c[aâ]mara|c[aâ]mera)\s*lens\s*pack\b/i.test(e)?!1:"
    r"/\b(3[\s-]*in[\s-]*1|lens\s*complete|camera\s*lens\s*complete|lens\s*protect|protector|"
    r"camera\s*lens\s*(?:kit|box)|(?:camera|lens)\s*cover|lens\s*box)\b/i.test(e)?"
    r"/\b((?:camera|c[aâ]mara|c[aâ]mera)\s*lens|lente\s*c[aâ]mara|lens\s*ring|camera\s*glass|lens\s*glass)\b/i.test(e)||"
    r"/\b(?:camera|lens)\s*cover\b/i.test(e)||/\bprotector\b/i.test(e):!1}"
    r"function wt(e){return/\b(front\s*camera|rear\s*camera|back\s*camera|camera\s*module)\b/i.test(e)||tt(e)?!1:"
    r"/\b(?:camera|c[aâ]mara|c[aâ]mera)\s*lens(?:\s*pack)?\b/i.test(e)||"
    r"/\b(lente\s*c[aâ]mara|lens\s*ring|camera\s*glass|lens\s*glass)\b/i.test(e)}"
)

OLD_CLS = 'let u;tt(r)?u="accessories":'
NEW_CLS = 'let u;wt(r)?u="parts":tt(r)?u="accessories":'


def main() -> None:
    text = PATH.read_text()
    if OLD_WT_TT not in text:
        raise SystemExit("old wt/tt block not found")
    if OLD_CLS not in text:
        raise SystemExit("classify branch not found")
    bak = PATH.with_name(PATH.name + ".bak-lensparts-" + datetime.now().strftime("%Y%m%d%H%M%S"))
    bak.write_text(text)
    out = text.replace(OLD_WT_TT, NEW_WT_TT, 1).replace(OLD_CLS, NEW_CLS, 1)
    PATH.write_text(out)
    print("patched", PATH)
    print("backup", bak)


if __name__ == "__main__":
    main()
