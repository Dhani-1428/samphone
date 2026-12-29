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
    "pt": "pt-PT",
    "pt-pt": "pt-PT",
    "pt-br": "pt-PT",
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


def _dict_code(code: str) -> str:
    """Phrase-book and glossary tables are keyed by site language, not Google codes."""
    if code == "pt-PT":
        return "pt"
    return code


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


def _preserve_case(src: str, dst: str) -> str:
    if not src or not dst:
        return dst
    if src.isupper():
        return dst.upper()
    if src[0].isupper():
        return dst[:1].upper() + dst[1:]
    return dst


def _replace_pt_word(text: str, src: str, dst: str) -> str:
    def repl(match: re.Match[str]) -> str:
        return _preserve_case(match.group(0), dst)

    return re.sub(rf"\b{re.escape(src)}\b", repl, text, flags=re.I)


def to_portugal_portuguese(text: str) -> str:
    """Rewrite Brazilian or mixed machine output into Portugal Portuguese."""
    original = (text or "").strip()
    out = original
    if not out:
        return out

    phrase_map = (
        (r"\bprotetor(?:es)? de tela\b", "película de ecrã"),
        (r"\bprotetores de ecrã\b", "películas de ecrã"),
        (r"\bprotetor de ecrã\b", "película de ecrã"),
        (r"\bfilme(?:s)? de tela\b", "película de ecrã"),
        (r"\bpel[ií]cula(?:s)? de tela\b", "película de ecrã"),
        (r"\btela sens[ií]vel ao toque\b", "ecrã tátil"),
        (r"\btelefones celulares\b", "telemóveis"),
        (r"\btelefone celular\b", "telemóvel"),
        (r"\bcapas de celular\b", "capas de telemóvel"),
        (r"\bcapa de celular\b", "capa de telemóvel"),
        (r"\bcapas de telefone\b", "capas de telemóvel"),
        (r"\bcapa de telefone\b", "capa de telemóvel"),
        (r"\bcontate-nos\b", "contacte-nos"),
        (r"\bcontato conosco\b", "contacto connosco"),
        (r"\bvocê pode\b", "pode"),
        (r"\bvoce pode\b", "pode"),
        (r"\becrã do telefone\b", "ecrã do telemóvel"),
        (r"\bdo telefone\b", "do telemóvel"),
        (r"\ba tela\b", "o ecrã"),
        (r"\bà tela\b", "ao ecrã"),
        (r"\bda tela\b", "do ecrã"),
        (r"\bna tela\b", "no ecrã"),
        (r"\bas telas\b", "os ecrãs"),
        (r"\bdas telas\b", "dos ecrãs"),
        (r"\bnas telas\b", "nos ecrãs"),
        (r"\besta tela\b", "este ecrã"),
        (r"\bessa tela\b", "esse ecrã"),
        (r"\baquela tela\b", "aquele ecrã"),
        (r"\bno telefone\b", "no telemóvel"),
        (r"\bpara o telefone\b", "para o telemóvel"),
        (r"\bpara telefone\b", "para telemóvel"),
        (r"\becrã está quebrada\b", "ecrã está partido"),
        (r"\becrã quebrada\b", "ecrã partido"),
        (r"\becrãs quebradas\b", "ecrãs partidos"),
        (r"\becrã quebrado\b", "ecrã partido"),
        (r"\bfilmes de ecrã\b", "películas de ecrã"),
        (r"\bfilme de ecrã\b", "película de ecrã"),
        (r"\bfilmes de tela\b", "películas de ecrã"),
        (r"\bfilme de tela\b", "película de ecrã"),
        (r"\bcondição:\s*new\b", "Condição: Novo"),
        (r"\bmodelo exacto\b", "modelo exato"),
        (r"\brevise os artigos\b", "reveja os artigos"),
        (r"\bconecte-se\b", "inicie sessão"),
        (r"\blista de desejos\b", "favoritos"),
        (r"\brastrear pedido\b", "acompanhar encomenda"),
        (r"\bentre em contato\b", "entre em contacto"),
        (r"\bvocês oferecem\b", "oferecem"),
        (r"\bsomente em estoque\b", "apenas em stock"),
        (r"\bapenas em estoque\b", "apenas em stock"),
        (r"\bofertas malucas\b", "ofertas especiais"),
        (r"\bacabei de chegar\b", "acabaram de chegar"),
        (r"\bagende um reparação\b", "marque uma reparação"),
        (r"\bagende uma reparação\b", "marque uma reparação"),
    )
    for pattern, repl in phrase_map:
        out = re.sub(pattern, repl, out, flags=re.I)

    word_map = (
        ("celulares", "telemóveis"),
        ("celular", "telemóvel"),
        ("telas", "ecrãs"),
        ("tela", "ecrã"),
        ("aplicativos", "aplicações"),
        ("aplicativo", "aplicação"),
        ("contatos", "contactos"),
        ("contato", "contacto"),
        ("contate", "contacte"),
        ("conosco", "connosco"),
        ("ônibus", "autocarro"),
        ("usuários", "utilizadores"),
        ("usuário", "utilizador"),
        ("cadastro", "registo"),
        ("deletar", "eliminar"),
        ("geladeira", "frigorífico"),
        ("banheiro", "casa de banho"),
        ("estoques", "stocks"),
        ("estoque", "stock"),
        ("frete", "portes"),
        ("protecções", "proteções"),
        ("protecção", "proteção"),
        ("exactos", "exatos"),
        ("exacto", "exato"),
        ("acções", "ações"),
        ("acção", "ação"),
        ("óptimos", "ótimos"),
        ("óptimo", "ótimo"),
        ("reparo", "reparação"),
        ("arquivos", "ficheiros"),
        ("arquivo", "ficheiro"),
        ("xícara", "chávena"),
        ("suco", "sumo"),
        ("trem", "comboio"),
        ("grampeador", "agrafador"),
    )
    for src, dst in word_map:
        out = _replace_pt_word(out, src, dst)

    out = re.sub(r"\bvoc[eê]\b", "", out, flags=re.I)
    out = re.sub(
        r"\b(ecrã(?:\s+\w+){0,6}\s+está\s+)quebrada\b",
        r"\1partido",
        out,
        flags=re.I,
    )
    out = re.sub(
        r"\b(ecrã(?:\s+\w+){0,6}\s+está\s+)quebrado\b",
        r"\1partido",
        out,
        flags=re.I,
    )
    out = re.sub(r"\bprotetores de ecrã\b", "películas de ecrã", out, flags=re.I)
    out = re.sub(r"\bprotetor de ecrã\b", "película de ecrã", out, flags=re.I)
    out = re.sub(r"\s{2,}", " ", out).strip()
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    if original[:1].isupper() and out[:1].islower():
        out = out[:1].upper() + out[1:]
    return out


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
    "Checkout": {
        "pt": "Finalizar compra",
        "es": "Pagar",
        "fr": "Paiement",
        "nl": "Afrekenen",
        "hi": "चेकआउट",
        "pa": "ਚੈੱਕਆਉਟ",
        "ur": "چیک آؤٹ",
    },
    "Log In": {
        "pt": "Iniciar sessão",
        "es": "Iniciar sesión",
        "fr": "Connexion",
        "nl": "Inloggen",
        "hi": "लॉग इन",
        "pa": "ਲਾਗ ਇਨ",
        "ur": "لاگ ان",
    },
    "Register": {
        "pt": "Registo",
        "es": "Registro",
        "fr": "Inscription",
        "nl": "Registreren",
        "hi": "रजिस्टर",
        "pa": "ਰਜਿਸਟਰ",
        "ur": "رجسٹر",
    },
    "Wishlist": {
        "pt": "Favoritos",
        "es": "Favoritos",
        "fr": "Favoris",
        "nl": "Verlanglijst",
        "hi": "विशलिस्ट",
        "pa": "ਵਿਸ਼ਲਿਸਟ",
        "ur": "خواہشات",
    },
    "Track Order": {
        "pt": "Acompanhar encomenda",
        "es": "Seguir pedido",
        "fr": "Suivre la commande",
        "nl": "Bestelling volgen",
        "hi": "ऑर्डर ट्रैक करें",
        "pa": "ਆਰਡਰ ਟਰੈਕ ਕਰੋ",
        "ur": "آرڈر ٹریک کریں",
    },
    "Book a Repair": {
        "pt": "Marcar reparação",
        "es": "Reservar reparación",
        "fr": "Réserver une réparation",
        "nl": "Reparatie boeken",
        "hi": "मरम्मत बुक करें",
        "pa": "ਮੁਰੰਮਤ ਬੁੱਕ ਕਰੋ",
        "ur": "مرمت بک کریں",
    },
    "Crazy Deals": {
        "pt": "Ofertas especiais",
        "es": "Ofertas especiales",
        "fr": "Offres spéciales",
        "nl": "Speciale aanbiedingen",
        "hi": "खास ऑफ़र",
        "pa": "ਖਾਸ ਪੇਸ਼ਕਸ਼ਾਂ",
        "ur": "خاص پیشکشیں",
    },
    "Service Pack": {
        "pt": "Pacote de serviço",
        "es": "Pack de servicio",
        "fr": "Pack service",
        "nl": "Servicepakket",
        "hi": "सर्विस पैक",
        "pa": "ਸਰਵਿਸ ਪੈਕ",
        "ur": "سروس پیک",
    },
    "Cut-Offs": {
        "pt": "Hora-limite",
        "es": "Hora límite",
        "fr": "Heure limite",
        "nl": "Deadline",
        "hi": "कट-ऑफ",
        "pa": "ਕੱਟ-ਆਫ",
        "ur": "کٹ آف",
    },
    "Screen films": {
        "pt": "Películas de ecrã",
        "es": "Protectores de pantalla",
        "fr": "Protections d'écran",
        "nl": "Screenprotectors",
        "hi": "स्क्रीन फिल्म",
        "pa": "ਸਕ੍ਰੀਨ ਫਿਲਮਾਂ",
        "ur": "اسکرین فلمیں",
    },
    "Screen film": {
        "pt": "Película de ecrã",
        "es": "Protector de pantalla",
        "fr": "Protection d'écran",
        "nl": "Screenprotector",
        "hi": "स्क्रीन फिल्म",
        "pa": "ਸਕ੍ਰੀਨ ਫਿਲਮ",
        "ur": "اسکرین فلم",
    },
    "Just landed — check out our latest additions!": {
        "pt": "Acabaram de chegar — veja as últimas adições!",
        "es": "Recién llegados: ¡mira las últimas incorporaciones!",
        "fr": "Tout juste arrivés : découvrez nos derniers ajouts !",
        "nl": "Net binnen - bekijk onze nieuwste toevoegingen!",
        "hi": "अभी आए — हमारे नए प्रोडक्ट देखें!",
        "pa": "ਹੁਣੇ ਆਏ — ਨਵੇਂ ਉਤਪਾਦ ਵੇਖੋ!",
        "ur": "ابھی آئے — نئی مصنوعات دیکھیں!",
    },
    "Condition: New": {
        "pt": "Condição: Novo",
        "es": "Condición: Nuevo",
        "fr": "État : Neuf",
        "nl": "Staat: Nieuw",
        "hi": "स्थिति: नया",
        "pa": "ਹਾਲਤ: ਨਵਾਂ",
        "ur": "حالت: نیا",
    },
    "Get in Touch": {
        "pt": "Contacte-nos",
        "es": "Contacto",
        "fr": "Contactez-nous",
        "nl": "Neem contact op",
        "hi": "संपर्क करें",
        "pa": "ਸੰਪਰਕ ਕਰੋ",
        "ur": "رابطہ کریں",
    },
    "In stock only": {
        "pt": "Apenas em stock",
        "es": "Solo en stock",
        "fr": "En stock uniquement",
        "nl": "Alleen op voorraad",
        "hi": "केवल स्टॉक में",
        "pa": "ਸਿਰਫ਼ ਸਟਾਕ ਵਿੱਚ",
        "ur": "صرف اسٹاک میں",
    },
    "Mobile phones": {
        "pt": "Telemóveis",
        "es": "Teléfonos móviles",
        "fr": "Téléphones mobiles",
        "nl": "Mobiele telefoons",
        "hi": "मोबाइल फ़ोन",
        "pa": "ਮੋਬਾਈਲ ਫ਼ੋਨ",
        "ur": "موبائل فون",
    },
}


