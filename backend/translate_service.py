"""Translate catalog text with persistent on-disk cache."""
from __future__ import annotations

import json
import re
from pathlib import Path

import requests

ROOT = Path(__file__).parent
CACHE_PATH = ROOT / "translation_cache.json"
_cache: dict[str, str] = {}

# Google Translate / MyMemory language codes
LANG_CODES: dict[str, str] = {
    "en": "en",
    "pt": "pt",
    "fr": "fr",
    "es": "es",
    "nl": "nl",
    "hi": "hi",
    "pa": "pa",
    "ur": "ur",
    "de": "de",
    "it": "it",
    "ro": "ro",
    "pl": "pl",
    "tr": "tr",
    "ar": "ar",
    "zh": "zh-CN",
    "zh-cn": "zh-CN",
    "ja": "ja",
    "ko": "ko",
    "ru": "ru",
}


def _normalize_target(target: str) -> str:
    key = (target or "pt").strip().lower()
    return LANG_CODES.get(key, key)


def _load() -> None:
    global _cache
    if CACHE_PATH.exists():
        try:
            _cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            _cache = {}


def _save() -> None:
    try:
        CACHE_PATH.write_text(json.dumps(_cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


_BAD_MARKERS = (
    "PLEASE SELECT TWO DISTINCT LANGUAGES",
    "MYMEMORY WARNING",
    "QUERY LENGTH LIMIT",
    "INVALID LANGUAGE PAIR",
    "QUOTA EXCEEDED",
    "MATCH THIS CRITERIA",
)


def _usable(text: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    upper = cleaned.upper()
    if any(marker in upper for marker in _BAD_MARKERS):
        return ""
    if re.search(r"\bNO .+\b(MATCH|FOUND|AVAILABLE)\b", upper):
        return ""
    return cleaned


def _fix_sim_tray_corruption(source: str, translated: str) -> str:
    """MyMemory pt→en treats Portuguese SIM ('yes') as YES — keep SIM Tray intact."""
    out = (translated or "").strip()
    if not out:
        return out
    if re.search(r"\bSIM\s+Tray\b", source or "", flags=re.I) and re.search(
        r"\bYES\s+Tray\b", out, flags=re.I
    ):
        out = re.sub(r"\bYES\s+Tray\b", "SIM Tray", out, flags=re.I)
    return out


def _looks_latin_ascii(text: str) -> bool:
    s = (text or "").strip()
    if len(s) < 3:
        return False
    if not re.fullmatch(r"[\x00-\x7F]+", s):
        return False
    return bool(re.search(r"[A-Za-z]{3,}", s))


def _is_identity_poison(source: str, translated: str, target: str) -> bool:
    """Failed API calls used to cache source==target for pt/fr/… forever."""
    code = _normalize_target(target)
    if code in {"en", "en-us", "en-gb"}:
        return False
    src = (source or "").strip()
    dst = (translated or "").strip()
    if not src or src != dst:
        return False
    return _looks_latin_ascii(src)


# High-traffic UI / rail phrases — used when live translators are rate-limited.
_PHRASE_BOOK: dict[str, dict[str, str]] = {
    "Headphones": {
        "pt": "Auscultadores",
        "es": "Auriculares",
        "fr": "Écouteurs",
        "nl": "Koptelefoons",
        "hi": "हेडफ़ोन",
        "pa": "ਹੈਡਫੋਨ",
        "ur": "ہیڈفونز",
    },
    "Repair Tools": {
        "pt": "Ferramentas de reparação",
        "es": "Herramientas de reparación",
        "fr": "Outils de réparation",
        "nl": "Reparatiegereedschap",
        "hi": "मरम्मत उपकरण",
        "pa": "ਮੁਰੰਮਤ ਟੂਲ",
        "ur": "مرمت کے اوزار",
    },
    "Memory Cards": {
        "pt": "Cartões de memória",
        "es": "Tarjetas de memoria",
        "fr": "Cartes mémoire",
        "nl": "Geheugenkaarten",
        "hi": "मेमोरी कार्ड",
        "pa": "ਮੈਮੋਰੀ ਕਾਰਡ",
        "ur": "میموری کارڈز",
    },
    "Adapters": {
        "pt": "Adaptadores",
        "es": "Adaptadores",
        "fr": "Adaptateurs",
        "nl": "Adapters",
        "hi": "एडाप्टर",
        "pa": "ਐਡਾਪਟਰ",
        "ur": "اڈاپٹر",
    },
    "Mobile Car Support": {
        "pt": "Suporte de carro",
        "es": "Soporte para coche",
        "fr": "Support voiture",
        "nl": "Auto-houder",
        "hi": "कार सपोर्ट",
        "pa": "ਕਾਰ ਸਪੋਰਟ",
        "ur": "کار سپورٹ",
    },
    "MagSafe Covers": {
        "pt": "Capas MagSafe",
        "es": "Fundas MagSafe",
        "fr": "Coques MagSafe",
        "nl": "MagSafe-hoesjes",
        "hi": "MagSafe कवर",
        "pa": "MagSafe ਕਵਰ",
        "ur": "MagSafe کور",
    },
    "Power Bank": {
        "pt": "Power bank",
        "es": "Power bank",
        "fr": "Batterie externe",
        "nl": "Powerbank",
        "hi": "पावर बैंक",
        "pa": "ਪਾਵਰ ਬੈਂਕ",
        "ur": "پاور بینک",
    },
    "Cables": {
        "pt": "Cabos",
        "es": "Cables",
        "fr": "Câbles",
        "nl": "Kabels",
        "hi": "केबल्स",
        "pa": "ਕੇਬਲ",
        "ur": "کیبلز",
    },
    "Phone Covers": {
        "pt": "Capas de telemóvel",
        "es": "Fundas de móvil",
        "fr": "Coques téléphone",
        "nl": "Telefoonhoesjes",
        "hi": "फोन कवर",
        "pa": "ਫੋਨ ਕਵਰ",
        "ur": "فون کور",
    },
    "Screen Protectors": {
        "pt": "Películas de ecrã",
        "es": "Protectores de pantalla",
        "fr": "Protections d'écran",
        "nl": "Screenprotectors",
        "hi": "स्क्रीन प्रोटेक्टर",
        "pa": "ਸਕ੍ਰੀਨ ਪ੍ਰੋਟੈਕਟਰ",
        "ur": "اسکرین پروٹیکٹر",
    },
    "Chargers": {
        "pt": "Carregadores",
        "es": "Cargadores",
        "fr": "Chargeurs",
        "nl": "Opladers",
        "hi": "चार्जर",
        "pa": "ਚਾਰਜਰ",
        "ur": "چارجرز",
    },
    "Smartwatches": {
        "pt": "Smartwatches",
        "es": "Smartwatches",
        "fr": "Montres connectées",
        "nl": "Smartwatches",
        "hi": "स्मार्टवॉच",
        "pa": "ਸਮਾਰਟਵਾਚ",
        "ur": "اسمارٹ واچز",
    },
    "Accessories": {
        "pt": "Acessórios",
        "es": "Accesorios",
        "fr": "Accessoires",
        "nl": "Accessoires",
        "hi": "एक्सेसरीज़",
        "pa": "ਐਕਸੈਸਰੀਜ਼",
        "ur": "لوازمات",
    },
    "New Arrivals": {
        "pt": "Novidades",
        "es": "Novedades",
        "fr": "Nouveautés",
        "nl": "Nieuw binnen",
        "hi": "नए आगमन",
        "pa": "ਨਵੀਆਂ ਆਮਦਾਂ",
        "ur": "نئی آمد",
    },
    "Best Sellers": {
        "pt": "Mais vendidos",
        "es": "Más vendidos",
        "fr": "Meilleures ventes",
        "nl": "Bestsellers",
        "hi": "बेस्ट सेलर",
        "pa": "ਵੱਧ ਵਿਕਣ ਵਾਲੇ",
        "ur": "بہترین فروخت",
    },
}


def _phrase_book_lookup(text: str, target: str) -> str:
    code = _normalize_target(target)
    row = _PHRASE_BOOK.get((text or "").strip())
    if not row:
        return ""
    return _usable(row.get(code, ""))


def _mostly_still_english(source: str, translated: str) -> bool:
    """Glossary-only swaps leave most English tokens intact — do not treat as a real translate."""
    src_words = re.findall(r"[A-Za-z]{3,}", (source or "").lower())
    if len(src_words) < 6:
        return False
    dst = (translated or "").lower()
    same = sum(1 for w in src_words if w in dst)
    return same / max(len(src_words), 1) >= 0.55


def _purge_bad_cache() -> None:
    bad = [key for key, value in _cache.items() if not _usable(str(value))]
    for key, value in list(_cache.items()):
        src = key.split(":", 1)[1] if ":" in key else ""
        code = key.split(":", 1)[0] if ":" in key else ""
        if re.search(r"\bYES\s+Tray\b", str(value), flags=re.I) and re.search(
            r"\bSIM\s+Tray\b", src, flags=re.I
        ):
            bad.append(key)
        if _is_identity_poison(src, str(value), code):
            bad.append(key)
        if code not in {"en", "en-us", "en-gb"} and _mostly_still_english(src, str(value)):
            bad.append(key)
    if not bad:
        return
    for key in set(bad):
        _cache.pop(key, None)
    _save()


_load()
_purge_bad_cache()


def _parse_google_payload(data: object) -> str:
    """Accept both gtx nested arrays and clients5 flat string arrays."""
    if isinstance(data, list) and data:
        if isinstance(data[0], str):
            return "".join(part for part in data if isinstance(part, str)).strip()
        chunks = data[0] if isinstance(data[0], list) else []
        return "".join(
            row[0] for row in chunks if isinstance(row, list) and isinstance(row[0], str)
        ).strip()
    return ""


def _google_clients5_translate(text: str, target: str) -> str:
    """Chrome-dict endpoint — still works when translate.googleapis.com gtx is IP-blocked."""
    try:
        import urllib.parse

        code = _normalize_target(target)
        # Keep requests short; long PDP copy is chunked by the caller.
        q = urllib.parse.quote((text or "")[:1500])
        if not q:
            return ""
        # Use en (not auto) — catalog copy is English; sl=auto often returns empty on this endpoint.
        url = (
            "https://clients5.google.com/translate_a/t"
            f"?client=dict-chrome-ex&sl=en&tl={urllib.parse.quote(code)}&q={q}"
        )
        r = requests.get(
            url,
            timeout=20,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "application/json,text/plain,*/*",
            },
        )
        if r.status_code >= 400:
            return ""
        return _usable(_parse_google_payload(r.json()))
    except Exception:
        return ""


def _google_gtx_translate(text: str, target: str) -> str:
    """Unofficial Google translate endpoint (same as the storefront client fallback)."""
    try:
        import urllib.parse

        code = _normalize_target(target)
        q = urllib.parse.quote(text[:4500])
        url = (
            "https://translate.googleapis.com/translate_a/single"
            f"?client=gtx&sl=auto&tl={urllib.parse.quote(code)}&dt=t&q={q}"
        )
        r = requests.get(
            url,
            timeout=20,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                "Referer": "https://translate.google.com/",
            },
        )
        if r.status_code >= 400:
            return ""
        return _usable(_parse_google_payload(r.json()))
    except Exception:
        return ""


def _google_translate(text: str, target: str) -> str:
    # clients5 first — VPS IP is often 429'd on translate.googleapis.com/gtx.
    via_clients5 = _google_clients5_translate(text, target)
    if via_clients5:
        return via_clients5
    gtx = _google_gtx_translate(text, target)
    if gtx:
        return gtx
    try:
        from deep_translator import GoogleTranslator

        code = _normalize_target(target)
        result = GoogleTranslator(source="auto", target=code).translate(text[:4500])
        return _usable(result or "")
    except Exception:
        return ""


def _chunk_for_translate(text: str, max_len: int = 900) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", (text or "").strip())
    parts = [p.strip() for p in parts if p and p.strip()]
    if not parts:
        return [text] if text else []
    chunks: list[str] = []
    buf = ""
    for part in parts:
        if not buf:
            buf = part
            continue
        if len(buf) + 1 + len(part) <= max_len:
            buf = f"{buf} {part}"
        else:
            chunks.append(buf)
            buf = part
    if buf:
        chunks.append(buf)
    return chunks


def _mymemory_translate(text: str, target: str) -> str:
    try:
        code = _normalize_target(target)
        # Catalog copy is English — always pair from en (old pt|{code} returned blanks).
        if code == "en":
            pair = "pt|en"
        else:
            pair = f"en|{code}"
        r = requests.get(
            "https://api.mymemory.translated.net/get",
            params={"q": text[:450], "langpair": pair},
            timeout=15,
        )
        r.raise_for_status()
        return _usable(r.json().get("responseData", {}).get("translatedText", "") or "")
    except Exception:
        return ""


_GLOSSARY_WORDS: dict[str, dict[str, str]] = {
    "battery": {"pt": "bateria", "es": "batería", "fr": "batterie", "nl": "batterij", "hi": "बैटरी", "pa": "ਬੈਟਰੀ", "ur": "بیٹری"},
    "batteries": {"pt": "baterias", "es": "baterías", "fr": "batteries", "nl": "batterijen", "hi": "बैटरी", "pa": "ਬੈਟਰੀ", "ur": "بیٹریاں"},
    "screen": {"pt": "ecrã", "es": "pantalla", "fr": "écran", "nl": "scherm", "hi": "स्क्रीन", "pa": "ਸਕ੍ਰੀਨ", "ur": "اسکرین"},
    "screens": {"pt": "ecrãs", "es": "pantallas", "fr": "écrans", "nl": "schermen", "hi": "स्क्रीन", "pa": "ਸਕ੍ਰੀਨ", "ur": "اسکرینز"},
    "charger": {"pt": "carregador", "es": "cargador", "fr": "chargeur", "nl": "oplader", "hi": "चार्जर", "pa": "ਚਾਰਜਰ", "ur": "چارجر"},
    "chargers": {"pt": "carregadores", "es": "cargadores", "fr": "chargeurs", "nl": "opladers", "hi": "चार्जर", "pa": "ਚਾਰਜਰ", "ur": "چارجرز"},
    "cable": {"pt": "cabo", "es": "cable", "fr": "câble", "nl": "kabel", "hi": "केबल", "pa": "ਕੇਬਲ", "ur": "کیبل"},
    "cables": {"pt": "cabos", "es": "cables", "fr": "câbles", "nl": "kabels", "hi": "केबल्स", "pa": "ਕੇਬਲ", "ur": "کیبلز"},
    "case": {"pt": "capa", "es": "funda", "fr": "coque", "nl": "hoesje", "hi": "केस", "pa": "ਕੇਸ", "ur": "کیس"},
    "cases": {"pt": "capas", "es": "fundas", "fr": "coques", "nl": "hoesjes", "hi": "केस", "pa": "ਕੇਸ", "ur": "کیسز"},
    "cover": {"pt": "capa", "es": "funda", "fr": "coque", "nl": "hoes", "hi": "कवर", "pa": "ਕਵਰ", "ur": "کور"},
    "covers": {"pt": "capas", "es": "fundas", "fr": "coques", "nl": "hoezen", "hi": "कवर", "pa": "ਕਵਰ", "ur": "کورز"},
    "white": {"pt": "branco", "es": "blanco", "fr": "blanc", "nl": "wit", "hi": "सफेद", "pa": "ਚਿੱਟਾ", "ur": "سفید"},
    "black": {"pt": "preto", "es": "negro", "fr": "noir", "nl": "zwart", "hi": "काला", "pa": "ਕਾਲਾ", "ur": "سیاہ"},
    "blue": {"pt": "azul", "es": "azul", "fr": "bleu", "nl": "blauw", "hi": "नीला", "pa": "ਨੀਲਾ", "ur": "نیلا"},
    "silver": {"pt": "prata", "es": "plata", "fr": "argent", "nl": "zilver", "hi": "सिल्वर", "pa": "ਸਿਲਵਰ", "ur": "سلور"},
    "repair": {"pt": "reparação", "es": "reparación", "fr": "réparation", "nl": "reparatie", "hi": "मरम्मत", "pa": "ਮੁਰੰਮਤ", "ur": "مرمت"},
    "tool": {"pt": "ferramenta", "es": "herramienta", "fr": "outil", "nl": "gereedschap", "hi": "उपकरण", "pa": "ਟੂਲ", "ur": "اوزار"},
    "tools": {"pt": "ferramentas", "es": "herramientas", "fr": "outils", "nl": "gereedschap", "hi": "उपकरण", "pa": "ਟੂਲ", "ur": "اوزار"},
    "camera": {"pt": "câmara", "es": "cámara", "fr": "caméra", "nl": "camera", "hi": "कैमरा", "pa": "ਕੈਮਰਾ", "ur": "کیمرہ"},
    "lens": {"pt": "lente", "es": "lente", "fr": "lentille", "nl": "lens", "hi": "लेंस", "pa": "ਲੈਂਸ", "ur": "لینس"},
    "speaker": {"pt": "altifalante", "es": "altavoz", "fr": "haut-parleur", "nl": "luidspreker", "hi": "स्पीकर", "pa": "ਸਪੀਕਰ", "ur": "سپیکر"},
    "adapter": {"pt": "adaptador", "es": "adaptador", "fr": "adaptateur", "nl": "adapter", "hi": "एडाप्टर", "pa": "ਐਡਾਪਟਰ", "ur": "اڈاپٹر"},
}


def _glossary_translate(text: str, target: str) -> str:
    """Replace common catalog English words when live APIs are rate-limited."""
    code = _normalize_target(target)
    if code in {"en", "en-us", "en-gb"} or not text:
        return ""
    out = str(text)

    def repl_word(match: re.Match[str]) -> str:
        raw = match.group(0)
        row = _GLOSSARY_WORDS.get(raw.lower())
        if not row:
            return raw
        dst = row.get(code) or ""
        if not dst:
            return raw
        if raw.isupper():
            return dst.upper()
        if raw[0].isupper():
            return dst[:1].upper() + dst[1:]
        return dst

    out = re.sub(r"[A-Za-z]+", repl_word, out)
    out = _usable(out)
    if out and out != str(text).strip() and not _is_identity_poison(text, out, code):
        return out
    return ""


def _translate_one_chunk(text: str, code: str) -> tuple[str, bool]:
    """Return (translated, durable). durable=False for glossary-only (do not cache)."""
    for fn, durable in (
        (_phrase_book_lookup, True),
        (_google_translate, True),
        (_mymemory_translate, True),
        (_glossary_translate, False),
    ):
        translated = _usable(fn(text, code))
        translated = _fix_sim_tray_corruption(str(text), translated or "") if translated else ""
        if not translated or _is_identity_poison(text, translated, code):
            continue
        if not durable and _mostly_still_english(text, translated):
            # Keep as last-resort display, but never persist.
            return translated, False
        return translated, durable
    return "", False


def translate_text(text: str, target: str = "pt") -> str:
    if not text or not str(text).strip():
        return text
    code = _normalize_target(target)
    # Identity translate is pointless and MyMemory often returns garbage for en→en.
    if code == "en" and re.fullmatch(r"[\x00-\x7F]+", str(text).strip()):
        return text
    key = f"{code}:{text}"
    cached = _usable(_cache.get(key, ""))
    if cached and not _is_identity_poison(text, cached, code) and not _mostly_still_english(text, cached):
        return cached
    if key in _cache:
        _cache.pop(key, None)

    # Long PDP descriptions: translate sentence chunks so clients5 URL stays short.
    pieces = _chunk_for_translate(str(text), 900) if len(str(text)) > 900 else [str(text)]
    out_parts: list[str] = []
    durable_all = True
    for piece in pieces:
        piece_key = f"{code}:{piece}"
        hit = _usable(_cache.get(piece_key, ""))
        if hit and not _is_identity_poison(piece, hit, code) and not _mostly_still_english(piece, hit):
            out_parts.append(hit)
            continue
        got, durable = _translate_one_chunk(piece, code)
        if got:
            if durable:
                _cache[piece_key] = got
            else:
                durable_all = False
            out_parts.append(got)
        else:
            durable_all = False
            out_parts.append(piece)

    translated = " ".join(out_parts).strip()
    translated = _fix_sim_tray_corruption(str(text), translated or "") if translated else ""
    # Never persist failed/identity/glossary-weak results — that froze storefront language.
    if (
        translated
        and not _is_identity_poison(text, translated, code)
        and not _mostly_still_english(text, translated)
        and durable_all
    ):
        _cache[key] = translated
        if len(_cache) % 10 == 0:
            _save()
        return translated
    if translated and not _is_identity_poison(text, translated, code):
        return translated
    return text


def translate_batch(texts: list[str], target: str = "pt") -> list[str]:
    from concurrent.futures import ThreadPoolExecutor
    import time

    if not texts:
        return []
    # Deduplicate while preserving order — avoids repeated API calls in one batch.
    seen: dict[str, int] = {}
    unique: list[str] = []
    for t in texts:
        if t not in seen:
            seen[t] = len(unique)
            unique.append(t)

    # Keep concurrency low so Google/MyMemory do not 429 the whole batch.
    def _one(t: str) -> str:
        out = translate_text(t, target)
        if out == t and _normalize_target(target) not in {"en", "en-us", "en-gb"}:
            time.sleep(0.15)
            out = translate_text(t, target)
        return out

    with ThreadPoolExecutor(max_workers=min(3, len(unique))) as pool:
        translated_unique = list(pool.map(_one, unique))
    return [translated_unique[seen[t]] for t in texts]


def clean_description(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"\s*Add to Wishlist\s*", " ", text, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned
