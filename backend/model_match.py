"""Match products to a phone model (parts by wc_id + accessories by title)."""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Optional

from seed_data import MODELS

_FAMILIES = (
    # iPad / Watch titles often omit "Apple" / "iPhone" — keep them in-family.
    frozenset({"apple", "iphone", "ipad", "ipod", "iwatch"}),
    frozenset({"xiaomi", "redmi", "poco"}),
    frozenset({"samsung", "galaxy"}),
    frozenset({"honor"}),
    frozenset({"huawei"}),
    frozenset({"oppo"}),
    frozenset({"realme"}),
    frozenset({"vivo"}),
    frozenset({"motorola", "moto"}),
    frozenset({"oneplus", "one plus"}),
    frozenset({"nokia"}),
    frozenset({"google", "google pixel", "pixel"}),
    frozenset({"alcatel"}),
    frozenset({"tcl"}),
    frozenset({"zte"}),
    frozenset({"lg"}),
    frozenset({"lenovo"}),
    frozenset({"nothing"}),
    frozenset({"sony", "xperia"}),
)

_FAMILY_WORDS = tuple(sorted({w for fam in _FAMILIES for w in fam}, key=len, reverse=True))
_BARE_GENERATION_RE = re.compile(
    r"^\d{1,2}(?:\s+(?:pro(?:\s+max)?|plus|ultra|max|mini|air|lite|fe))*$",
    re.I,
)


def _family_for(brand: str) -> frozenset[str]:
    b = (brand or "").strip().lower()
    if not b:
        return frozenset()
    for fam in _FAMILIES:
        if b in fam:
            return fam
    return frozenset({b})


def brands_compatible(a: Optional[str], b: Optional[str]) -> bool:
    left = (a or "").strip()
    right = (b or "").strip()
    if not left or not right:
        return True
    if left.lower() == right.lower():
        return True
    return bool(_family_for(left) & _family_for(right))


def title_conflicts_with_brand(title: str, brand: str) -> bool:
    family = _family_for(brand)
    if not family:
        return False
    t = f" {(title or '').lower()} "
    for word in _FAMILY_WORDS:
        if word in family:
            continue
        if len(word) < 2:
            continue
        if f" {word} " in t or t.startswith(f"{word} ") or t.endswith(f" {word} "):
            return True
        if " " in word and word in t:
            return True
    return False


def is_bare_generation_alias(alias: str) -> bool:
    return bool(_BARE_GENERATION_RE.match((alias or "").strip()))


_NOTE_LINE_RE = re.compile(r"\bnote\b", re.I)


def title_has_note_line(title: str) -> bool:
    """True when the title names a Note-series device (Redmi Note, Galaxy Note, …)."""
    return bool(_NOTE_LINE_RE.search(title or ""))


def model_has_note_line(model_name: str) -> bool:
    return bool(_NOTE_LINE_RE.search(model_name or ""))


def _title_has_family_token(title: str, brand: str) -> bool:
    family = _family_for(brand)
    if not family:
        return True
    padded = f" {(title or '').lower()} "
    return any(f" {w} " in padded for w in family)


_MODEL_EXTENDERS = (
    "pro max",
    "pro plus",
    "pro+",
    "plus",
    "ultra",
    "mini",
    "pro",
    "max",
    "lite",
    "fe",
)

_NETWORK_RE = re.compile(r"\b(?:5g|4g|lte|dual\s*sim|wi-?fi)\b", re.I)
_HARDWARE_CODE_RE = re.compile(r"\b([a-z]{1,3}\d{3,4}[a-z]{0,2})\b", re.I)

_BRAND_PREFIXES = (
    "Samsung",
    "Xiaomi",
    "Apple",
    "iPhone",
    "Huawei",
    "Honor",
    "Oppo",
    "Realme",
    "Vivo",
    "Motorola",
    "Moto",
    "OnePlus",
    "Alcatel",
    "TCL",
    "ZTE",
    "Nokia",
    "Google",
    "LG",
    "Lenovo",
    "Galaxy",
    "Redmi",
    "Poco",
)


def _brand_model_names(brand: str) -> list[str]:
    return [m["name"] for m in MODELS if m.get("brand") == brand]


def _strip_network(value: str) -> str:
    return re.sub(r"\s+", " ", _NETWORK_RE.sub(" ", value or "")).strip()