def _phrase_book_lookup(text: str, target: str) -> str:
    code = _dict_code(_normalize_target(target))
    raw = (text or "").strip()
    row = _PHRASE_BOOK.get(raw)
    if not row:
        lowered = raw.lower()
        for key, value in _PHRASE_BOOK.items():
            if key.lower() == lowered:
                row = value
                break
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
        got = _usable(result or "")
        if got:
            return got
        if code == "pt-PT":
            result = GoogleTranslator(source="auto", target="pt").translate(text[:4500])
            return _usable(result or "")
        return ""
    except Exception:
        if _normalize_target(target) == "pt-PT":
            try:
                from deep_translator import GoogleTranslator

                result = GoogleTranslator(source="auto", target="pt").translate(text[:4500])
                return _usable(result or "")
            except Exception:
                return ""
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
        got = _usable(r.json().get("responseData", {}).get("translatedText", "") or "")
        if got or code != "pt-PT":
            return got
        r = requests.get(
            "https://api.mymemory.translated.net/get",
            params={"q": text[:450], "langpair": "en|pt"},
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
    "brown": {"pt": "castanho", "es": "marrón", "fr": "marron", "nl": "bruin", "hi": "भूरा", "pa": "ਭੂਰਾ", "ur": "بھورا"},
    "orange": {"pt": "laranja", "es": "naranja", "fr": "orange", "nl": "oranje", "hi": "नारंगी", "pa": "ਸੰਤਰੀ", "ur": "نارنجی"},
    "gray": {"pt": "cinzento", "es": "gris", "fr": "gris", "nl": "grijs", "hi": "धूसर", "pa": "ਸਲੇਟੀ", "ur": "سرمئی"},
    "grey": {"pt": "cinzento", "es": "gris", "fr": "gris", "nl": "grijs", "hi": "धूसर", "pa": "ਸਲੇਟੀ", "ur": "سرمئی"},
    "green": {"pt": "verde", "es": "verde", "fr": "vert", "nl": "groen", "hi": "हरा", "pa": "ਹਰਾ", "ur": "سبز"},
    "red": {"pt": "vermelho", "es": "rojo", "fr": "rouge", "nl": "rood", "hi": "लाल", "pa": "ਲਾਲ", "ur": "سرخ"},
    "gold": {"pt": "dourado", "es": "dorado", "fr": "or", "nl": "goud", "hi": "सुनहरा", "pa": "ਸੁਨਹਿਰੀ", "ur": "سنہری"},
    "pink": {"pt": "rosa", "es": "rosa", "fr": "rose", "nl": "roze", "hi": "गुलाबी", "pa": "ਗੁਲਾਬੀ", "ur": "گلابی"},
    "purple": {"pt": "roxo", "es": "morado", "fr": "violet", "nl": "paars", "hi": "बैंगनी", "pa": "ਜਾਮਨੀ", "ur": "جامنی"},
    "yellow": {"pt": "amarelo", "es": "amarillo", "fr": "jaune", "nl": "geel", "hi": "पीला", "pa": "ਪੀਲਾ", "ur": "پیلا"},
    "glass": {"pt": "vidro", "es": "cristal", "fr": "verre", "nl": "glas", "hi": "ग्लास", "pa": "ਗਲਾਸ", "ur": "گلاس"},
    "new": {"pt": "novo", "es": "nuevo", "fr": "nouveau", "nl": "nieuw", "hi": "नया", "pa": "ਨਵਾਂ", "ur": "نیا"},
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
    code = _dict_code(_normalize_target(target))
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
        if translated and code == "pt-PT":
            translated = to_portugal_portuguese(translated)
            if str(text)[:1].isupper() and translated[:1].islower():
                translated = translated[:1].upper() + translated[1:]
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
    if not cached and code == "pt-PT":
        cached = _usable(_cache.get(f"pt:{text}", ""))
    if cached and not _is_identity_poison(text, cached, code) and not _mostly_still_english(text, cached):
        if code == "pt-PT":
            cached = to_portugal_portuguese(cached)
            _cache[key] = cached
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
        if not hit and code == "pt-PT":
            hit = _usable(_cache.get(f"pt:{piece}", ""))
        if hit and not _is_identity_poison(piece, hit, code) and not _mostly_still_english(piece, hit):
            if code == "pt-PT":
                hit = to_portugal_portuguese(hit)
                _cache[piece_key] = hit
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
    if translated and code == "pt-PT":
        translated = to_portugal_portuguese(translated)
        if str(text)[:1].isupper() and translated[:1].islower():
            translated = translated[:1].upper() + translated[1:]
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
