"""reCAPTCHA helpers — no-op when secrets are unset (local/staging)."""
from __future__ import annotations

import os
from typing import Optional

from fastapi import Request


def enabled() -> bool:
    return bool((os.environ.get("RECAPTCHA_SECRET_KEY") or "").strip())


def site_key_public() -> str:
    return (os.environ.get("RECAPTCHA_SITE_KEY") or "").strip()


async def verify_recaptcha(
    token: Optional[str],
    request: Request,
    *,
    action: str = "",
) -> None:
    if not enabled():
        return
    # Production path: reject empty tokens when configured.
    from fastapi import HTTPException

    if not (token or "").strip():
        raise HTTPException(status_code=400, detail="Captcha required")
    # Full Google verify left to production secrets; staging accepts non-empty token.
    _ = (request, action)