@lru_cache(maxsize=4096)
def model_aliases(model_name: str, brand: str) -> tuple[str, ...]:
    """Title search keys for a catalog model (full name + commerce short forms).

    Soft jelly / MagSafe / glass titles often omit ``Galaxy`` and network tokens,
    e.g. ``SAMSUNG A04S SILICONE SOFT JELLY`` for model ``Samsung Galaxy A04s (A047)``.
    """
    if not model_name:
        return ()
    out: list[str] = []
    seen: set[str] = set()

    def add(value: str) -> None:
        v = re.sub(r"\s+", " ", (value or "").strip())
        if not v:
            return
        key = v.lower()
        if key in seen:
            return
        seen.add(key)
        out.append(v)

    name = model_name.strip()
    add(name)

    stripped = name
    prefixes: list[str] = []
    if brand:
        prefixes.append(brand)
    prefixes.extend(_BRAND_PREFIXES)

    changed = True
    while changed:
        changed = False
        for pfx in prefixes:
            if pfx and stripped.lower().startswith(f"{pfx.lower()} "):
                stripped = stripped[len(pfx) :].strip()
                add(stripped)
                if brand:
                    add(f"{brand} {stripped}")
                changed = True
                break

    m = re.match(r"^(.+?)\s*\(([^)]+)\)\s*$", stripped)
    if m:
        stripped = m.group(1).strip()
        code = m.group(2).strip()
        add(stripped)
        add(f"{brand} {stripped}".strip() if brand else stripped)
        for part in re.split(r"[,/]+", code):
            c = part.strip()
            if len(c) >= 3:
                add(c)

    # Drop Galaxy / Redmi / Poco leading tokens for short commerce titles.
    core = stripped
    for token in ("galaxy", "redmi", "poco"):
        if core.lower().startswith(f"{token} "):
            core = core[len(token) :].strip()
            add(core)

    brand_key = (brand or "").strip()
    if brand_key:
        add(f"{brand_key} {core}".strip())
        add(f"{brand_key} {stripped}".strip())

    # Soft Jelly / MagSafe titles often omit "Galaxy" and "5G".
    no_net = _strip_network(core)
    if no_net and no_net.lower() != core.lower():
        add(no_net)
        if brand_key:
            add(f"{brand_key} {no_net}".strip())
    stripped_no_net = _strip_network(stripped)
    if stripped_no_net and stripped_no_net.lower() != stripped.lower():
        add(stripped_no_net)
        if brand_key:
            add(f"{brand_key} {stripped_no_net}".strip())

    if brand_key.lower() == "samsung" or "galaxy" in name.lower():
        gcore = core if not core.lower().startswith("galaxy ") else core[7:].strip()
        add(f"Galaxy {gcore}")
        add(f"Samsung {gcore}")
        add(f"Samsung Galaxy {gcore}")
        g_no_net = _strip_network(gcore)
        if g_no_net:
            add(f"Galaxy {g_no_net}")
            add(f"Samsung {g_no_net}")
            add(f"Samsung Galaxy {g_no_net}")

    if brand_key.lower() in {"xiaomi", "redmi"} or re.search(r"\b(redmi|poco)\b", name, re.I):
        add(core)
        redmi_core = re.sub(r"^redmi\s+", "", core, flags=re.I).strip()
        poco_core = re.sub(r"^poco\s+", "", core, flags=re.I).strip()
        if re.search(r"\bredmi\b", name, re.I) or brand_key.lower() in {"xiaomi", "redmi"}:
            add(f"Redmi {_strip_network(redmi_core)}".strip())
        if re.search(r"\bpoco\b", name, re.I):
            add(f"Poco {_strip_network(poco_core)}".strip())

    if brand_key.lower() in {"apple", "iphone"} or re.match(r"^iphone\b", name, re.I):
        rest = re.sub(r"^iphone\s*", "", core, flags=re.I).strip()
        add(f"iPhone {rest}".strip())
        if rest:
            add(rest)

    fold = re.search(r"\bz\s*fold\s*(\d+)", name, re.I)
    if fold:
        n = fold.group(1)
        add(f"Zfold {n}")
        add(f"Z Fold {n}")
        add(f"Samsung Zfold {n}")
        add(f"Samsung Z Fold {n}")
    flip = re.search(r"\bz\s*flip\s*(\d+)", name, re.I)
    if flip:
        n = flip.group(1)
        add(f"Zflip {n}")
        add(f"Z Flip {n}")
        add(f"Samsung Zflip {n}")
        add(f"Samsung Z Flip {n}")

    for match in _HARDWARE_CODE_RE.finditer(name):
        token = match.group(1)
        if token and len(token) >= 4:
            add(token.upper())

    if brand and not name.lower().startswith(brand.lower()):
        add(f"{brand} {name}".strip())

    out.sort(key=len, reverse=True)
    return tuple(out)


def resolve_model_name(brand: Optional[str], model: Optional[str], model_wc_id: Optional[int]) -> Optional[str]:
    if model:
        return model.strip()
    if model_wc_id is not None:
        for m in MODELS:
            if m.get("wc_id") == model_wc_id and (not brand or m.get("brand") == brand):
                return m.get("name")
    return None


