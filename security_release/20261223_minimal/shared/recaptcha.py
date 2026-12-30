"""reCAPTCHA verification.

When RECAPTCHA_SECRET_KEY is unset, verification is skipped for local/dev.
When configured, tokens must be accepted by Google siteverify. A non-empty
token alone is never enough.
"""
from __future__ import annotations

import logging
import os
from typing import Any, Optional

from fastapi import HTTPException, Request

logger = logging.getLogger(__name__)

SITEVERIFY_URL = "https://www.google.com/recaptcha/api/siteverify"


def enabled() -> bool:
    return bool((os.environ.get("RECAPTCHA_SECRET_KEY") or "").strip())


def site_key_public() -> str:
    return (os.environ.get("RECAPTCHA_SITE_KEY") or "").strip()


def required() -> bool:
    """True when CAPTCHA must be configured (production or explicit require).

    Local/dev bypass remains available when RECAPTCHA_REQUIRED is unset/false and
    ENVIRONMENT is not production. Never treat an empty secret as “enabled”.
    """
    flag = (os.environ.get("RECAPTCHA_REQUIRED") or "").strip().lower()
    if flag in {"1", "true", "yes", "on"}:
        return True
    if flag in {"0", "false", "no", "off"}:
        return False
    env = (os.environ.get("ENVIRONMENT") or os.environ.get("ENV") or "development").strip().lower()
    return env in {"production", "prod"}


def _min_score() -> float:
    raw = (os.environ.get("RECAPTCHA_MIN_SCORE") or "0.5").strip()
    try:
        return min(1.0, max(0.0, float(raw)))
    except ValueError:
        return 0.5


def _post_siteverify(secret: str, token: str, remoteip: str) -> dict[str, Any]:
    import requests

    resp = requests.post(
        SITEVERIFY_URL,
        data={"secret": secret, "response": token, "remoteip": remoteip},
        timeout=8,
    )
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, dict):
        raise ValueError("invalid siteverify payload")
    return data


async def verify_recaptcha(
    token: Optional[str],
    request: Request,
    *,
    action: str = "",
) -> None:
    if not enabled():
        if required():
            logger.error("security_event=recaptcha_required_but_unconfigured")
            raise HTTPException(status_code=503, detail="Captcha is not configured")
        return
    presented = (token or "").strip()
    if not presented:
        raise HTTPException(status_code=400, detail="Captcha required")
    secret = (os.environ.get("RECAPTCHA_SECRET_KEY") or "").strip()
    remoteip = ""
    try:
        from security_hardening import client_ip

        remoteip = client_ip(request)
    except Exception:
        remoteip = ""

    try:
        payload = _post_siteverify(secret, presented, remoteip)
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("recaptcha siteverify failed: %s", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Captcha verification unavailable") from exc

    if payload.get("success") is not True:
        raise HTTPException(status_code=400, detail="Captcha verification failed")

    expected_action = (action or "").strip()
    got_action = str(payload.get("action") or "").strip()
    if expected_action and got_action and got_action != expected_action:
        raise HTTPException(status_code=400, detail="Captcha verification failed")

    if "score" in payload:
        try:
            score = float(payload.get("score"))
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Captcha verification failed")
        if score < _min_score():
            raise HTTPException(status_code=400, detail="Captcha verification failed")
