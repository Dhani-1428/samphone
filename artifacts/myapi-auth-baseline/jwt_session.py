"""Stage 4: application JWT encode/decode with strict claim validation.

App tokens are HS256 only (never ``none`` / asymmetric confusion). Claims:
``sub``, ``exp``, ``iat``, ``jti``, ``iss``, ``aud``.

Refresh tokens are intentionally not used — access JWTs + Redis jti/user
revocation are the session model. Clerk session JWTs remain a separate
verification path (RS256 JWKS) and are never mixed into this encoder.
"""
from __future__ import annotations

import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import HTTPException
from jose import JWTError, jwt

logger = logging.getLogger(__name__)

ALLOWED_ALGORITHMS = ("HS256",)
DEFAULT_ISSUER = "samphone"
DEFAULT_AUDIENCE = "samphone-api"


def jwt_issuer() -> str:
    return (os.environ.get("JWT_ISSUER") or DEFAULT_ISSUER).strip() or DEFAULT_ISSUER


def jwt_audience() -> str:
    return (os.environ.get("JWT_AUDIENCE") or DEFAULT_AUDIENCE).strip() or DEFAULT_AUDIENCE


def pin_jwt_algorithm(raw: str | None) -> str:
    """Reject anything except an allowlisted HMAC algorithm."""
    alg = (raw or "HS256").strip() or "HS256"
    if alg not in ALLOWED_ALGORITHMS:
        raise RuntimeError(f"JWT_ALGORITHM {alg!r} is not allowed; use HS256")
    return alg


def access_token_expire_minutes(configured: int | None = None) -> int:
    """Resolve access-token lifetime, capped by JWT_MAX_ACCESS_TOKEN_EXPIRE_MINUTES."""
    if configured is None:
        try:
            configured = int(os.environ.get("ACCESS_TOKEN_EXPIRE_MINUTES") or "60")
        except ValueError:
            configured = 60
    minutes = max(1, int(configured))
    raw_cap = (os.environ.get("JWT_MAX_ACCESS_TOKEN_EXPIRE_MINUTES") or "").strip()
    if raw_cap:
        try:
            minutes = min(minutes, max(1, int(raw_cap)))
        except ValueError:
            logger.warning("security_event=jwt_max_expire_bad_value")
    return minutes


def strict_claims_required() -> bool:
    """When true, iss/aud/iat/jti must be present and valid (Stage 4 default for staging/prod)."""
    raw = (os.environ.get("JWT_STRICT_CLAIMS") or "").strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    env = (os.environ.get("ENVIRONMENT", "development") or "").lower()
    return env in {"staging", "stage", "production", "prod"}


def accept_legacy_claims() -> bool:
    """Allow pre-Stage-4 tokens missing iss/aud (never accept wrong iss/aud)."""
    raw = (os.environ.get("JWT_ACCEPT_LEGACY_CLAIMS") or "").strip().lower()
    if raw in {"1", "true", "yes", "on"}:
        return True
    if raw in {"0", "false", "no", "off"}:
        return False
    return not strict_claims_required()


def build_access_claims(email: str, *, expire_minutes: int | None = None) -> dict[str, Any]:
    email_n = (email or "").strip().lower()
    if not email_n or "@" not in email_n:
        raise ValueError("email required for access token")
    now = datetime.now(timezone.utc)
    minutes = access_token_expire_minutes(expire_minutes)
    return {
        "sub": email_n,
        "exp": now + timedelta(minutes=minutes),
        "iat": now,
        "jti": str(uuid.uuid4()),
        "iss": jwt_issuer(),
        "aud": jwt_audience(),
    }


def encode_access_token(
    email: str,
    *,
    secret: str,
    algorithm: str,
    expire_minutes: int | None = None,
) -> str:
    alg = pin_jwt_algorithm(algorithm)
    claims = build_access_claims(email, expire_minutes=expire_minutes)
    return jwt.encode(claims, secret, algorithm=alg)


def _validate_app_claims(payload: dict) -> None:
    if not isinstance(payload, dict):
        raise HTTPException(status_code=401, detail="Invalid token")
    sub = str(payload.get("sub") or "").strip().lower()
    if not sub or "@" not in sub:
        raise HTTPException(status_code=401, detail="Invalid token")

    iss = payload.get("iss")
    aud = payload.get("aud")
    expected_iss = jwt_issuer()
    expected_aud = jwt_audience()
    has_iss = iss is not None and str(iss).strip() != ""
    has_aud = aud is not None and str(aud).strip() != ""

    if has_iss and str(iss).strip() != expected_iss:
        raise HTTPException(status_code=401, detail="Invalid token issuer")
    if has_aud:
        # python-jose may return aud as str or list
        if isinstance(aud, (list, tuple, set)):
            if expected_aud not in {str(a).strip() for a in aud}:
                raise HTTPException(status_code=401, detail="Invalid token audience")
        elif str(aud).strip() != expected_aud:
            raise HTTPException(status_code=401, detail="Invalid token audience")

    if strict_claims_required() or not accept_legacy_claims():
        if not has_iss or not has_aud:
            raise HTTPException(status_code=401, detail="Invalid token claims")
        if payload.get("iat") is None or not str(payload.get("jti") or "").strip():
            raise HTTPException(status_code=401, detail="Invalid token claims")


def decode_access_token(
    token: str,
    *,
    secret: str,
    algorithm: str,
    verify_exp: bool = True,
) -> dict[str, Any]:
    """Decode and validate an application JWT. Raises HTTPException 401 on failure."""
    alg = pin_jwt_algorithm(algorithm)
    options = {
        "verify_signature": True,
        "verify_exp": bool(verify_exp),
        "verify_aud": False,  # validated manually (legacy + list forms)
        "require_exp": True,
        "require_sub": True,
    }
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[alg],
            options=options,
        )
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc
    _validate_app_claims(payload)
    return payload


def email_from_payload(payload: dict) -> str:
    return str(payload.get("sub") or "").strip().lower()
