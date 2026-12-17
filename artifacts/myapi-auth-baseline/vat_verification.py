"""Stage 3: VAT / NIF validation + VIES lookup (staging / local).

Layers (do not conflate):
1. Format + checksum — syntactic validity only.
2. VIES — EU registry lookup when available; timeouts → unavailable (not proof of validity).
3. Admin approval — wholesale pricing still requires wholesaleStatus=approved.

A format-valid NIF/VAT does NOT grant wholesale access by itself.
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

logger = logging.getLogger(__name__)

# EU member states that participate in VIES (ISO 3166-1 alpha-2 as used by VIES).
EU_VIES_COUNTRIES = frozenset(
    {
        "AT",
        "BE",
        "BG",
        "CY",
        "CZ",
        "DE",
        "DK",
        "EE",
        "EL",  # Greece in VIES
        "ES",
        "FI",
        "FR",
        "HR",
        "HU",
        "IE",
        "IT",
        "LT",
        "LU",
        "LV",
        "MT",
        "NL",
        "PL",
        "PT",
        "RO",
        "SE",
        "SI",
        "SK",
        "XI",  # Northern Ireland
    }
)

STATUS_UNVERIFIED = "unverified"
STATUS_FORMAT_INVALID = "format_invalid"
STATUS_FORMAT_VALID = "format_valid"
STATUS_VIES_VALID = "vies_valid"
STATUS_VIES_INVALID = "vies_invalid"
STATUS_VIES_UNAVAILABLE = "vies_unavailable"
STATUS_DUPLICATE = "duplicate_detected"
STATUS_MANUAL_REVIEW = "manual_review"

# Statuses that block automatic wholesale approval (admin may override with flag).
BLOCK_AUTO_APPROVE = frozenset(
    {
        STATUS_FORMAT_INVALID,
        STATUS_VIES_INVALID,
        STATUS_UNVERIFIED,
        "",
    }
)

_VIES_URL = "https://ec.europa.eu/taxation_customs/vies/services/checkVatService"
_MEM_LOCK = threading.Lock()
_AUDIT_MEM: list[dict[str, Any]] = []
_TEST_VIES_RESPONSES: dict[str, dict[str, Any]] = {}
_VAT_CLAIM_LOCKS: dict[str, float] = {}
_VAT_CLAIM_TTL_SEC = 20


def vat_values_equal(a: str, b: str) -> bool:
    """True when two VAT inputs normalize to the same country+number."""
    return normalize_vat(a) == normalize_vat(b) and bool(normalize_vat(a))


def acquire_vat_claim_lock(vat_normalized: str) -> None:
    """Serialize concurrent registrations/profile updates claiming the same VAT."""
    from fastapi import HTTPException

    key = normalize_vat(vat_normalized)
    if not key:
        return
    now = time.monotonic()
    blocked = False
    with _MEM_LOCK:
        stale = [k for k, ts in _VAT_CLAIM_LOCKS.items() if now - ts > _VAT_CLAIM_TTL_SEC]
        for k in stale:
            _VAT_CLAIM_LOCKS.pop(k, None)
        if key in _VAT_CLAIM_LOCKS:
            blocked = True
        else:
            _VAT_CLAIM_LOCKS[key] = now
    if blocked:
        # Log outside the lock — log_vat_event also takes _MEM_LOCK (avoid deadlock).
        log_vat_event(
            vat_normalized=key,
            event_type="concurrent_claim_blocked",
            status=STATUS_DUPLICATE,
            detail="vat_claim_lock_busy",
            source="lock",
        )
        raise HTTPException(
            status_code=409,
            detail="VAT number is being registered by another request. Try again shortly.",
        )
    # Best-effort Redis lock (shared across workers).
    try:
        import redis_cache

        client = redis_cache.sync_client()
        if client is not None:
            prefix = (os.environ.get("VAT_CLAIM_REDIS_PREFIX") or "samphone:vatclaim:").strip()
            if not prefix.endswith(":"):
                prefix += ":"
            created = client.set(f"{prefix}{key}", "1", nx=True, ex=_VAT_CLAIM_TTL_SEC)
            if not created:
                with _MEM_LOCK:
                    _VAT_CLAIM_LOCKS.pop(key, None)
                log_vat_event(
                    vat_normalized=key,
                    event_type="concurrent_claim_blocked",
                    status=STATUS_DUPLICATE,
                    detail="vat_claim_redis_busy",
                    source="lock",
                )
                raise HTTPException(
                    status_code=409,
                    detail="VAT number is being registered by another request. Try again shortly.",
                )
    except HTTPException:
        raise
    except Exception:
        pass


def release_vat_claim_lock(vat_normalized: str) -> None:
    key = normalize_vat(vat_normalized)
    if not key:
        return
    with _MEM_LOCK:
        _VAT_CLAIM_LOCKS.pop(key, None)
    try:
        import redis_cache

        client = redis_cache.sync_client()
        if client is not None:
            prefix = (os.environ.get("VAT_CLAIM_REDIS_PREFIX") or "samphone:vatclaim:").strip()
            if not prefix.endswith(":"):
                prefix += ":"
            client.delete(f"{prefix}{key}")
    except Exception:
        pass


def wholesale_must_repend_on_vat_change(user: dict, new_vat_raw: str) -> bool:
    """Approved/suspended dealers changing VAT must lose wholesale until re-approved."""
    prev = str(user.get("vatNumber") or user.get("vat_number") or "")
    if vat_values_equal(prev, new_vat_raw):
        return False
    status = str(user.get("wholesaleStatus") or user.get("wholesale_status") or "").strip().lower()
    if status in {"approved", "suspended"}:
        return True
    if bool(user.get("isWholesale") or user.get("is_wholesale")) and status != "rejected":
        return True
    return False


def demote_wholesale_for_vat_change() -> dict[str, Any]:
    """Fields to clear dealer pricing after a verified VAT identity change."""
    return {
        "isWholesale": False,
        "wholesaleStatus": "pending",
        "approvedAt": None,
        "approvedBy": None,
    }


def audit_admin_vat_override(
    *,
    admin_id: str,
    user_id: str,
    vat_normalized: str,
    previous_status: str,
) -> dict[str, Any]:
    return log_vat_event(
        user_id=user_id,
        vat_normalized=vat_normalized,
        event_type="admin_override_approve",
        status=STATUS_MANUAL_REVIEW,
        detail=f"admin={admin_id[:36]} prev={previous_status[:40]}",
        source="admin_override",
    )


def feature_enabled() -> bool:
    raw = (os.environ.get("VAT_VERIFICATION_ENABLED", "1") or "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def vies_enabled() -> bool:
    if not feature_enabled():
        return False
    raw = (os.environ.get("VAT_VIES_ENABLED", "1") or "1").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def vies_timeout_sec() -> float:
    try:
        return max(1.0, float(os.environ.get("VAT_VIES_TIMEOUT_SEC", "8") or "8"))
    except (TypeError, ValueError):
        return 8.0


def require_vies_for_approve() -> bool:
    """When true, admin approve refuses vies_invalid / format_invalid unless override."""
    raw = (os.environ.get("VAT_REQUIRE_VIES_FOR_APPROVE", "0") or "0").strip().lower()
    # Default soft: format_valid or vies_* is enough; format_invalid always blocks.
    return raw in {"1", "true", "yes", "on"}


def clear_test_state() -> None:
    with _MEM_LOCK:
        _AUDIT_MEM.clear()
        _TEST_VIES_RESPONSES.clear()
        _VAT_CLAIM_LOCKS.clear()


def set_test_vies_response(vat_normalized: str, payload: dict[str, Any]) -> None:
    """Staging/unit tests only — inject VIES results without network."""
    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    if env in {"production", "prod"}:
        return
    with _MEM_LOCK:
        _TEST_VIES_RESPONSES[normalize_vat(vat_normalized)] = dict(payload)


@dataclass
class VatParseResult:
    raw: str
    normalized: str
    country: str
    number: str
    format_valid: bool
    checksum_valid: bool
    format_error: str = ""
    is_eu: bool = False


@dataclass
class ViesResult:
    available: bool
    valid: Optional[bool] = None
    name: str = ""
    address: str = ""
    error: str = ""
    latency_ms: int = 0


@dataclass
class VatVerificationResult:
    status: str
    parse: VatParseResult
    vies: Optional[ViesResult] = None
    duplicate_user_ids: list[str] = field(default_factory=list)
    message: str = ""
    checked_at: str = ""

    def to_public(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "vatNormalized": self.parse.normalized,
            "country": self.parse.country,
            "formatValid": self.parse.format_valid and self.parse.checksum_valid,
            "checksumValid": self.parse.checksum_valid,
            "formatError": self.parse.format_error or None,
            "viesAvailable": None if not self.vies else self.vies.available,
            "viesValid": None if not self.vies else self.vies.valid,
            "viesName": (self.vies.name if self.vies else "") or None,
            "duplicateUserIds": list(self.duplicate_user_ids),
            "message": self.message,
            "checkedAt": self.checked_at,
            # Explicit product rule for callers / UI.
            "grantsWholesale": False,
        }


def normalize_vat(raw: str) -> str:
    s = re.sub(r"[\s.\-_/]", "", (raw or "").strip().upper())
    # Greece often sent as GR — VIES expects EL.
    if s.startswith("GR") and len(s) > 2:
        s = "EL" + s[2:]
    return s


def split_country_number(normalized: str) -> tuple[str, str]:
    n = normalize_vat(normalized)
    if len(n) >= 4 and n[:2].isalpha():
        return n[:2], n[2:]
    # Bare Portuguese NIF (9 digits) — treat as PT.
    if n.isdigit() and len(n) == 9:
        return "PT", n
    return "", n


def _mod11_pt(digits: str) -> bool:
    if len(digits) != 9 or not digits.isdigit():
        return False
    weights = (9, 8, 7, 6, 5, 4, 3, 2)
    total = sum(int(digits[i]) * weights[i] for i in range(8))
    rem = total % 11
    check = 0 if rem < 2 else 11 - rem
    return check == int(digits[8])


def _pt_nif_valid(number: str) -> tuple[bool, str]:
    if not number.isdigit() or len(number) != 9:
        return False, "Portuguese NIF must be 9 digits"
    if number[0] not in "1235689":
        return False, "Portuguese NIF has an invalid first digit"
    if not _mod11_pt(number):
        return False, "Portuguese NIF checksum failed"
    return True, ""


def _es_cif_nif(number: str) -> tuple[bool, str]:
    # ES: 9 chars — letter+7digits+check or 8digits+letter (simplified NIF/NIE/CIF).
    n = number.upper()
    if re.fullmatch(r"[0-9]{8}[A-Z]", n):
        letters = "TRWAGMYFPDXBNJZSQVHLCKE"
        return letters[int(n[:8]) % 23] == n[8], "Spanish NIF checksum failed" if letters[int(n[:8]) % 23] != n[8] else ""
    if re.fullmatch(r"[XYZ][0-9]{7}[A-Z]", n):
        map_xyz = {"X": "0", "Y": "1", "Z": "2"}
        body = map_xyz[n[0]] + n[1:8]
        letters = "TRWAGMYFPDXBNJZSQVHLCKE"
        ok = letters[int(body) % 23] == n[8]
        return ok, "" if ok else "Spanish NIE checksum failed"
    if re.fullmatch(r"[ABCDEFGHJKLMNPQRSUVW][0-9]{7}[0-9A-J]", n):
        return True, ""  # CIF variants — format only (full CIF check is complex)
    return False, "Spanish VAT/NIF format invalid"


def _fr_tva(number: str) -> tuple[bool, str]:
    n = number.upper()
    if not re.fullmatch(r"[0-9A-Z]{2}[0-9]{9}", n):
        return False, "French VAT format invalid"
    # Optional key check when first two are digits.
    if n[:2].isdigit() and n[2:].isdigit():
        siren = int(n[2:11])
        key = (12 + 3 * (siren % 97)) % 97
        ok = int(n[:2]) == key
        return ok, "" if ok else "French VAT checksum failed"
    return True, ""


def _de_ust(number: str) -> tuple[bool, str]:
    if re.fullmatch(r"[0-9]{9}", number):
        return True, ""
    return False, "German VAT must be 9 digits"


def _it_iva(number: str) -> tuple[bool, str]:
    if not re.fullmatch(r"[0-9]{11}", number):
        return False, "Italian VAT must be 11 digits"
    # Luhn-like Italian IVA check
    s = 0
    for i, ch in enumerate(number[:10]):
        d = int(ch)
        if i % 2 == 0:
            s += d
        else:
            d2 = d * 2
            s += d2 if d2 < 10 else d2 - 9
    check = (10 - (s % 10)) % 10
    ok = check == int(number[10])
    return ok, "" if ok else "Italian VAT checksum failed"


def _nl_btw(number: str) -> tuple[bool, str]:
    n = number.upper()
    if not re.fullmatch(r"[0-9]{9}B[0-9]{2}", n):
        return False, "Dutch VAT format invalid"
    return True, ""


def _be_btw(number: str) -> tuple[bool, str]:
    n = number
    if n.startswith("0") and len(n) == 10 and n.isdigit():
        body, check = int(n[:8]), int(n[8:])
        ok = (97 - (body % 97)) == check
        return ok, "" if ok else "Belgian VAT checksum failed"
    if len(n) == 9 and n.isdigit():
        return _be_btw("0" + n)
    return False, "Belgian VAT format invalid"


def _ie_vat(number: str) -> tuple[bool, str]:
    if re.fullmatch(r"[0-9]{7}[A-Z]{1,2}", number.upper()) or re.fullmatch(
        r"[0-9][A-Z*][0-9]{5}[A-Z]", number.upper()
    ):
        return True, ""
    return False, "Irish VAT format invalid"


def _generic_eu(number: str, min_len: int = 5, max_len: int = 12) -> tuple[bool, str]:
    if not number or not re.fullmatch(r"[0-9A-Z]+", number):
        return False, "VAT number has invalid characters"
    if not (min_len <= len(number) <= max_len):
        return False, f"VAT number length must be {min_len}–{max_len}"
    return True, ""


_COUNTRY_VALIDATORS = {
    "PT": _pt_nif_valid,
    "ES": _es_cif_nif,
    "FR": _fr_tva,
    "DE": _de_ust,
    "IT": _it_iva,
    "NL": _nl_btw,
    "BE": _be_btw,
    "IE": _ie_vat,
    "EL": lambda n: _generic_eu(n, 9, 9),
    "GR": lambda n: _generic_eu(n, 9, 9),
    "LU": lambda n: (_generic_eu(n, 8, 8) if n.isdigit() else (False, "Luxembourg VAT invalid")),
    "AT": lambda n: (True, "") if re.fullmatch(r"U[0-9]{8}", n.upper()) else (False, "Austrian VAT format invalid"),
    "PL": lambda n: _generic_eu(n, 10, 10) if n.isdigit() else (False, "Polish VAT must be 10 digits"),
    "RO": lambda n: _generic_eu(n, 2, 10) if n.isdigit() else (False, "Romanian VAT invalid"),
    "CZ": lambda n: _generic_eu(n, 8, 10),
    "SK": lambda n: _generic_eu(n, 10, 10) if n.isdigit() else (False, "Slovak VAT invalid"),
    "HU": lambda n: _generic_eu(n, 8, 8) if n.isdigit() else (False, "Hungarian VAT invalid"),
    "SE": lambda n: (True, "") if re.fullmatch(r"[0-9]{12}", n) else (False, "Swedish VAT format invalid"),
    "DK": lambda n: _generic_eu(n, 8, 8) if n.isdigit() else (False, "Danish VAT invalid"),
    "FI": lambda n: _generic_eu(n, 8, 8) if n.isdigit() else (False, "Finnish VAT invalid"),
    "HR": lambda n: _generic_eu(n, 11, 11) if n.isdigit() else (False, "Croatian VAT invalid"),
}


def parse_and_validate_format(raw: str) -> VatParseResult:
    normalized = normalize_vat(raw)
    country, number = split_country_number(normalized)
    if not country or not number:
        return VatParseResult(
            raw=raw or "",
            normalized=normalized,
            country=country,
            number=number,
            format_valid=False,
            checksum_valid=False,
            format_error="VAT number must include a country code (e.g. PT123456789)",
            is_eu=False,
        )
    # Normalize GR → EL for storage consistency
    if country == "GR":
        country = "EL"
        normalized = "EL" + number
    is_eu = country in EU_VIES_COUNTRIES
    validator = _COUNTRY_VALIDATORS.get(country)
    if validator:
        ok, err = validator(number)
        return VatParseResult(
            raw=raw or "",
            normalized=f"{country}{number}",
            country=country,
            number=number,
            format_valid=ok,
            checksum_valid=ok,
            format_error=err,
            is_eu=is_eu,
        )
    if is_eu:
        ok, err = _generic_eu(number)
        return VatParseResult(
            raw=raw or "",
            normalized=f"{country}{number}",
            country=country,
            number=number,
            format_valid=ok,
            checksum_valid=ok,
            format_error=err,
            is_eu=True,
        )
    return VatParseResult(
        raw=raw or "",
        normalized=f"{country}{number}",
        country=country,
        number=number,
        format_valid=False,
        checksum_valid=False,
        format_error=f"Country {country} is outside EU VIES validation scope",
        is_eu=False,
    )


def _vies_soap_envelope(country: str, number: str) -> bytes:
    # checkVat uses countryCode + vatNumber (without country prefix).
    body = f"""<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:urn="urn:ec.europa.eu:taxud:vies:services:checkVat:types">
  <soapenv:Header/>
  <soapenv:Body>
    <urn:checkVat>
      <urn:countryCode>{country}</urn:countryCode>
      <urn:vatNumber>{number}</urn:vatNumber>
    </urn:checkVat>
  </soapenv:Body>