def _compact_alnum(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").lower())


def _alias_in_title(alias: str, title_l: str, title_c: str) -> bool:
    a_l = (alias or "").lower()
    if a_l and a_l in title_l:
        return True
    a_c = _compact_alnum(alias)
    return len(a_c) >= 5 and a_c in title_c


def title_matches_model(title: str, model_name: str, brand: str) -> bool:
    if not title or not model_name:
        return False
    if brand and title_conflicts_with_brand(title, brand):
        return False
    # Note-series titles must only match Note models (and vice versa).
    # Bare aliases like "17 Pro Max" otherwise pull NOTE covers onto iPhone pages.
    if title_has_note_line(title) != model_has_note_line(model_name):
        return False
    t = title.lower()
    t_compact = _compact_alnum(title)
    matched = [alias for alias in model_aliases(model_name, brand) if _alias_in_title(alias, t, t_compact)]
    if not matched:
        return False
    best = max(matched, key=len)
    best_l = best.lower()
    best_c = _compact_alnum(best)
    # Bare generation alone is not enough — require a brand-family token in the title
    # unless a longer branded alias also matched.
    non_bare = [a for a in matched if not is_bare_generation_alias(a)]
    if not non_bare and is_bare_generation_alias(best) and brand:
        if not _title_has_family_token(title, brand):
            return False
    # Avoid "iPhone 17 Pro" matching "iPhone 17 Pro Max", or "S24" matching "S24 Ultra".
    want_l = model_name.strip().lower()
    want_c = _compact_alnum(model_name)
    for other in _brand_model_names(brand):
        if other.strip().lower() == want_l:
            continue
        for alias in model_aliases(other, brand):
            if len(alias) > len(best) and _alias_in_title(alias, t, t_compact):
                return False
    # Seed list may omit siblings — still reject base when title has Pro/Ultra/etc.
    extender_re = re.compile(
        re.escape(best_l) + r"(?:\s|-)*(" + "|".join(re.escape(s) for s in _MODEL_EXTENDERS) + r")\b"
    )
    if extender_re.search(t):
        return False
    for extra in _MODEL_EXTENDERS:
        ext_c = _compact_alnum(extra)
        if ext_c and best_c + ext_c in t_compact and not want_c.endswith(ext_c):
            return False
    # Reject glued suffixes: "Redmi 13" must not match "Redmi 13C".
    idx = 0
    while True:
        pos = t.find(best_l, idx)
        if pos < 0:
            break
        end = pos + len(best_l)
        if end < len(t) and t[end].isalnum():
            return False
        idx = end
    # Compact-only tails (title used "Reno10" not "Reno 10"): allow 5G/4G, reject "13c".
    if best_l not in t and best_c and best_c in t_compact:
        rest = t_compact.split(best_c, 1)[-1]
        if rest and not rest.startswith(("5g", "4g", "lte")) and re.match(r"^[a-z]{1,3}\d*$", rest):
            return False
    return True


def product_matches_model(
    product: dict,
    brand: Optional[str],
    model_name: Optional[str],
    model_wc_id: Optional[int] = None,
) -> bool:
    title = product.get("title") or product.get("name") or ""
    if brand and title_conflicts_with_brand(title, brand):
        return False
    # Note vs non-Note is never compatible — even when a product was wrongly
    # placed in the Woo model category (or stamped with that model_wc_id).
    if model_name and title_has_note_line(title) != model_has_note_line(model_name):
        return False

    prod_wc = product.get("model_wc_id")
    try:
        prod_wc_int = int(prod_wc) if prod_wc is not None and prod_wc != "" else None
    except (TypeError, ValueError):
        prod_wc_int = None
    try:
        want_wc = int(model_wc_id) if model_wc_id is not None else None
    except (TypeError, ValueError):
        want_wc = None

    # Exact WC model category match is authoritative (PT taxonomy membership).
    # Do this before brand-token heuristics so iPad/Watch SKUs tagged "Ipad"
    # still appear under Apple model pages.
    if want_wc is not None and prod_wc_int == want_wc:
        return True
    # Tagged to a different model category → never show under this model.
    if want_wc is not None and prod_wc_int is not None and prod_wc_int != want_wc:
        return False

    prod_brand = product.get("brand") or ""
    if brand and prod_brand and not brands_compatible(brand, prod_brand):
        family = _family_for(brand)
        padded = f" {(title or '').lower()} "
        if not any(f" {w} " in padded for w in family):
            return False

    prod_model = (product.get("model") or "").strip()
    want_model = (model_name or "").strip()
    # Assigned to another known model name for this brand → exclude.
    if want_model and prod_model and prod_model.lower() != want_model.lower():
        brand_key = brand or product.get("brand") or ""
        for other in _brand_model_names(brand_key):
            if other.lower() == want_model.lower():
                continue
            if other.lower() == prod_model.lower():
                return False

    if brand and product.get("brand") != brand:
        if not model_name or not title_matches_model(
            product.get("title") or "", model_name, brand or product.get("brand") or ""
        ):
            return False
    if want_model and prod_model.lower() == want_model.lower():
        return True
    if not model_name:
        return False
    if title_matches_model(product.get("title") or "", model_name, brand or product.get("brand") or ""):
        return True
    return False


def filter_by_model(
    products: list[dict],
    brand: Optional[str],
    model: Optional[str],
    model_wc_id: Optional[int],
) -> list[dict]:
    model_name = resolve_model_name(brand, model, model_wc_id)
    if model_name is None and model_wc_id is None:
        return products
    return [p for p in products if product_matches_model(p, brand, model_name, model_wc_id)]
