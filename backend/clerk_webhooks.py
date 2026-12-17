"""Clerk (Svix) webhook verification and lifecycle handlers.

Endpoint: POST /api/webhooks/clerk (samphone.eu /cloud-api).

Verifies Svix signatures without the optional ``svix`` package so staging can
fail closed on unsigned traffic. Applies session revocation and account lockout
hooks that Stage 4 session security already enforces on mint paths.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import time
from typing import Any, Awaitable, Callable, Optional

logger = logging.getLogger(__name__)

ElevateAdminFn = Callable[[dict], dict]


def webhook_secret() -> str:
    return (os.environ.get("CLERK_WEBHOOK_SIGNING_SECRET") or "").strip()


def _decode_whsec(secret: str) -> bytes:
    raw = (secret or "").strip()
    if raw.startswith("whsec_"):
        raw = raw[len("whsec_") :]
    try:
        return base64.b64decode(raw)
    except Exception as exc:
        raise ValueError("Invalid CLERK_WEBHOOK_SIGNING_SECRET") from exc


def verify_clerk_webhook(payload: bytes, headers: dict[str, str]) -> dict[str, Any]:
    """Verify Svix signature headers; raise ValueError on failure."""
    secret = webhook_secret()
    if not secret:
        raise ValueError("CLERK_WEBHOOK_SIGNING_SECRET is not configured")

    def _h(name: str) -> str:
        for k, v in headers.items():
            if k.lower() == name.lower():
                return (v or "").strip()
        return ""

    msg_id = _h("svix-id")
    timestamp = _h("svix-timestamp")
    signature_header = _h("svix-signature")
    if not msg_id or not timestamp or not signature_header:
        raise ValueError("Missing Svix signature headers")

    try:
        ts = int(timestamp)
    except ValueError as exc:
        raise ValueError("Invalid Svix timestamp") from exc
    # Reject stale timestamps (5 minutes) — replay window.
    if abs(int(time.time()) - ts) > 300:
        raise ValueError("Svix timestamp outside tolerance")

    body = payload if isinstance(payload, (bytes, bytearray)) else str(payload or "").encode("utf-8")
    to_sign = f"{msg_id}.{timestamp}.".encode("utf-8") + body
    key = _decode_whsec(secret)
    digest = base64.b64encode(hmac.new(key, to_sign, hashlib.sha256).digest()).decode("ascii")

    accepted = False
    for part in signature_header.split(" "):
        part = part.strip()
        if not part:
            continue
        if "," in part:
            version, sig = part.split(",", 1)
        elif part.startswith("v1="):
            version, sig = "v1", part[3:]
        else:
            continue
        if version != "v1":
            continue
        if hmac.compare_digest(sig, digest):
            accepted = True
            break
    if not accepted:
        raise ValueError("Invalid Svix signature")

    try:
        event = json.loads(body.decode("utf-8"))
    except Exception as exc:
        raise ValueError("Invalid Clerk webhook JSON") from exc
    if not isinstance(event, dict):
        raise ValueError("Clerk webhook payload must be an object")
    return event


def _email_from_clerk_user(data: dict) -> str:
    emails = data.get("email_addresses") or []
    primary_id = data.get("primary_email_address_id")
    chosen = ""
    for row in emails:
        if not isinstance(row, dict):
            continue
        addr = str(row.get("email_address") or "").strip().lower()
        if not addr:
            continue
        if primary_id and str(row.get("id") or "") == str(primary_id):
            return addr
        if not chosen:
            chosen = addr
    return chosen


async def handle_clerk_event(
    event: dict[str, Any],
    *,
    data_store: Any,
    db: Any = None,
    elevate_admin: Optional[ElevateAdminFn] = None,
) -> dict[str, Any]:
    """Apply Clerk lifecycle events to Samphone session / account state."""
    from security_hardening import revoke_clerk_session, revoke_user_sessions

    etype = str(event.get("type") or "").strip()
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    result: dict[str, Any] = {"action": "ignored", "type": etype}

    if etype in {"session.revoked", "session.ended", "session.removed"}:
        sid = str(data.get("id") or "").strip()
        if sid:
            try:
                revoke_clerk_session(sid)
                result = {"action": "session_revoked", "type": etype, "sid": sid[:12] + "…"}
            except Exception as exc:
                logger.warning("Clerk session revoke failed: %s", exc)
                raise
        return result

    if etype in {"user.banned", "user.locked", "user.deleted"}:
        email = _email_from_clerk_user(data)
        clerk_id = str(data.get("id") or "").strip()
        user = None
        if email:
            try:
                user = await data_store.find_user(email, db)
            except Exception as exc:
                logger.warning("Clerk webhook user lookup failed: %s", exc)
        if user:
            em = str(user.get("email") or email).strip().lower()
            try:
                revoke_user_sessions(em)
            except Exception as exc:
                logger.warning("Clerk webhook session revoke failed for user event: %s", exc)
                raise
            if etype in {"user.banned", "user.locked"} and em:
                try:
                    await data_store.update_user(
                        em,
                        {
                            "wholesaleStatus": "suspended",
                            "isWholesale": False,
                        },
                        db,
                    )
                except Exception as exc:
                    logger.warning("Clerk webhook suspend update failed: %s", exc)
            result = {
                "action": "user_locked" if etype != "user.deleted" else "user_deleted",
                "type": etype,
                "email": em,
                "clerk_id": clerk_id or None,
            }
        else:
            result = {
                "action": "user_not_found",
                "type": etype,
                "clerk_id": clerk_id or None,
            }
        return result

    if etype in {"user.created", "user.updated"}:
        email = _email_from_clerk_user(data)
        if not email:
            return {"action": "ignored", "type": etype, "reason": "no_email"}
        user = None
        try:
            user = await data_store.find_user(email, db)
        except Exception as exc:
            logger.warning("Clerk webhook user.updated lookup failed: %s", exc)
        if not user:
            return {"action": "ignored", "type": etype, "reason": "unknown_user", "email": email}

        banned = bool(data.get("banned"))
        locked = bool(data.get("locked"))
        updates: dict[str, Any] = {}
        if banned or locked:
            updates["wholesaleStatus"] = "suspended"
            updates["isWholesale"] = False
            try:
                revoke_user_sessions(email)
            except Exception as exc:
                logger.warning("Clerk webhook ban revoke failed: %s", exc)
                raise

        clerk_id = str(data.get("id") or "").strip()
        if clerk_id and not (user.get("clerk_id") or user.get("clerkId")):
            updates["clerk_id"] = clerk_id

        if updates:
            try:
                updated = await data_store.update_user(email, updates, db)
            except Exception as exc:
                logger.warning("Clerk webhook user update failed: %s", exc)
                updated = user
            if elevate_admin and updated:
                updated = elevate_admin(updated)
            return {
                "action": "updated",
                "type": etype,
                "email": email,
                "accountType": (updated or user).get("accountType"),
                "wholesaleStatus": (updated or user).get("wholesaleStatus"),
            }

        public = elevate_admin(dict(user)) if elevate_admin else user
        return {
            "action": "noop",
            "type": etype,
            "email": email,
            "accountType": public.get("accountType"),
            "wholesaleStatus": public.get("wholesaleStatus"),
        }

    logger.info("security_event=clerk_webhook_ignored type=%s", etype)
    return result