</soapenv:Envelope>"""
    return body.encode("utf-8")


def _parse_vies_xml(xml_text: str) -> ViesResult:
    if not (xml_text or "").strip():
        return ViesResult(available=False, error="vies_empty_body")
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        return ViesResult(available=False, error=f"vies_xml_parse:{type(exc).__name__}")

    def find_text(*names: str) -> str:
        for el in root.iter():
            local = el.tag.split("}")[-1] if "}" in el.tag else el.tag
            if local in names and (el.text is not None):
                return (el.text or "").strip()
        return ""

    fault = find_text("faultstring", "FaultString", "faultcode")
    # SOAP faults / MS_UNAVAILABLE style errors must never look like a positive match.
    if fault and not find_text("valid"):
        return ViesResult(available=False, error=fault[:180] or "vies_fault")

    valid_raw = find_text("valid").lower()
    if valid_raw in {"true", "1", "yes"}:
        return ViesResult(
            available=True,
            valid=True,
            name=find_text("name"),
            address=find_text("address"),
        )
    if valid_raw in {"false", "0", "no"}:
        return ViesResult(
            available=True,
            valid=False,
            name=find_text("name"),
            address=find_text("address"),
        )
    if fault:
        return ViesResult(available=False, error=fault[:180])
    return ViesResult(available=False, error="vies_unexpected_response")


def check_vies(country: str, number: str, *, normalized: str = "") -> ViesResult:
    """Call EU VIES checkVat. Never raises — timeouts/errors → unavailable."""
    key = normalize_vat(normalized or f"{country}{number}")
    with _MEM_LOCK:
        injected = _TEST_VIES_RESPONSES.get(key)
    if injected is not None:
        return ViesResult(
            available=bool(injected.get("available", True)),
            valid=injected.get("valid"),
            name=str(injected.get("name") or ""),
            address=str(injected.get("address") or ""),
            error=str(injected.get("error") or ""),
            latency_ms=int(injected.get("latency_ms") or 0),
        )

    if not vies_enabled():
        return ViesResult(available=False, error="vies_disabled")

    cc = "EL" if country == "GR" else country
    if cc not in EU_VIES_COUNTRIES:
        return ViesResult(available=False, error="country_not_in_vies")

    started = time.monotonic()
    req = urllib.request.Request(
        _VIES_URL,
        data=_vies_soap_envelope(cc, number),
        headers={
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": "",
            "User-Agent": "samphone-vat-verification/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=vies_timeout_sec()) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        result = _parse_vies_xml(raw)
        result.latency_ms = int((time.monotonic() - started) * 1000)
        return result
    except urllib.error.HTTPError as exc:
        return ViesResult(
            available=False,
            error=f"vies_http_{exc.code}",
            latency_ms=int((time.monotonic() - started) * 1000),
        )
    except Exception as exc:  # timeout, DNS, etc.
        return ViesResult(
            available=False,
            error=f"vies_{type(exc).__name__}",
            latency_ms=int((time.monotonic() - started) * 1000),
        )


def log_vat_event(
    *,
    user_id: str = "",
    vat_normalized: str = "",
    event_type: str,
    status: str,
    detail: str = "",
    source: str = "system",
) -> dict[str, Any]:
    row = {
        "user_id": user_id or None,
        "vat_normalized": normalize_vat(vat_normalized) or None,
        "event_type": event_type,
        "status": status,
        "detail": (detail or "")[:250],
        "source": source,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    # Never log full secrets; VAT numbers are business identifiers — keep normalized only.
    logger.warning(
        "security_event=vat_verification event=%s status=%s country=%s source=%s",
        event_type,
        status,
        (row["vat_normalized"] or "")[:2],
        source,
    )
    with _MEM_LOCK:
        _AUDIT_MEM.append(row)
        if len(_AUDIT_MEM) > 500:
            del _AUDIT_MEM[:-500]
    return row


def peek_audit_events() -> list[dict[str, Any]]:
    with _MEM_LOCK:
        return [dict(x) for x in _AUDIT_MEM]


def verify_vat(
    raw: str,
    *,
    user_id: str = "",
    duplicate_user_ids: Optional[list[str]] = None,
    call_vies: bool = True,
    source: str = "api",
) -> VatVerificationResult:
    """Run format/checksum (+ optional VIES). Never grants wholesale."""
    checked_at = datetime.now(timezone.utc).isoformat()
    if not feature_enabled():
        parse = parse_and_validate_format(raw)
        return VatVerificationResult(
            status=STATUS_UNVERIFIED,
            parse=parse,
            message="VAT verification disabled",
            checked_at=checked_at,
        )

    parse = parse_and_validate_format(raw)
    dups = [str(x) for x in (duplicate_user_ids or []) if str(x).strip()]

    if not parse.format_valid or not parse.checksum_valid:
        result = VatVerificationResult(
            status=STATUS_FORMAT_INVALID,
            parse=parse,
            duplicate_user_ids=dups,
            message=parse.format_error or "Invalid VAT/NIF format",
            checked_at=checked_at,
        )
        log_vat_event(
            user_id=user_id,
            vat_normalized=parse.normalized,
            event_type="format_check",
            status=result.status,
            detail=result.message,
            source=source,
        )
        return result

    vies: Optional[ViesResult] = None
    status = STATUS_FORMAT_VALID
    message = "Format and checksum valid — not proof of active VAT registration"

    if call_vies and parse.is_eu:
        vies = check_vies(parse.country, parse.number, normalized=parse.normalized)
        if not vies.available:
            status = STATUS_VIES_UNAVAILABLE
            message = (
                "VIES unavailable or timed out; format is valid. "
                "Manual review may be required before wholesale approval."
            )
        elif vies.valid is True:
            status = STATUS_VIES_VALID
            message = "VIES reports the VAT number as registered"
        elif vies.valid is False:
            status = STATUS_VIES_INVALID
            message = "VIES reports the VAT number as not registered"
        log_vat_event(
            user_id=user_id,
            vat_normalized=parse.normalized,
            event_type="vies_check",
            status=status,
            detail=vies.error or message,
            source=source,
        )
    else:
        log_vat_event(
            user_id=user_id,
            vat_normalized=parse.normalized,
            event_type="format_check",
            status=status,
            detail=message,
            source=source,
        )

    if dups:
        # Duplicate does not invalidate VIES; escalate to manual review for ops.
        if status in {STATUS_FORMAT_VALID, STATUS_VIES_VALID, STATUS_VIES_UNAVAILABLE}:
            status = STATUS_DUPLICATE if status != STATUS_VIES_VALID else STATUS_MANUAL_REVIEW
            message = "Duplicate VAT detected on another account — manual review required"
        log_vat_event(
            user_id=user_id,
            vat_normalized=parse.normalized,
            event_type="duplicate_check",
            status=status,
            detail=f"duplicates={len(dups)}",
            source=source,
        )

    return VatVerificationResult(
        status=status,
        parse=parse,
        vies=vies,
        duplicate_user_ids=dups,
        message=message,
        checked_at=checked_at,
    )


def user_fields_from_result(result: VatVerificationResult) -> dict[str, Any]:
    vies_name = result.vies.name if result.vies else ""
    vies_address = result.vies.address if result.vies else ""
    return {
        "vatNumber": result.parse.normalized or result.parse.raw,
        "vatNormalized": result.parse.normalized,
        "vat_normalized": result.parse.normalized,
        "vatVerificationStatus": result.status,
        "vat_verification_status": result.status,
        "vatVerifiedAt": result.checked_at,
        "vat_verified_at": result.checked_at,
        "vatViesName": vies_name,
        "vat_vies_name": vies_name,
        "vatViesAddress": vies_address,
        "vat_vies_address": vies_address,
    }


def can_admin_approve_wholesale(user: dict, *, allow_override: bool = False) -> tuple[bool, str]:
    """Wholesale approval still requires admin action; this only blocks unsafe VAT states."""
    if not feature_enabled():
        return True, ""
    if allow_override:
        return True, "override"
    status = str(
        user.get("vatVerificationStatus") or user.get("vat_verification_status") or ""
    ).strip().lower()
    vat = str(user.get("vatNumber") or user.get("vat_number") or "").strip()
    if not vat:
        return False, "Business account is missing a VAT/NIF number"
    if status == STATUS_FORMAT_INVALID:
        return False, "VAT/NIF format is invalid — fix before approval"
    if status == STATUS_VIES_INVALID:
        return False, "VIES reports this VAT as not registered — refuse or override"
    if require_vies_for_approve() and status in {
        STATUS_FORMAT_VALID,
        STATUS_VIES_UNAVAILABLE,
        STATUS_UNVERIFIED,
        "",
    }:
        return False, "VIES confirmation required before approval (or pass override)"
    if status in {STATUS_DUPLICATE, STATUS_MANUAL_REVIEW}:
        return False, "Duplicate VAT / manual review required — use override after review"
    # format_valid, vies_valid, vies_unavailable (soft) may proceed to admin approve
    return True, ""


def is_vat_strong_enough_for_pending(result: VatVerificationResult) -> bool:
    """Whether a B2B application may enter the pending wholesale queue."""
    return result.status not in {STATUS_FORMAT_INVALID, STATUS_VIES_INVALID}
