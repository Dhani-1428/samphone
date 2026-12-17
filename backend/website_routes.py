from __future__ import annotations

"""Website-only FastAPI routes (storefront admin PATCH, MFA, leads)."""

import asyncio
import logging
from typing import Any, Callable, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field

import data_store
import mfa
from security_hardening import rate_limit, reject_honeypot
from user_discounts import is_discount_active, validate_discount_payload
from wholesale import is_business_account, user_public_wholesale

logger = logging.getLogger(__name__)


class MfaVerifyBody(BaseModel):
    mfa_token: str = Field(min_length=8)
    code: str = Field(min_length=4, max_length=12)
    email: Optional[str] = None


class MfaSetupBody(BaseModel):
    enabled: bool = True


class ContactLeadBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    subject: Optional[str] = ""
    message: str = Field(min_length=1, max_length=5000)
    website: Optional[str] = ""


class NewsletterBody(BaseModel):
    email: EmailStr
    website: Optional[str] = ""


class RepairLeadBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    phone: str = Field(min_length=5, max_length=40)
    device: Optional[str] = ""
    services: Optional[list[str]] = None
    urgency: Optional[str] = ""
    notes: Optional[str] = ""
    total: Optional[float] = None
    website: Optional[str] = ""


class TradeInLeadBody(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    phone: str = Field(min_length=5, max_length=40)
    brand: Optional[str] = ""
    model: Optional[str] = ""
    condition: Optional[str] = ""
    age_years: Optional[float] = None
    estimate: Optional[float] = None
    code: Optional[str] = ""
    website: Optional[str] = ""


class AdminUserPatchBody(BaseModel):
    email: Optional[str] = None
    name: Optional[str] = None
    phone: Optional[str] = None
    businessName: Optional[str] = None
    business_name: Optional[str] = None
    vatNumber: Optional[str] = None
    vat_number: Optional[str] = None
    companyAddress: Optional[str] = None
    company_address: Optional[str] = None
    wholesaleStatus: Optional[str] = None
    wholesale_status: Optional[str] = None
    isWholesale: Optional[bool] = None
    accountDiscountPercent: Optional[float] = None
    account_discount_percent: Optional[float] = None
    discountPercent: Optional[float] = None
    discount_percent: Optional[float] = None
    personalPricing: Optional[list[Any]] = None
    personal_pricing: Optional[list[Any]] = None
    dealerTier: Optional[str] = None
    dealer_tier: Optional[str] = None
    reason: Optional[str] = None


def _pct(body: AdminUserPatchBody) -> Optional[float]:
    for raw in (
        body.accountDiscountPercent,
        body.account_discount_percent,
        body.discountPercent,
        body.discount_percent,
    ):
        if raw is None:
            continue
        try:
            val = float(raw)
        except (TypeError, ValueError):
            continue
        if val < 0:
            continue
        return min(100.0, val)
    return None


def _rules(body: AdminUserPatchBody) -> Optional[list]:
    if body.personalPricing is not None:
        return body.personalPricing
    if body.personal_pricing is not None:
        return body.personal_pricing
    return None


def discounts_to_website_fields(rows: list[dict]) -> dict:
    account_pct = None
    rules: list[dict] = []
    for row in rows:
        if not is_discount_active(row):
            continue
        applies = (row.get("applies_to") or row.get("appliesTo") or "all").lower()
        dtype = (row.get("discount_type") or row.get("discountType") or "").lower()
        try:
            val = float(row.get("discount_value") or row.get("discountValue") or 0)
        except (TypeError, ValueError):
            continue
        if applies == "all" and dtype == "percentage" and account_pct is None:
            account_pct = val
            continue
        rule: dict[str, Any] = {}
        if dtype == "percentage":
            rule["percent"] = val
        elif dtype == "fixed":
            rule["fixedEur"] = val
        targets = row.get("target_ids") or row.get("targetIds") or []
        if isinstance(targets, str):
            targets = [targets]
        first = str(targets[0]).strip() if targets else ""
        if applies == "product" and first:
            if first.isdigit():
                rule["wooProductId"] = int(first)
            else:
                rule["productId"] = first
        if applies == "category" and first:
            rule["categoryId"] = first
            rule["categorySlug"] = first
            rule["categoryName"] = first
        if rule:
            rules.append(rule)
    out: dict[str, Any] = {
        "personalPricing": rules,
        "personal_pricing": rules,
    }
    if account_pct is not None:
        out["accountDiscountPercent"] = account_pct
        out["account_discount_percent"] = account_pct
    return out


async def enrich_website_user(user: dict, mongo_db) -> dict:
    public = user_public_wholesale(user) if user.get("id") else dict(user)
    uid = str(public.get("id") or user.get("id") or "")
    if uid:
        try:
            rows = await data_store.list_user_discounts(uid, mongo_db)
        except Exception:
            rows = []
        public.update(discounts_to_website_fields(rows))
    return public


def _rule_to_discount_payload(rule: Any) -> Optional[dict]:
    if not isinstance(rule, dict):
        return None
    percent = rule.get("percent")
    fixed = rule.get("fixedEur") or rule.get("fixed_eur")
    product_id = rule.get("productId") or rule.get("product_id")
    woo_id = rule.get("wooProductId") or rule.get("woo_product_id")
    category = (
        rule.get("categorySlug")
        or rule.get("category_slug")
        or rule.get("categoryId")
        or rule.get("category_id")
        or rule.get("categoryName")
        or rule.get("category_name")
    )
    if percent is not None and float(percent) > 0:
        payload = {
            "discount_type": "percentage",
            "discount_value": float(percent),
            "reason": "Website admin personal pricing",
            "is_active": True,
        }
    elif fixed is not None and float(fixed) > 0:
        payload = {
            "discount_type": "fixed",
            "discount_value": float(fixed),
            "reason": "Website admin personal pricing",
            "is_active": True,
        }
    else:
        return None
    if product_id or woo_id:
        payload["applies_to"] = "product"
        payload["target_ids"] = [str(woo_id or product_id)]
    elif category:
        payload["applies_to"] = "category"
        payload["target_ids"] = [str(category)]
    else:
        payload["applies_to"] = "all"
    return payload


def register_website_routes(
    api_router: APIRouter,
    *,
    get_current_user: Callable,
    get_current_admin: Callable,
    create_token: Callable,
    mongo_db,
) -> None:
    async def _send_lead(subject: str, html: str, text: str) -> None:
        try:
            from email_service import admin_notify_email, send_email

            send_email(admin_notify_email(), subject, html, text)
        except Exception as exc:
            logger.warning("Lead email failed (%s): %s", subject, exc)

    @api_router.post("/auth/mfa/verify")
    async def website_mfa_verify(body: MfaVerifyBody, request: Request):
        rate_limit(request, "auth_mfa_verify", limit=20, window_sec=60)
        email = mfa.verify_challenge(body.mfa_token, body.code, body.email)
        user = await data_store.find_user(email, mongo_db)
        if not user:
            raise HTTPException(status_code=400, detail="User not found")
        import email_verification as ev

        ev.require_email_verified(user)
        if str(user.get("wholesaleStatus") or "").strip().lower() == "suspended" and str(
            user.get("role") or ""
        ).strip().lower() != "admin":
            raise HTTPException(status_code=403, detail="Account suspended")
        return {"access_token": create_token(email), "user": user_public_wholesale(user)}

    @api_router.post("/auth/mfa/setup")
    async def website_mfa_setup(body: MfaSetupBody, current=Depends(get_current_user)):
        prefs = dict(current.get("notificationPrefs") or {})
        prefs["mfaEnabled"] = bool(body.enabled)
        email = (current.get("email") or "").strip().lower()
        updated = await data_store.update_user(email, {"notificationPrefs": prefs}, mongo_db)
        return {"ok": True, "mfaEnabled": bool(body.enabled), "user": user_public_wholesale(updated or current)}

    @api_router.post("/leads/contact")
    @api_router.post("/contact")
    async def website_contact(body: ContactLeadBody, request: Request, background_tasks: BackgroundTasks):
        reject_honeypot(body.website)
        rate_limit(request, "lead_contact", limit=8, window_sec=60)
        subject = (body.subject or "Website contact").strip() or "Website contact"
        html = (
            f"<p><strong>Name:</strong> {body.name}</p>"
            f"<p><strong>Email:</strong> {body.email}</p>"
            f"<p><strong>Subject:</strong> {subject}</p>"
            f"<p>{body.message}</p>"
        )
        background_tasks.add_task(_send_lead, f"Contact: {subject}", html, body.message)
        return {"ok": True}

    @api_router.post("/leads/newsletter")
    @api_router.post("/newsletter")
    async def website_newsletter(body: NewsletterBody, request: Request, background_tasks: BackgroundTasks):
        reject_honeypot(body.website)
        rate_limit(request, "lead_newsletter", limit=10, window_sec=60)
        html = f"<p>Newsletter signup: {body.email}</p>"
        background_tasks.add_task(_send_lead, "Newsletter signup", html, str(body.email))
        return {"ok": True}

    @api_router.post("/leads/repair")
    async def website_repair(body: RepairLeadBody, request: Request, background_tasks: BackgroundTasks):
        reject_honeypot(body.website)
        rate_limit(request, "lead_repair", limit=8, window_sec=60)
        services = ", ".join(body.services or [])
        text = (
            f"{body.name} / {body.phone}\n{body.device}\n{services}\n"
            f"{body.urgency}\n{body.notes}"
        )
        background_tasks.add_task(_send_lead, "Repair booking", f"<pre>{text}</pre>", text)
        return {"ok": True}

    @api_router.post("/leads/trade-in")
    async def website_trade_in(body: TradeInLeadBody, request: Request, background_tasks: BackgroundTasks):
        reject_honeypot(body.website)
        rate_limit(request, "lead_tradein", limit=8, window_sec=60)
        text = (
            f"{body.name} / {body.phone}\n{body.brand} {body.model}\n"
            f"{body.condition} / {body.age_years}y\n€{body.estimate}\n{body.code}"
        )
        background_tasks.add_task(_send_lead, "Trade-in request", f"<pre>{text}</pre>", text)
        return {"ok": True}

    async def _resolve_admin_user(user_id: str, email: str = "") -> Optional[dict]:
        uid = (user_id or "").strip()
        em = (email or "").strip().lower()
        user = await data_store.find_user_by_id(uid, mongo_db) if uid else None
        if not user and uid and "@" in uid:
            user = await data_store.find_user(uid.lower(), mongo_db)
        if not user and em:
            user = await data_store.find_user(em, mongo_db)
        return user

    async def _ensure_app_user_for_admin_patch(
        user_id: str, body: AdminUserPatchBody
    ) -> Optional[dict]:
        """Create a minimal app row for Clerk-only EU signups missing from MySQL."""
        import secrets
        import uuid
        from datetime import datetime, timezone

        from server import hash_password
        from wholesale import default_wholesale_user_fields

        em = (body.email or "").strip().lower()
        if not em or "@" not in em:
            return None
        existing = await data_store.find_user(em, mongo_db)
        if existing:
            return existing
        biz = (body.businessName or body.business_name or "").strip()
        vat = (body.vatNumber or body.vat_number or "").strip()
        name = (body.name or "").strip() or em.split("@")[0]
        status = (body.wholesaleStatus or body.wholesale_status or "").strip().lower()
        wants_b2b = status in {"approved", "pending", "suspended", "rejected"} or bool(biz or vat)
        row = {
            "id": str(uuid.uuid4()),
            "email": em,
            "name": name,
            "hashed_password": hash_password(secrets.token_urlsafe(24)),
            "role": "customer",
            "created_at": datetime.now(timezone.utc).isoformat(),
            **default_wholesale_user_fields(),
            "accountType": "b2b" if wants_b2b else "b2c",
            "businessName": biz or (name if wants_b2b else ""),
            "vatNumber": vat,
            "companyAddress": (body.companyAddress or body.company_address or "").strip(),
            "phone": (body.phone or "").strip(),
            "source": "samphone.eu",
            "isWholesale": False,
            "wholesaleStatus": "pending" if wants_b2b else None,
            "clerk_id": user_id if str(user_id or "").startswith("user_") else None,
        }
        await data_store.insert_user(row, mongo_db)
        return await data_store.find_user(em, mongo_db) or row

    async def _patch_admin_user(user_id: str, body: AdminUserPatchBody, admin: dict):
        user = await _resolve_admin_user(user_id, body.email or "")
        if not user:
            status_hint = (body.wholesaleStatus or body.wholesale_status or "").strip().lower()
            if status_hint in {"approved", "pending", "suspended", "rejected"} or (
                body.email or ""
            ).strip():
                user = await _ensure_app_user_for_admin_patch(user_id, body)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        if (user.get("role") or "") == "admin":
            raise HTTPException(status_code=403, detail="Admin accounts cannot be edited here")
        profile: dict = {}
        if body.name is not None:
            profile["name"] = body.name.strip() or user.get("name") or ""
        if body.phone is not None:
            profile["phone"] = body.phone.strip()
        business_name = body.businessName if body.businessName is not None else body.business_name
        vat_number = body.vatNumber if body.vatNumber is not None else body.vat_number
        company_address = body.companyAddress if body.companyAddress is not None else body.company_address
        if business_name is not None:
            profile["businessName"] = business_name.strip()
        if vat_number is not None:
            profile["vatNumber"] = vat_number.strip()
        if company_address is not None:
            profile["companyAddress"] = company_address.strip()
        if profile:
            user = await data_store.update_user(user["email"], profile, mongo_db) or user
        status = (body.wholesaleStatus or body.wholesale_status or "").strip().lower()
        resolved_id = str(user.get("id") or user_id)
        if status == "approved":
            # Match POST /admin/wholesale/{id}/approve: promote shop B2B signups
            # even when company fields were incomplete on first sync.
            if not is_business_account(user):
                biz_name = (
                    (body.businessName or body.business_name or "").strip()
                    or (user.get("businessName") or user.get("business_name") or "").strip()
                    or (user.get("name") or user.get("email") or "B2B dealer")
                )
                user = await data_store.update_user(
                    user["email"],
                    {
                        "accountType": "b2b",
                        "businessName": biz_name,
                        "wholesaleStatus": "pending",
                        "isWholesale": False,
                    },
                    mongo_db,
                ) or {
                    **user,
                    "accountType": "b2b",
                    "businessName": biz_name,
                    "wholesaleStatus": "pending",
                    "isWholesale": False,
                }
            user = await data_store.approve_wholesale(resolved_id, admin.get("id"), mongo_db) or user
        elif status == "rejected":
            user = await data_store.reject_wholesale(
                resolved_id, admin.get("id"), body.reason or "Rejected from website admin", mongo_db
            ) or user
        elif status == "suspended":
            user = await data_store.suspend_wholesale(resolved_id, admin.get("id"), mongo_db) or user

        replace_pricing = _pct(body) is not None or _rules(body) is not None
        if replace_pricing:
            existing = await data_store.list_user_discounts(resolved_id, mongo_db)
            for row in existing:
                rid = row.get("id")
                if rid:
                    await data_store.delete_user_discount(resolved_id, rid, mongo_db)
            payloads: list[dict] = []
            pct = _pct(body)
            if pct is not None and pct > 0:
                payloads.append(
                    {
                        "discount_type": "percentage",
                        "discount_value": pct,
                        "applies_to": "all",
                        "reason": "Website account discount",
                        "is_active": True,
                    }
                )
            for rule in _rules(body) or []:
                mapped = _rule_to_discount_payload(rule)
                if mapped:
                    payloads.append(mapped)
            for raw in payloads:
                try:
                    data = validate_discount_payload(raw, partial=False)
                except ValueError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
                await data_store.create_user_discount(
                    resolved_id, data, created_by=admin.get("id"), mongo_db=mongo_db
                )

        latest = await data_store.find_user_by_id(resolved_id, mongo_db) or user
        return await enrich_website_user(latest, mongo_db)

    @api_router.patch("/admin/users/{user_id}")
    async def website_patch_admin_user(
        user_id: str,
        body: AdminUserPatchBody,
        admin=Depends(get_current_admin),
    ):
        return await _patch_admin_user(user_id, body, admin)

    @api_router.patch("/admin/wholesale-requests/{user_id}")
    async def website_patch_wholesale_request(
        user_id: str,
        body: AdminUserPatchBody,
        admin=Depends(get_current_admin),
    ):
        return await _patch_admin_user(user_id, body, admin)

    @api_router.delete("/admin/users/{user_id}")
    async def website_delete_admin_user(
        user_id: str,
        email: str = "",
        admin=Depends(get_current_admin),
    ):
        user = await _resolve_admin_user(user_id, email)
        target = ((user or {}).get("email") or email or user_id).strip().lower()
        if (user or {}).get("role") == "admin" or target == "samphone.pt@gmail.com":
            raise HTTPException(status_code=403, detail="Admin accounts cannot be deleted")
        if not target or "@" not in target:
            raise HTTPException(status_code=400, detail="Account email is required to delete")
        clerk_deleted = 0
        try:
            from server import _clerk_delete_users_by_email

            clerk_deleted = await asyncio.to_thread(_clerk_delete_users_by_email, target)
        except Exception as exc:
            logger.warning("Clerk admin delete failed for %s: %s", target, exc)
        anonymized = None
        try:
            anonymized = await data_store.anonymize_user(target, mongo_db)
        except Exception:
            anonymized = None
        if not clerk_deleted and not anonymized:
            raise HTTPException(
                status_code=404,
                detail="Account was not in the shop database or Clerk. samphone.pt users must be removed in WordPress.",
            )
        return {"ok": True, "deleted": True, "clerk_deleted": clerk_deleted}
