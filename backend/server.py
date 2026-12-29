from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).parent
# override=True so .env changes apply after uvicorn reload (parent env can be stale).
load_dotenv(ROOT_DIR / ".env", override=True)

from fastapi import FastAPI, APIRouter, HTTPException, Depends, status, Request, BackgroundTasks, UploadFile, File, Form
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import asyncio
import os
import logging
import time
from urllib.parse import unquote
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional, Any
import uuid
from datetime import datetime, timezone, timedelta
import bcrypt
from jose import JWTError, jwt
import secrets
import hmac
import hashlib
import json
import hmac
import hashlib

from seed_data import PRODUCTS, MODELS
import data_store
import memory_store
import translate_service
from app_db import get_app_db
from openai_voice import (
    filters_to_product_params,
    filters_have_search_signal,
    is_meaningful_search_query,
    openai_configured,
    parse_search_query,
    transcribe_audio,
)
import voice_logger
from wholesale import (
    default_wholesale_user_fields,
    enrich_product_pricing,
    is_wholesale_approved,
    sanitize_product,
    sanitize_products,
    user_public_wholesale,
)
from localization import normalize_language, tr
from woocommerce_client import get_woo_db
from security_hardening import (
    GENERIC_AUTH_FAILURE,
    SecurityHeadersMiddleware,
    admin_password_ok,
    assert_admin_lockout,
    assert_clerk_session_not_revoked,
    assert_login_lockout,
    assert_safe_image_bytes,
    assert_token_not_revoked,
    auth_attempt_limit,
    clear_admin_lockout,
    clear_login_lockout,
    client_ip,
    normalize_login_identity,
    cors_origins,
    login_lockout,
    log_security_event,
    lookup_clerk_session,
    mark_webhook_once,
    production_mode,
    rate_limit,
    record_admin_failure,
    record_login_failure,
    reject_honeypot,
    remember_clerk_session,
    reserve_account_create,
    reject_public_clerk_bootstrap,
    revoke_clerk_session,
    revoke_jti,
    revoke_ttl_seconds_from_claims,
    revoke_user_sessions,
    safe_http_error,
)
from order_pricing import recalculate_line_items
from shipping_rates import quote_shipping
from shipments_api import register_shipment_routes
import redis_cache

USE_MEMORY = os.environ.get("USE_MEMORY", "0") == "1"
USE_APP_MYSQL = os.environ.get("USE_APP_MYSQL", "0") == "1"
USE_WOOCOMMERCE = os.environ.get("USE_WOOCOMMERCE", "0") == "1"
USE_CATALOG_MYSQL = os.environ.get("USE_CATALOG_MYSQL", "1") == "1"
WC_WARM_ON_STARTUP = os.environ.get("WC_WARM_ON_STARTUP", "0") == "1"

# None = unknown, True = reachable, False = fall back to products_seed.json
_CATALOG_MYSQL_LIVE: Optional[bool] = None
_CATALOG_LIVE_CHECKED_AT: float = 0.0
_CATALOG_FALLBACK_REASON: str = ""

mongo_url = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
client = None
db = None

if data_store.uses_mongo():
    client = AsyncIOMotorClient(mongo_url)
    db = client[os.environ.get("DB_NAME", "samphone")]

from jwt_session import access_token_expire_minutes as _access_token_expire_minutes
from jwt_session import pin_jwt_algorithm as _pin_jwt_algorithm

JWT_SECRET = os.environ['JWT_SECRET']
JWT_ALGORITHM = _pin_jwt_algorithm(os.environ.get('JWT_ALGORITHM') or 'HS256')
ACCESS_TOKEN_EXPIRE_MINUTES = _access_token_expire_minutes(
    int(os.environ.get('ACCESS_TOKEN_EXPIRE_MINUTES') or '60')
)

security = HTTPBearer(auto_error=False)

_prod = production_mode()
app = FastAPI(
    docs_url=None if _prod else "/docs",
    redoc_url=None if _prod else "/redoc",
    openapi_url=None if _prod else "/openapi.json",
)
api_router = APIRouter(prefix="/api")

if not JWT_SECRET or JWT_SECRET in {"dev-secret-change-in-production", "change-me-in-production", "secret"}:
    logging.getLogger(__name__).warning(
        "JWT_SECRET is weak or default — set a long random value before production"
    )

FRONTEND_ASSETS = (ROOT_DIR.parent / "frontend" / "assets").resolve()
EXPO_PORTS = frozenset({8081, 8085, 19000, 19001})


def _normalize_asset_path(asset_path: str) -> str:
    p = (asset_path or "").replace("\\", "/").lstrip("/")
    while p.startswith("./"):
        p = p[2:]
    if p.startswith("assets/"):
        p = p[7:]
    return p


def _resolve_frontend_asset(asset_path: str) -> Path | None:
    if not FRONTEND_ASSETS.is_dir():
        return None
    rel = _normalize_asset_path(unquote(asset_path or ""))
    if not rel or ".." in rel.split("/"):
        return None
    candidate = (FRONTEND_ASSETS / rel).resolve()
    if not str(candidate).startswith(str(FRONTEND_ASSETS)):
        return None
    return candidate if candidate.is_file() else None


def _frontend_asset_response(asset_path: str) -> FileResponse:
    resolved = _resolve_frontend_asset(asset_path)
    if not resolved:
        raise HTTPException(status_code=404, detail="Asset not found")
    return FileResponse(resolved)


@app.get("/pay")
@app.get("/pay/")
async def branded_stripe_pay(session_id: str = ""):
    """Branded Embedded Checkout — browser shows samphone.cloud, not checkout.stripe.com."""
    import stripe_service

    sid = (session_id or "").strip()
    if not sid:
        return HTMLResponse(
            "<!doctype html><html><body style='font-family:system-ui;padding:32px;text-align:center'>"
            "<h1>Checkout</h1><p>Missing session. Return to the Samphone app and try again.</p>"
            "</body></html>",
            status_code=400,
        )
    try:
        html = await asyncio.to_thread(stripe_service.render_pay_page_html, sid)
    except Exception as exc:
        logging.getLogger(__name__).warning("Branded pay page failed for %s: %s", sid[:24], exc)
        return HTMLResponse(
            "<!doctype html><html><body style='font-family:system-ui;padding:32px;text-align:center'>"
            "<h1>Checkout unavailable</h1><p>This payment link expired or is invalid. "
            "Return to the Samphone app and try again.</p></body></html>",
            status_code=410,
        )
    return HTMLResponse(html)


@app.get("/assets")
@app.get("/assets/")
async def serve_frontend_asset_expo(request: Request):
    """Expo bundle format: /assets/?unstable_path=.%2Fassets%2Fimages%2Ficon.png"""
    unstable = request.query_params.get("unstable_path")
    if unstable:
        return _frontend_asset_response(unstable)
    raise HTTPException(status_code=404, detail="Asset not found")


@app.get("/assets/{asset_path:path}")
async def serve_frontend_asset(asset_path: str):
    """Serve Expo static assets (e.g. icon.png) when requests hit the API host."""
    return _frontend_asset_response(asset_path)


@app.get("/favicon.ico")
async def favicon():
    icon = _resolve_frontend_asset("images/favicon.png") or _resolve_frontend_asset("images/icon.png")
    if not icon:
        raise HTTPException(status_code=404, detail="Favicon not found")
    return FileResponse(icon)


def sort_catalog_products(
    docs: list[dict],
    *,
    category: Optional[str] = None,
    category_group: Optional[str] = None,
    leaf_category: Optional[str] = None,
    model: Optional[str] = None,
    model_wc_id: Optional[int] = None,
) -> list[dict]:
    from catalog_sort import sort_products

    return sort_products(
        docs,
        category=category,
        category_group=category_group,
        leaf_category=leaf_category,
        model=model,
        model_wc_id=model_wc_id,
    )


def _catalog_reprobe_interval_sec() -> float:
    try:
        return max(15.0, float(os.environ.get("CATALOG_MYSQL_REPROBE_SEC") or "60"))
    except ValueError:
        return 60.0


def _is_catalog_quota_error(exc_or_reason) -> bool:
    msg = str(exc_or_reason or "").lower()
    return (
        "max_connections_per_hour" in msg
        or "1226" in msg
        or "connect paused after hostinger" in msg
    )


def _enable_memory_catalog_fallback(reason: str) -> None:
    """Serve local products_seed.json when remote catalog MySQL is unavailable.

    Sticky until a successful re-probe (request path cooldown or background retry).
    Seed is never reported as a complete MySQL catalogue.
    """
    if _is_catalog_quota_error(reason):
        logger.warning(
            "Catalog MySQL quota/pause — keeping live AppDB catalog, not products_seed.json. Reason: %s",
            reason,
        )
        return
    global USE_MEMORY, _CATALOG_MYSQL_LIVE, _CATALOG_LIVE_CHECKED_AT, _CATALOG_FALLBACK_REASON
    _CATALOG_MYSQL_LIVE = False
    _CATALOG_LIVE_CHECKED_AT = time.time()
    _CATALOG_FALLBACK_REASON = str(reason or "")[:300]
    os.environ["USE_MEMORY"] = "1"
    data_store.USE_MEMORY = True
    USE_MEMORY = True
    globals()["USE_MEMORY"] = True
    try:
        if ADMIN_PASSWORD:
            memory_store.seed_admin_user(ADMIN_EMAIL, hash_password(ADMIN_PASSWORD))
    except Exception:
        pass
    try:
        if memory_store.seed_meta(SEED_VERSION):
            logger.info(
                "Local seed catalog ready: %s products (%s)",
                len(PRODUCTS),
                SEED_VERSION,
            )
    except Exception as exc:
        logger.warning("Could not mark memory seed meta: %s", exc)
    logger.warning(
        "Catalog MySQL unavailable — using local products_seed.json. Reason: %s",
        reason,
    )


def _mark_catalog_mysql_live(*, reason: str = "probe_ok") -> None:
    global USE_MEMORY, _CATALOG_MYSQL_LIVE, _CATALOG_LIVE_CHECKED_AT, _CATALOG_FALLBACK_REASON
    _CATALOG_MYSQL_LIVE = True
    _CATALOG_LIVE_CHECKED_AT = time.time()
    _CATALOG_FALLBACK_REASON = ""
    if USE_MEMORY:
        USE_MEMORY = False
        os.environ["USE_MEMORY"] = "0"
        data_store.USE_MEMORY = False
        globals()["USE_MEMORY"] = False
    logger.info("Catalog MySQL live (%s)", reason)


def _reprobe_catalog_mysql() -> bool:
    """Return True and clear sticky fallback when MySQL catalogue health succeeds."""
    global _CATALOG_LIVE_CHECKED_AT
    _CATALOG_LIVE_CHECKED_AT = time.time()
    try:
        woo = get_woo_db()
        if not woo.configured():
            return False
        health = woo.health() if hasattr(woo, "health") else woo.db.health()
        if health.get("ok"):
            _mark_catalog_mysql_live(reason="reprobe_ok")
            return True
    except Exception as exc:
        logger.warning("Catalog MySQL re-probe failed: %s", exc)
    return False


def _woo_catalog_enabled() -> bool:
    """True when catalog MySQL is configured and reachable (with safe re-probe)."""
    global _CATALOG_MYSQL_LIVE, _CATALOG_LIVE_CHECKED_AT
    try:
        if not get_woo_db().configured():
            return False
    except Exception:
        return False
    if _CATALOG_MYSQL_LIVE is True:
        return True
    if _CATALOG_MYSQL_LIVE is False:
        # Transient failures must not permanently force seed mode.
        if (time.time() - float(_CATALOG_LIVE_CHECKED_AT or 0)) < _catalog_reprobe_interval_sec():
            return False
        return _reprobe_catalog_mysql()
    # Unknown: configured → allow callers to use MySQL (startup warm sets True/False).
    return True


def _catalog_health_diagnostics() -> dict:
    """Expose catalogue source without claiming seed is a complete MySQL catalogue."""
    live = _CATALOG_MYSQL_LIVE
    if live is True:
        source = "mysql"
    elif live is False:
        source = "seed_fallback"
    else:
        source = "unknown"
    return {
        "catalog_source": source,
        "catalog_live_flag": live,
        "catalog_fallback_active": live is False,
        "catalog_fallback_reason": _CATALOG_FALLBACK_REASON or None,
        "catalog_seed_incomplete": live is False,
    }


async def _mongo_products_page(query: dict, *, limit: int, offset: int, viewer):
    """Same catalog as GET /products when Woo MySQL is off but Mongo still has items."""
    if db is None:
        return None
    from catalog_pagination import product_page

    lim = max(1, min(int(limit or 50), 200))
    off = max(0, int(offset or 0))
    docs = await db.products.find(query, {"_id": 0}).skip(off).limit(lim).to_list(lim)
    if not docs:
        return None
    total = await db.products.count_documents(query)
    return product_page(sanitize_products(docs, viewer), total, limit=lim, offset=off)


def _is_catalog_connectivity_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    if "access denied" in msg or "can't connect" in msg or "timed out" in msg:
        return True
    if "gone away" in msg:
        return True
    if _is_catalog_quota_error(msg):
        return False
    name = type(exc).__name__
    return name in {"OperationalError", "InterfaceError", "TimeoutError"}


# ---------------- Models ----------------
class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: Optional[str] = ""
    account_type: Optional[str] = "b2c"  # b2c | b2b
    business_name: Optional[str] = ""
    vat_number: Optional[str] = ""
    company_address: Optional[str] = ""
    business_type: Optional[str] = ""
    phone: Optional[str] = ""
    address: Optional[str] = ""
    city: Optional[str] = ""
    postal_code: Optional[str] = ""
    country: Optional[str] = ""
    language: Optional[str] = "en"
    # Honeypot — bots fill this; humans leave empty
    website: Optional[str] = ""
    recaptcha_token: Optional[str] = ""
    marketing_opt_in: Optional[bool] = False


class PreviewUnlockBody(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    website: Optional[str] = ""
    recaptcha_token: Optional[str] = ""


class UserProfileUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    postal_code: Optional[str] = None
    country: Optional[str] = None
    business_name: Optional[str] = None
    vat_number: Optional[str] = None
    company_address: Optional[str] = None
    business_type: Optional[str] = None
    language: Optional[str] = None


class WholesaleRejectBody(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class WholesaleApproveBody(BaseModel):
    dealer_tier: Optional[str] = "bronze"
    """Optional extra % off business prices after approval (creates a user discount)."""
    discount_percent: Optional[float] = None
    """all | category — ignored when discount_percent is empty."""
    applies_to: Optional[str] = "all"
    """Category names when applies_to is category."""
    categories: Optional[List[str]] = None
    """Stage 3: allow approve despite VIES invalid / duplicate after human review."""
    override_vat_check: bool = False


class VatValidateBody(BaseModel):
    vat_number: str = Field(min_length=2, max_length=32)
    """When false, only format/checksum — no VIES network call."""
    call_vies: bool = True


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    website: Optional[str] = ""
    recaptcha_token: Optional[str] = ""


class OrderTrackBody(BaseModel):
    """Guest order tracking — order number + email used on the order."""
    order_number: str = Field(min_length=1, max_length=64)
    email: EmailStr
    website: Optional[str] = ""
    recaptcha_token: Optional[str] = ""


class ClerkSyncBody(BaseModel):
    """Exchange a Clerk session JWT for an app JWT (keeps business pricing in sync)."""
    clerk_token: str = Field(min_length=20)
    name: Optional[str] = ""
    email: Optional[str] = ""
    # None = omit / infer. Never default to b2c — that demotes pending B2B signups.
    account_type: Optional[str] = None
    business_name: Optional[str] = ""
    vat_number: Optional[str] = ""
    company_address: Optional[str] = ""
    business_type: Optional[str] = ""
    phone: Optional[str] = ""
    address: Optional[str] = ""
    city: Optional[str] = ""
    postal_code: Optional[str] = ""
    country: Optional[str] = ""
    # When true (default), email the user on sign-in for this Clerk session (logout → login).
    notify_login: Optional[bool] = True


class ClerkBootstrapBody(BaseModel):
    """Create a Clerk user via Backend API when frontend signup is stuck on a ghost email reservation."""
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: Optional[str] = ""
    unsafe_metadata: Optional[dict] = None


class OrderItem(BaseModel):
    product_id: str
    title: Optional[str] = ""
    brand: Optional[str] = ""
    # Client price is ignored — server recalculates from catalog + user role
    price: Optional[float] = None
    quantity: int = Field(ge=1, le=999)
    image: Optional[str] = ""


class OrderCreate(BaseModel):
    items: List[OrderItem] = Field(min_length=1)
    # Client subtotal ignored — recalculated server-side
    subtotal: Optional[float] = None
    full_name: str = Field(min_length=1, max_length=200)
    phone: str = Field(min_length=5, max_length=40)
    address: str = Field(min_length=1, max_length=500)
    city: str = Field(min_length=1, max_length=120)
    postal_code: str = Field(min_length=1, max_length=32)
    country: Optional[str] = ""
    company_name: Optional[str] = ""
    vat_number: Optional[str] = ""
    shipping_method: Optional[str] = ""
    notes: Optional[str] = ""
    payment_method: str  # card|mbway|mb_way|multibanco|bank|delivery|cod|store|pay_in_store
    stripe_payment_intent_id: Optional[str] = None
    stripe_checkout_session_id: Optional[str] = None
    # Channel: samphone.eu | mobile-app | website (samphone.pt)
    source: Optional[str] = None
    # Selected DPD Pickup (Ponto) when shipping_method == dpd_ponto
    dpd_ponto: Optional[dict] = None


def _normalize_order_channel(raw: Optional[str], *, order_id: str = "") -> str:
    """Canonical order channel for admin: website | mobile-app | samphone.eu."""
    src = str(raw or "").strip().lower()
    oid = str(order_id or "").strip().lower()
    if src in {"website", "samphone.pt", "woocommerce", "wc"} or oid.startswith("wc-") or oid.startswith("wp-"):
        return "website"
    if src in {"mobile-app", "expo", "app"}:
        return "mobile-app"
    return "samphone.eu"


class StripeLineItem(BaseModel):
    product_id: str
    quantity: int = Field(ge=1, le=999)


class QrShopPaymentCreate(BaseModel):
    """Customer-entered EUR amount for the permanent shop QR (/pay). Not an order."""
    amount: Any = None
    customer_name: str = Field(default="", max_length=120)
    customer_email: str = Field(default="", max_length=255)
    payment_reference: str = Field(default="", max_length=120)


class StripePaymentIntentCreate(BaseModel):
    """Amount is computed server-side from items + authenticated user pricing."""
    items: List[StripeLineItem] = Field(min_length=1)
    email: str = ""
    order_ref: str = Field(default="", max_length=120)
    # Preferred method for PaymentIntent: card | mbway | multibanco/bank (optional)
    payment_method: Optional[str] = ""
    shipping_method: Optional[str] = ""
    country: Optional[str] = ""
    full_name: Optional[str] = ""
    phone: Optional[str] = ""
    address: Optional[str] = ""
    city: Optional[str] = ""
    postal_code: Optional[str] = ""
    success_url: Optional[str] = ""
    cancel_url: Optional[str] = ""
    return_url: Optional[str] = ""
    # Checkout fallback only: hosted = checkout.stripe.com; elements/embedded = clientSecret
    ui_mode: Optional[str] = "hosted"
    # Delivery country for VAT shelf rules (non-PT account + non-PT delivery → ex-VAT)
    country: Optional[str] = ""
    # Legacy field — ignored if present (clients must not set charge amount)
    amount: Optional[float] = None


class StockLine(BaseModel):
    product_id: str
    quantity: int = Field(ge=1, le=999)


class StockPurchase(BaseModel):
    items: List[StockLine] = Field(min_length=1)


class StockNotify(BaseModel):
    product_id: str
    email: EmailStr
    website: Optional[str] = ""


class StockUpdate(BaseModel):
    stock_quantity: Optional[int] = Field(default=None, ge=0)
    in_stock: Optional[bool] = None
    retailPrice: Optional[float] = None
    regularPrice: Optional[float] = None
    b2c_price: Optional[float] = None
    dealerOnly: Optional[bool] = None
    dealer_only: Optional[bool] = None
    moq: Optional[float] = None
    min_order_qty: Optional[float] = None


class AdminProductEdit(BaseModel):
    stock_quantity: Optional[int] = Field(default=None, ge=0)
    in_stock: Optional[bool] = None
    regular_price: Optional[float] = Field(default=None, ge=0)
    sale_price: Optional[float] = Field(default=None, ge=0)
    clear_sale: bool = False
    b2c_price: Optional[float] = Field(default=None, ge=0)
    clear_b2c: bool = False
    compare_at_price: Optional[float] = Field(default=None, ge=0)
    image_url: Optional[str] = Field(default=None, max_length=1024)
    clear_image: bool = False
    taxonomy_top: Optional[str] = Field(default=None, max_length=32)
    taxonomy_sub: Optional[str] = Field(default=None, max_length=64)
    new_arrival: Optional[bool] = None
    name: Optional[str] = Field(default=None, max_length=400)
    description: Optional[str] = Field(default=None, max_length=8000)
    short_description: Optional[str] = Field(default=None, max_length=4000)


class AdminProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=400)
    sku: Optional[str] = Field(default="", max_length=120)
    description: Optional[str] = Field(default="", max_length=8000)
    b2b_price: Optional[float] = Field(default=None, ge=0)
    regular_price: Optional[float] = Field(default=None, ge=0)
    b2c_price: Optional[float] = Field(default=None, ge=0)
    image_url: Optional[str] = Field(default="", max_length=1024)
    stock_quantity: Optional[int] = Field(default=None, ge=0)
    taxonomy_top: Optional[str] = Field(default=None, max_length=32)
    taxonomy_sub: Optional[str] = Field(default=None, max_length=64)


class VoiceParseBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    language: Optional[str] = None


class TranslateBody(BaseModel):
    texts: List[str]
    target: str = "pt"


class PricingResolveBody(BaseModel):
    customerEmail: Optional[str] = None
    customerId: Optional[str] = None
    wooProductId: Optional[int] = None
    productId: Optional[str] = None
    basePriceCents: int = 0
    categoryIds: Optional[List[str]] = None
    quantity: Optional[int] = 1


class SavedCartItem(BaseModel):
    product_id: str
    title: str = ""
    brand: str = ""
    price: float = 0
    quantity: int = Field(ge=1)
    image: str = ""


class SavedCartUpsert(BaseModel):
    items: List[SavedCartItem]
    subtotal: float = 0


class EngagementItem(BaseModel):
    product_id: str = ""
    title: str = ""
    image: str = ""


class EngagementUpsert(BaseModel):
    """Wishlist + recently viewed from website or Expo app (for reminder emails)."""
    wishlist: Optional[List[EngagementItem]] = None
    viewed: Optional[List[EngagementItem]] = None


# ---------------- Auth utils ----------------
def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(pw: str, hashed: str) -> bool:
    try:
        if not pw or not hashed:
            return False
        return bcrypt.checkpw(pw.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


_LOGIN_PAD_HASH = ""


def _pad_locked_login(password: str) -> None:
    """Spend a password hash when the account is already locked, so a lock is not a fast answer."""
    global _LOGIN_PAD_HASH
    if not _LOGIN_PAD_HASH:
        _LOGIN_PAD_HASH = hash_password("timing-pad")
    verify_password(password or "", _LOGIN_PAD_HASH)


def _assert_account_lock(email: str, password: str, *, admin: bool) -> None:
    try:
        if admin:
            assert_admin_lockout(email)
        else:
            assert_login_lockout(email)
    except HTTPException as exc:
        if exc.status_code == 429:
            _pad_locked_login(password)
        raise


def create_token(email: str) -> str:
    from jwt_session import encode_access_token
    from security_hardening import user_session_revoke_cutoff

    issued_at = None
    cutoff = user_session_revoke_cutoff(email)
    if cutoff is not None and int(time.time()) <= float(cutoff):
        issued_at = datetime.fromtimestamp(int(float(cutoff)) + 1, tz=timezone.utc)
    return encode_access_token(
        email,
        secret=JWT_SECRET,
        algorithm=JWT_ALGORITHM,
        expire_minutes=ACCESS_TOKEN_EXPIRE_MINUTES,
        issued_at=issued_at,
    )


def _clerk_issuer() -> str:
    return (
        os.environ.get("CLERK_JWT_ISSUER", "").strip().rstrip("/")
        or "https://positive-perch-42.clerk.accounts.dev"
    )


def _clerk_issuer_candidates() -> list[str]:
    """Prefer the configured issuer, then known working Clerk hosts (custom domain TLS can break)."""
    primary = _clerk_issuer()
    fallbacks = [
        os.environ.get("CLERK_JWT_ISSUER_FALLBACK", "").strip().rstrip("/"),
        "https://positive-perch-42.clerk.accounts.dev",
    ]
    out: list[str] = []
    for host in [primary, *fallbacks]:
        if host and host not in out:
            out.append(host)
    return out


_jwks_cache: dict[str, tuple[float, dict]] = {}
_jwks_fail_until: dict[str, float] = {}
_JWKS_TTL_SEC = 3600.0
_JWKS_FAIL_COOLDOWN_SEC = 45.0


def _fetch_clerk_jwks() -> dict:
    """Fetch + cache Clerk JWKS. Circuit-break failed hosts so auth storms cannot pile up."""
    import requests

    now = time.time()
    last_exc: Exception | None = None
    for issuer in _clerk_issuer_candidates():
        cached = _jwks_cache.get(issuer)
        if cached and cached[0] > now:
            return cached[1]
        if now < _jwks_fail_until.get(issuer, 0):
            if cached:
                return cached[1]
            continue
        try:
            jwks_resp = requests.get(
                f"{issuer}/.well-known/jwks.json",
                timeout=5,
                headers={"User-Agent": "samphone-backend/1.0"},
            )
            jwks_resp.raise_for_status()
            jwks = jwks_resp.json()
            if not isinstance(jwks, dict) or not jwks.get("keys"):
                raise ValueError("JWKS missing keys")
            _jwks_cache[issuer] = (now + _JWKS_TTL_SEC, jwks)
            _jwks_fail_until.pop(issuer, None)
            return jwks
        except Exception as exc:
            last_exc = exc
            _jwks_fail_until[issuer] = now + _JWKS_FAIL_COOLDOWN_SEC
            if cached:
                return cached[1]
            continue
    raise safe_http_error(
        503,
        "Authentication service unavailable",
        last_exc or RuntimeError("Clerk JWKS unreachable"),
        log_msg="Clerk JWKS",
    )


def _try_acquire_bg_job_lock(name: str) -> bool:
    """Only one uvicorn worker should run catalog sync / title sync loops."""
    import fcntl

    lock_dir = ROOT_DIR / ".cache"
    try:
        lock_dir.mkdir(parents=True, exist_ok=True)
        fh = open(lock_dir / f"{name}.lock", "a+", encoding="utf-8")
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        fh.seek(0)
        fh.truncate()
        fh.write(f"{os.getpid()}\n")
        fh.flush()
        globals()[f"_bg_lock_{name}"] = fh  # keep file handle open for process life
        return True
    except OSError:
        return False


def _clerk_secret() -> str:
    secret = os.environ.get("CLERK_SECRET_KEY", "").strip()
    if not secret:
        raise HTTPException(status_code=503, detail="CLERK_SECRET_KEY not configured")
    return secret


def _clerk_headers() -> dict:
    return {
        "Authorization": f"Bearer {_clerk_secret()}",
        "User-Agent": "samphone-backend/1.0",
        "Content-Type": "application/json",
    }


def _clerk_find_users_by_email(email: str) -> list:
    import requests

    email = (email or "").strip().lower()
    if not email or "@" not in email:
        return []
    resp = requests.get(
        "https://api.clerk.com/v1/users",
        headers=_clerk_headers(),
        params={"email_address": [email], "limit": 10},
        timeout=15,
    )
    if resp.status_code >= 400:
        raise HTTPException(status_code=503, detail="Clerk user lookup failed")
    data = resp.json()
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("data"), list):
        return data["data"]
    return []


async def _mark_and_sync_clerk_password(email: str, password: str) -> None:
    """Keep Clerk password in sync after an app password reset. Failures stay pending."""
    from session_security import set_clerk_sync_pending

    try:
        await set_clerk_sync_pending(email, data_store=data_store, db=db, pending=True)
    except Exception as exc:
        logger.warning("Clerk sync pending flag failed for %s: %s", email, exc)
    user = await data_store.find_user(email, db) or {"email": email, "clerkPasswordSyncPending": True}
    await _sync_clerk_password_if_pending(user, password)


async def _sync_clerk_password_if_pending(user: dict, password: str) -> None:
    from session_security import set_clerk_sync_pending

    email = str((user or {}).get("email") or "").strip().lower()
    pending = bool((user or {}).get("clerkPasswordSyncPending") or (user or {}).get("clerk_password_sync_pending"))
    if not email or not pending:
        return
    if not os.environ.get("CLERK_SECRET_KEY"):
        return
    try:
        import requests

        synced = False
        for row in _clerk_find_users_by_email(email) or []:
            uid = str(row.get("id") or "").strip()
            if not uid:
                continue
            resp = requests.patch(
                f"https://api.clerk.com/v1/users/{uid}",
                headers=_clerk_headers(),
                json={"password": password},
                timeout=15,
            )
            if resp.status_code < 400:
                synced = True
        if synced:
            await set_clerk_sync_pending(email, data_store=data_store, db=db, pending=False)
    except Exception as exc:
        logger.debug("Clerk sync deferred: %s", exc)


def _clerk_delete_users_by_email(email: str) -> int:
    """Best-effort Clerk user delete for GDPR account removal."""
    import requests

    users = _clerk_find_users_by_email(email)
    deleted = 0
    for row in users:
        uid = (row.get("id") or "").strip()
        if not uid:
            continue
        resp = requests.delete(
            f"https://api.clerk.com/v1/users/{uid}",
            headers=_clerk_headers(),
            timeout=15,
        )
        if resp.status_code < 400 or resp.status_code == 404:
            deleted += 1
        else:
            logger.warning("Clerk delete user %s failed: HTTP %s", uid, resp.status_code)
    return deleted


def _clerk_email_from_user(clerk_user: dict) -> tuple[str, bool]:
    """Return (primary_email, email_ownership_verified) from Clerk user payload."""
    import email_verification as ev

    return ev.parse_clerk_email_ownership(clerk_user)


def _clerk_phone_from_user(clerk_user: dict) -> str:
    phones = clerk_user.get("phone_numbers") or []
    primary_phone_id = clerk_user.get("primary_phone_number_id")
    phone = ""
    for row in phones:
        if not isinstance(row, dict):
            continue
        num = (row.get("phone_number") or "").strip()
        if row.get("id") == primary_phone_id or not phone:
            phone = num
            if row.get("id") == primary_phone_id:
                break
    return phone


def _clerk_admin_row(clerk_user: dict) -> Optional[dict]:
    email, _verified = _clerk_email_from_user(clerk_user)
    phone = _clerk_phone_from_user(clerk_user)
    if not email:
        digits = "".join(ch for ch in phone if ch.isdigit())
        email = f"{digits}@phone.users.samphone.cloud" if digits else ""
    if not email:
        return None
    unsafe = clerk_user.get("unsafe_metadata") if isinstance(clerk_user.get("unsafe_metadata"), dict) else {}
    public = clerk_user.get("public_metadata") if isinstance(clerk_user.get("public_metadata"), dict) else {}
    account = str(
        unsafe.get("accountType")
        or unsafe.get("account_type")
        or public.get("accountType")
        or public.get("account_type")
        or ""
    ).strip().lower()
    first = (clerk_user.get("first_name") or "").strip()
    last = (clerk_user.get("last_name") or "").strip()
    name = f"{first} {last}".strip() or email.split("@")[0]
    business_name = str(unsafe.get("businessName") or unsafe.get("business_name") or "")
    vat_number = str(unsafe.get("vatNumber") or unsafe.get("vat_number") or "")
    meta_status = str(
        unsafe.get("wholesaleStatus") or unsafe.get("wholesale_status") or ""
    ).strip().lower()
    from wholesale import match_temporary_clerk_b2c

    guest = match_temporary_clerk_b2c(email=email, phone=phone)
    if guest:
        account = "b2c"
        business_name = ""
        vat_number = ""
        meta_status = ""
        # Stage 2B: never remap admin-list identity onto a different inbox.
        if guest.get("name") and not (first or last):
            name = str(guest["name"])
    elif account not in {"b2b", "b2c"}:
        if business_name or vat_number or meta_status in {
            "pending",
            "approved",
            "rejected",
            "suspended",
        }:
            account = "b2b"
        else:
            account = "b2c"
    created = clerk_user.get("created_at")
    created_iso = ""
    if isinstance(created, (int, float)) and created > 0:
        created_iso = datetime.fromtimestamp(float(created) / 1000.0, tz=timezone.utc).isoformat()
    wholesale_status = None
    if account == "b2b":
        wholesale_status = meta_status if meta_status in {
            "pending",
            "approved",
            "rejected",
            "suspended",
        } else "pending"
    return {
        "id": clerk_user.get("id") or email,
        "clerk_id": clerk_user.get("id"),
        "email": email,
        "name": name,
        "phone": phone or str(unsafe.get("phone") or ""),
        "role": "customer",
        "accountType": account,
        "businessName": business_name,
        "vatNumber": vat_number,
        "wholesaleStatus": wholesale_status,
        "isWholesale": wholesale_status == "approved",
        "source": "clerk",
        "created_at": created_iso,
        "createdAt": created_iso,
    }


_clerk_users_disabled_until = 0.0
_CLERK_USERS_DISABLE_SEC = 300.0
_admin_users_list_cache: tuple[float, list] | None = None
_ADMIN_USERS_LIST_TTL = 30.0


def _clerk_list_admin_users(max_users: int = 1500) -> list[dict]:
    """Best-effort Clerk directory merge. Fail fast — never block the admin panel."""
    import time as _time

    import requests

    global _clerk_users_disabled_until
    now = _time.monotonic()
    if now < _clerk_users_disabled_until:
        return []
    secret = os.environ.get("CLERK_SECRET_KEY", "").strip()
    if not secret:
        return []
    out: list[dict] = []
    offset = 0
    page = 100
    while len(out) < max_users:
        try:
            resp = requests.get(
                "https://api.clerk.com/v1/users",
                headers=_clerk_headers(),
                params={"limit": page, "offset": offset, "order_by": "-created_at"},
                timeout=3,
            )
        except Exception:
            logger.warning("Clerk list users failed; skipping for %ss", int(_CLERK_USERS_DISABLE_SEC))
            _clerk_users_disabled_until = _time.monotonic() + _CLERK_USERS_DISABLE_SEC
            break
        if resp.status_code >= 400:
            logger.warning(
                "Clerk list users HTTP %s: %s — skipping for %ss",
                resp.status_code,
                (resp.text or "")[:240],
                int(_CLERK_USERS_DISABLE_SEC),
            )
            # 401/403/404 mean the Backend API key cannot list users — stop hammering.
            if resp.status_code in {401, 403, 404}:
                _clerk_users_disabled_until = _time.monotonic() + _CLERK_USERS_DISABLE_SEC
            break
        raw = resp.json()
        if isinstance(raw, list):
            batch = raw
        elif isinstance(raw, dict):
            nested = raw.get("data") or raw.get("users") or raw.get("items")
            batch = nested if isinstance(nested, list) else []
        else:
            batch = []
        if not batch:
            break
        for cu in batch:
            if isinstance(cu, dict):
                row = _clerk_admin_row(cu)
                if row:
                    out.append(row)
        if len(batch) < page:
            break
        offset += page
    return out


def _merge_admin_users(app_users: list[dict], clerk_users: list[dict]) -> list[dict]:
    by_email: dict[str, dict] = {}
    for row in clerk_users:
        email = str(row.get("email") or "").strip().lower()
        if email:
            by_email[email] = dict(row)
    for row in app_users:
        merged = dict(row)
        email = str(merged.get("email") or "").strip().lower()
        if email and email in by_email:
            clerk = by_email[email]
            from wholesale import is_business_account

            merged.setdefault("clerk_id", clerk.get("clerk_id"))
            if is_business_account(merged) or is_business_account(clerk):
                merged["accountType"] = "b2b"
                merged["businessName"] = merged.get("businessName") or clerk.get("businessName") or ""
                merged["vatNumber"] = merged.get("vatNumber") or clerk.get("vatNumber") or ""
                merged["wholesaleStatus"] = merged.get("wholesaleStatus") or clerk.get("wholesaleStatus")
            elif not str(merged.get("accountType") or "").strip():
                merged["accountType"] = clerk.get("accountType") or "b2c"
            merged["source"] = merged.get("source") or "samphone.eu"
            by_email[email] = merged
        elif email:
            merged.setdefault("source", "samphone.eu")
            by_email[email] = merged
        else:
            merged.setdefault("source", "samphone.eu")
            by_email[str(merged.get("id") or len(by_email))] = merged
    rows = list(by_email.values())
    rows = [r for r in rows if not _is_placeholder_admin_user(r)]
    rows.sort(key=_admin_user_recency, reverse=True)
    return rows


def _admin_user_recency(row: dict) -> float:
    from datetime import datetime, timezone

    for key in ("createdAt", "created_at", "user_registered", "joinedAt", "date_created"):
        v = row.get(key)
        if v is None or v == "":
            continue
        if hasattr(v, "timestamp"):
            try:
                return float(v.timestamp())
            except Exception:
                pass
        s = str(v).strip()
        if not s:
            continue
        try:
            iso = s.replace("Z", "+00:00", 1) if s.endswith("Z") else s
            if " " in iso[:19] and "T" not in iso[:19]:
                iso = iso.replace(" ", "T", 1)
            dt = datetime.fromisoformat(iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except Exception:
            try:
                n = float(s)
                return n / 1000.0 if n > 1e12 else n
            except Exception:
                pass
    try:
        return float(int(row.get("wp_id") or 0))
    except Exception:
        return 0.0


def _is_placeholder_admin_user(row: dict) -> bool:
    email = str(row.get("email") or "").strip().lower()
    name = str(row.get("name") or "").strip().lower()
    login = str(row.get("login") or row.get("user_login") or "").strip().lower()
    if email.endswith(("@example.com", "@example.org", "@example.net", "@test.com", "@mailinator.com")):
        return True
    if name in {"example", "example user", "test user", "demo user", "sample user", "test"}:
        return True
    if login in {"example", "demo", "testuser", "test"}:
        return True
    return False


def _verify_clerk_session_token(token: str) -> dict:
    """Verify Clerk session JWT via JWKS, then load the user from Clerk Backend API."""
    import requests
    from jose import jwt as jose_jwt

    try:
        headers = jose_jwt.get_unverified_header(token)
    except Exception as exc:
        raise safe_http_error(401, "Invalid session", exc, log_msg="Clerk JWT header") from exc
    # App JWTs are HS256. Only RS256 + kid tokens are Clerk sessions — skip JWKS otherwise.
    if str(headers.get("alg") or "").upper() != "RS256" or not headers.get("kid"):
        raise HTTPException(status_code=401, detail="Invalid token")

    jwks = _fetch_clerk_jwks()
    issuer_candidates = _clerk_issuer_candidates()
    try:
        kid = headers.get("kid")
        key = next((k for k in jwks.get("keys") or [] if k.get("kid") == kid), None)
        if not key:
            raise HTTPException(status_code=401, detail="Invalid Clerk token key")
        claims = None
        last_decode_exc: Exception | None = None
        # Audience: enforce when CLERK_JWT_AUDIENCE is configured (fail closed on mismatch).
        # When unset, keep verify_aud=False for Clerk session tokens that omit/vary aud.
        expected_aud = (os.environ.get("CLERK_JWT_AUDIENCE") or "").strip()
        decode_opts = {"verify_aud": bool(expected_aud)}
        for issuer in issuer_candidates:
            try:
                decode_kwargs: dict = {
                    "algorithms": ["RS256"],
                    "issuer": issuer,
                    "options": decode_opts,
                }
                if expected_aud:
                    decode_kwargs["audience"] = expected_aud
                claims = jose_jwt.decode(token, key, **decode_kwargs)
                break
            except Exception as exc:
                last_decode_exc = exc
                continue
        if claims is None:
            raise last_decode_exc or HTTPException(status_code=401, detail="Invalid session")
    except HTTPException:
        raise
    except Exception as exc:
        raise safe_http_error(401, "Invalid session", exc, log_msg="Clerk JWT decode") from exc

    user_id = (claims.get("sub") or "").strip()
    if not user_id:
        raise HTTPException(status_code=401, detail="Clerk token missing subject")

    secret = os.environ.get("CLERK_SECRET_KEY", "").strip()
    if not secret:
        raise HTTPException(status_code=503, detail="CLERK_SECRET_KEY not configured")

    try:
        user_resp = requests.get(
            f"https://api.clerk.com/v1/users/{user_id}",
            headers={
                "Authorization": f"Bearer {secret}",
                "User-Agent": "samphone-backend/1.0",
            },
            timeout=15,
        )
        if user_resp.status_code == 404:
            raise HTTPException(status_code=401, detail="Clerk user not found")
        user_resp.raise_for_status()
        clerk_user = user_resp.json()
    except HTTPException:
        raise
    except Exception as exc:
        raise safe_http_error(401, "Invalid session", exc, log_msg="Clerk user lookup") from exc

    email, email_verified = _clerk_email_from_user(clerk_user)
    phones = clerk_user.get("phone_numbers") or []
    primary_phone_id = clerk_user.get("primary_phone_number_id")
    phone = ""
    for row in phones:
        if not isinstance(row, dict):
            continue
        if row.get("id") == primary_phone_id or not phone:
            phone = (row.get("phone_number") or "").strip()
            if row.get("id") == primary_phone_id:
                break
    synthetic_phone_email = False
    if not email or "@" not in email:
        digits = "".join(ch for ch in phone if ch.isdigit())
        if digits:
            email = f"{digits}@phone.users.samphone.cloud"
            synthetic_phone_email = True
            email_verified = False
        else:
            raise HTTPException(status_code=400, detail="Clerk user has no email")

    first = (clerk_user.get("first_name") or "").strip()
    last = (clerk_user.get("last_name") or "").strip()
    full_name = f"{first} {last}".strip()
    unsafe = clerk_user.get("unsafe_metadata") or {}
    if not isinstance(unsafe, dict):
        unsafe = {}
    return {
        "email": email,
        "email_verified": bool(email_verified) and not synthetic_phone_email,
        "synthetic_phone_email": synthetic_phone_email,
        "name": full_name,
        "clerk_id": user_id,
        "sid": (claims.get("sid") or "").strip(),
        "unsafe_metadata": unsafe,
        "phone": phone,
    }


# One login-notification email per Clerk session id (logout → new session → new email).
_login_email_clerk_sids: dict[str, float] = {}
_LOGIN_EMAIL_SID_TTL_SEC = 7 * 24 * 3600
_LOGIN_EMAIL_NOSID_COOLDOWN_SEC = 3600


def _clerk_login_email_due(sid: str, email: str = "") -> bool:
    """Return True once per Clerk session so token refreshes do not spam the user."""
    now = time.time()
    stale = [k for k, ts in _login_email_clerk_sids.items() if now - ts > _LOGIN_EMAIL_SID_TTL_SEC]
    for k in stale:
        _login_email_clerk_sids.pop(k, None)
    key = (sid or "").strip()
    if not key:
        key = f"email:{(email or '').strip().lower()}"
        prev = _login_email_clerk_sids.get(key)
        if prev and now - prev < _LOGIN_EMAIL_NOSID_COOLDOWN_SEC:
            return False
        _login_email_clerk_sids[key] = now
        return True
    if key in _login_email_clerk_sids:
        return False
    _login_email_clerk_sids[key] = now
    return True


def _app_mysql_enabled() -> bool:
    return data_store.app_mysql_enabled()


async def _load_user_by_email(email: str) -> Optional[dict]:
    return await data_store.find_user(email, db)


async def _attach_active_discounts(user: Optional[dict]) -> Optional[dict]:
    """Attach active personal discounts for authenticated pricing only. Guests stay None."""
    if not user or not user.get("id"):
        return user
    try:
        rows = await data_store.list_active_user_discounts(user["id"], db)
    except Exception:
        rows = []
    out = dict(user)
    out["_active_discounts"] = rows
    return out


_admin_user_cache: dict[str, tuple[float, dict]] = {}
_ADMIN_USER_CACHE_TTL = 45.0
# Retained for compatibility with older comments/call sites. Authorization never
# trusts this cache: live DB role is required whenever the database is reachable.
_ADMIN_USER_CACHE_TTL_QUOTA = 900.0


def _is_mysql_quota_error(exc: BaseException) -> bool:
    msg = str(exc)
    return (
        "max_connections_per_hour" in msg
        or "1226" in msg
        or "connect paused after Hostinger" in msg
    )


def _admin_public_fallback(email: str, *, name: str = "Admin") -> dict:
    """Admin identity that does not need App MySQL (orders still load from live Woo)."""
    email_n = (email or "").strip().lower()
    public = _elevate_clerk_admin(
        {
            "id": f"admin:{email_n}",
            "email": email_n,
            "name": name or "Admin",
            "role": "admin",
            "accountType": "b2b",
            "isWholesale": True,
            "wholesaleStatus": "approved",
        }
    )
    return user_public_wholesale(public)


def _cache_admin_user(public: dict, *, ttl: float | None = None) -> dict:
    email_key = str(public.get("email") or "").strip().lower()
    if email_key and public.get("role") == "admin":
        _admin_user_cache[email_key] = (time.time(), public)
        if ttl is not None:
            # Stamp a synthetic longer TTL by backdating less aggressively — store
            # absolute expiry alongside via negative offset trick is messy; instead
            # callers use _ADMIN_USER_CACHE_TTL_QUOTA in the read path for quota hits.
            pass
    return public


def _email_from_access_token(token: str) -> str:
    """Accept Samphone app JWTs only.

    Stage 4B: Clerk RS256 session JWTs must not authorize API routes after app
    logout. Clients exchange a Clerk session via ``/auth/clerk-sync`` for an app JWT.
    """
    from jwt_session import decode_access_token, email_from_payload

    try:
        header = jwt.get_unverified_header(token)
    except Exception as header_exc:
        raise HTTPException(status_code=401, detail="Invalid token") from header_exc
    alg = str(header.get("alg") or "").upper()
    if alg == "RS256" or (header.get("kid") and alg != "HS256"):
        # Do not treat Clerk (or other asymmetric) tokens as app sessions.
        raise HTTPException(status_code=401, detail="Invalid token")
    payload = decode_access_token(token, secret=JWT_SECRET, algorithm=JWT_ALGORITHM)
    assert_token_not_revoked(payload)
    return email_from_payload(payload)


def _assert_user_not_suspended(user: Optional[dict]) -> None:
    """Reject suspended wholesale accounts even if a JWT/cache is still warm."""
    if not user:
        return
    if str(user.get("role") or "").strip().lower() == "admin":
        return
    status = str(user.get("wholesaleStatus") or "").strip().lower()
    if status == "suspended":
        raise HTTPException(status_code=403, detail="Account suspended")


def _clerk_sid_from_payload(clerk: dict) -> str:
    for key in ("sid", "session_id", "sessionId"):
        val = str(clerk.get(key) or "").strip()
        if val:
            return val
    return ""


async def get_current_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    if creds is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        email = _email_from_access_token(creds.credentials)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")
    if not email:
        raise HTTPException(status_code=401, detail="Invalid token")
    from session_security import (
        AUTH_DB_UNAVAILABLE_DETAIL,
        raise_if_session_security_pending,
        require_session_security_schema,
    )

    try:
        require_session_security_schema()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=AUTH_DB_UNAVAILABLE_DETAIL) from exc

    email_key = (email or "").strip().lower()
    try:
        user = await _load_user_by_email(email)
    except Exception as exc:
        # Fail closed: never grant cached/fallback admin when the database cannot
        # confirm the live role, pending flags, or account status.
        _admin_user_cache.pop(email_key, None)
        if _is_mysql_quota_error(exc):
            raise HTTPException(
                status_code=503,
                detail="Database temporarily unavailable (Hostinger hourly connection quota). Try again later.",
            ) from exc
        raise HTTPException(status_code=503, detail=AUTH_DB_UNAVAILABLE_DETAIL) from exc
    if not user:
        if is_admin_email(email):
            from session_security import AUTH_DB_UNAVAILABLE_DETAIL

            try:
                pwd_hash = hash_password(ADMIN_PASSWORD or secrets.token_urlsafe(24))
                user = await data_store.seed_admin_user(email, pwd_hash, db)
            except Exception as exc:
                raise HTTPException(status_code=503, detail=AUTH_DB_UNAVAILABLE_DETAIL) from exc
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
    from session_security import raise_if_session_security_pending

    raise_if_session_security_pending(user)
    _assert_user_not_suspended(user)
    public = user_public_wholesale(user)
    if is_admin_email(email):
        public = _elevate_clerk_admin({**public, "email": email})
    # Admin polls don't need personal-discount lookups (extra MySQL round-trips).
    if public.get("role") == "admin":
        return _cache_admin_user(public)
    _admin_user_cache.pop(email_key, None)
    _assert_user_not_suspended(public)
    return await _attach_active_discounts(public)


async def get_optional_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """Never fail the request — bad/expired JWT or DB blips fall back to public catalog."""
    if creds is None:
        return None
    try:
        from jwt_session import decode_access_token, email_from_payload

        payload = decode_access_token(
            creds.credentials, secret=JWT_SECRET, algorithm=JWT_ALGORITHM
        )
        assert_token_not_revoked(payload)
        email = email_from_payload(payload)
    except Exception:
        return None
    if not email:
        return None
    try:
        user = await _load_user_by_email(email)
        if not user:
            return None
        from session_security import is_session_security_pending

        if is_session_security_pending(user):
            return None
        return await _attach_active_discounts(user_public_wholesale(user))
    except Exception as exc:
        logger.warning("get_optional_user failed for %s: %s", email, exc)
        return None


async def require_wholesale_approval(current=Depends(get_current_user)):
    if not is_wholesale_approved(current):
        raise HTTPException(status_code=403, detail="Wholesale approval required")
    return current


async def get_current_admin(current=Depends(get_current_user)):
    if current.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return current


def user_public(user: dict) -> dict:
    return user_public_wholesale(user)


# ---------------- Auth routes ----------------
def _send_welcome_email_task(user: dict) -> None:
    try:
        from email_service import send_welcome_email

        send_welcome_email(user)
    except Exception as exc:
        logger.warning("Welcome email failed for %s: %s", user.get("email"), exc)


def _send_wholesale_pending_email_task(user: dict) -> None:
    try:
        from email_service import send_wholesale_pending_email

        send_wholesale_pending_email(user)
    except Exception as exc:
        logger.warning("Wholesale pending email failed for %s: %s", user.get("email"), exc)


def _notify_admin_wholesale_pending(user_or_email) -> None:
    """Push a wholesale approval alert into the admin notifications feed + device push."""
    if isinstance(user_or_email, dict):
        user = user_or_email
        email = (user.get("email") or "").strip().lower()
        name = (user.get("name") or "").strip()
        business = (user.get("businessName") or user.get("business_name") or "").strip()
        who = business or name or email or "Someone"
        msg = f"{who} applied for a business account ({email}) — review in Wholesale"
    else:
        email = (user_or_email or "").strip().lower()
        msg = f"Business signup awaiting approval: {email}"
        who = email or "Someone"
    try:
        if _app_mysql_enabled():
            get_app_db().add_admin_notification("wholesale_request", msg)
        elif USE_MEMORY:
            memory_store.add_admin_notification("wholesale_request", msg)
    except Exception:
        logger.debug("Could not add admin wholesale notification for %s", email, exc_info=True)

    # Best-effort device push (sync wrapper — fire-and-forget via thread).
    try:
        import threading
        from notify import push_admin_alert

        def _run():
            import asyncio

            try:
                asyncio.run(
                    push_admin_alert(
                        "wholesale_request",
                        "Business application",
                        msg,
                        data={"route": "/admin/wholesale"},
                    )
                )
            except Exception:
                logger.debug("Admin push failed", exc_info=True)

        threading.Thread(target=_run, daemon=True).start()
    except Exception:
        logger.debug("Could not schedule admin push", exc_info=True)


def _send_admin_signup_email_task(user: dict) -> None:
    try:
        from email_service import send_admin_signup_email

        send_admin_signup_email(user)
    except Exception as exc:
        logger.warning("Admin signup email failed for %s: %s", user.get("email"), exc)


def _send_admin_business_application_email_task(user: dict) -> None:
    try:
        from email_service import send_admin_business_application_email

        ok = send_admin_business_application_email(user)
        if not ok:
            logger.warning(
                "Admin business-application email did not send for %s",
                user.get("email"),
            )
    except Exception as exc:
        logger.warning("Admin business-application email failed for %s: %s", user.get("email"), exc)


def _alert_admins_of_business_application(
    background_tasks: BackgroundTasks,
    user: dict,
    *,
    in_app: bool = True,
) -> None:
    """Email samphone.pt@gmail.com + optional in-app admin notification."""
    if user.get("role") == "admin":
        return
    background_tasks.add_task(_send_admin_business_application_email_task, dict(user))
    if in_app:
        _notify_admin_wholesale_pending(user)


def _send_wholesale_decision_email_task(user: dict, *, approved: bool, reason: str = "") -> None:
    try:
        from email_service import send_wholesale_decision_email

        send_wholesale_decision_email(user, approved=approved, reason=reason)
    except Exception as exc:
        logger.warning("Wholesale decision email failed for %s: %s", user.get("email"), exc)


def _send_login_email_task(user: dict) -> None:
    try:
        from email_service import send_login_email

        send_login_email(user)
    except Exception as exc:
        logger.warning("Login email failed for %s: %s", user.get("email"), exc)


def _is_business_signup(body: UserCreate) -> bool:
    account = (body.account_type or "").strip().lower()
    # Personal accounts may store a NIF. That must not open a B2B application.
    if account == "b2c":
        return False
    return account == "b2b" or bool((body.business_name or "").strip() or (body.vat_number or "").strip())


async def _run_vat_verification(
    vat_raw: str,
    *,
    user_id: str = "",
    call_vies: bool = True,
    source: str = "api",
    claim_lock: bool = False,
) -> "object":
    """Format/checksum (+ VIES) and persist an audit event. Never grants wholesale."""
    import vat_verification as vv

    dups: list[str] = []
    parse = vv.parse_and_validate_format(vat_raw)
    locked = False
    try:
        if claim_lock and parse.normalized and parse.format_valid:
            vv.acquire_vat_claim_lock(parse.normalized)
            locked = True
        if parse.normalized:
            others = await data_store.find_users_by_vat_normalized(
                parse.normalized, exclude_user_id=user_id, mongo_db=db
            )
            dups = [str(u.get("id") or "") for u in others if u.get("id")]
        result = vv.verify_vat(
            vat_raw,
            user_id=user_id,
            duplicate_user_ids=dups,
            call_vies=call_vies,
            source=source,
        )
        try:
            for ev in vv.peek_audit_events()[-5:]:
                if ev.get("vat_normalized") == result.parse.normalized or ev.get("event_type") in {
                    "concurrent_claim_blocked",
                    "admin_override_approve",
                }:
                    await data_store.insert_vat_verification_event(
                        {**ev, "user_id": user_id or ev.get("user_id")}, mongo_db=db
                    )
        except Exception as exc:
            logger.warning("VAT audit persist skipped: %s", type(exc).__name__)
        return result
    finally:
        if locked and parse.normalized:
            vv.release_vat_claim_lock(parse.normalized)


def _build_user_from_register(body: UserCreate) -> dict:
    has_business = _is_business_signup(body)
    user = {
        "id": str(uuid.uuid4()),
        "email": body.email.lower(),
        "name": body.name or body.email.split("@")[0],
        "hashed_password": hash_password(body.password),
        "role": "customer",
        "created_at": datetime.now(timezone.utc).isoformat(),
        **default_wholesale_user_fields(),
        "accountType": "b2b" if has_business else "b2c",
        "businessName": (body.business_name or "").strip(),
        "vatNumber": (body.vat_number or "").strip(),
        "companyAddress": (body.company_address or "").strip(),
        "businessType": (body.business_type or "").strip(),
        "phone": (body.phone or "").strip(),
        "address": (body.address or "").strip(),
        "city": (body.city or "").strip(),
        "postal_code": (body.postal_code or "").strip(),
        "country": (body.country or "").strip(),
        "language": normalize_language(body.language),
        "source": "samphone.eu",
        # Stage 2: new registrations must prove inbox ownership before JWT.
        "emailVerified": False,
        "emailVerifiedAt": None,
    }
    if has_business:
        user["accountType"] = "b2b"
        user["isWholesale"] = False
        user["wholesaleStatus"] = "pending"
    else:
        user["accountType"] = "b2c"
        user["wholesaleStatus"] = None
        user["isWholesale"] = False
    elevated = _elevate_clerk_admin(user)
    if elevated.get("role") == "admin":
        elevated["emailVerified"] = True
        elevated["emailVerifiedAt"] = datetime.now(timezone.utc).isoformat()
    return elevated


_session_recovery_locks: dict[str, asyncio.Lock] = {}


def _session_recovery_lock(email: str) -> asyncio.Lock:
    key = (email or "").strip().lower()
    lock = _session_recovery_locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _session_recovery_locks[key] = lock
    return lock


async def _recover_session_security_after_password(email: str, user: dict) -> dict:
    """After password proof: revoke sessions, then clear pending. Fail closed."""
    from session_security import (
        clear_session_security_pending,
        is_session_security_pending,
    )

    if not user or not is_session_security_pending(user):
        return user
    async with _session_recovery_lock(email):
        current = await data_store.find_user(email, db) or user
        if not is_session_security_pending(current):
            return current
        try:
            revoke_user_sessions(email)
        except HTTPException as exc:
            if exc.status_code == 503:
                raise HTTPException(
                    status_code=403,
                    detail=(
                        "Account temporarily locked while session security is recovered. "
                        "Try again shortly or POST /auth/session-security/recover."
                    ),
                ) from exc
            raise
        await clear_session_security_pending(email, data_store=data_store, db=db)
        refreshed = await data_store.find_user(email, db)
        if refreshed:
            return refreshed
        return {
            **current,
            "sessionSecurityPending": False,
            "session_security_pending": False,
        }


def _issue_app_jwt_or_mfa(
    user: dict,
    background_tasks: Optional[BackgroundTasks] = None,
    *,
    clerk_sid: str = "",
    public_user: Optional[dict] = None,
) -> dict:
    """Mint an app JWT, or an MFA challenge when login MFA is required.

    Stage 4D: every privileged (admin) mint path must go through this helper so
    registration / elevation / verify-email cannot skip MFA.
    """
    import mfa as mfa_mod
    from session_security import raise_if_pending_blocks_login

    raise_if_pending_blocks_login(user)
    if mfa_mod.login_mfa_required(user):
        if background_tasks is None:
            raise HTTPException(status_code=400, detail="MFA required")
        return mfa_mod.issue_challenge(str(user.get("email") or ""), background_tasks)
    email = str(user.get("email") or "").strip().lower()
    token = create_token(email)
    if clerk_sid:
        remember_clerk_session(email, clerk_sid)
    public = public_user if public_user is not None else user_public(user)
    if str(public.get("role") or "").strip().lower() == "admin":
        public = _cache_admin_user(public)
    return {"access_token": token, "user": public}


def _issue_app_token_or_verification(
    user: dict,
    background_tasks: Optional[BackgroundTasks] = None,
    *,
    clerk_sid: str = "",
) -> dict:
    """Issue JWT only when email ownership is established; otherwise start OTP challenge."""
    import email_verification as ev

    if ev.is_email_verified(user):
        return _issue_app_jwt_or_mfa(user, background_tasks, clerk_sid=clerk_sid)
    if background_tasks is not None:
        try:
            ev.issue_challenge(user["email"], background_tasks, force=True)
        except HTTPException as exc:
            if exc.status_code != 429:
                raise
    return ev.verification_pending_payload(user["email"], user_public(user))

async def _mark_email_verified(email: str) -> Optional[dict]:
    now = datetime.now(timezone.utc).isoformat()
    return await data_store.update_user(
        email,
        {"emailVerified": True, "emailVerifiedAt": now},
        db,
    )


def _queue_signup_emails(background_tasks: BackgroundTasks, user: dict, *, pending_notice: bool) -> None:
    if user.get("role") == "admin":
        return
    if pending_notice and (user.get("accountType") == "b2b" or user.get("wholesaleStatus") == "pending"):
        # Applicant confirmation + dedicated admin business-application email.
        background_tasks.add_task(_send_wholesale_pending_email_task, dict(user))
        background_tasks.add_task(_send_admin_business_application_email_task, dict(user))
    else:
        background_tasks.add_task(_send_welcome_email_task, dict(user))
        background_tasks.add_task(_send_admin_signup_email_task, dict(user))


def _reload_admin_credentials() -> tuple[str, str, set[str]]:
    """Re-read admin inbox/password from .env so login always matches the file on disk."""
    load_dotenv(ROOT_DIR / ".env", override=True)
    email = os.environ.get("ADMIN_EMAIL", "samphone.pt@gmail.com").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD", "").strip()
    return email, password, {email} if email else set()


ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_EMAILS = _reload_admin_credentials()
# Same inbox as ADMIN_EMAIL — kept for env compatibility; only ADMIN_EMAIL is the login.
CLERK_ADMIN_EMAIL = os.environ.get("CLERK_ADMIN_EMAIL", ADMIN_EMAIL).strip().lower() or ADMIN_EMAIL

if not ADMIN_PASSWORD:
    logging.getLogger(__name__).warning(
        "ADMIN_PASSWORD is not set — /auth/admin-login will reject all attempts"
    )


def is_admin_email(email: str | None) -> bool:
    return (email or "").strip().lower() in ADMIN_EMAILS


async def _admin_password_matches(email: str, password: str) -> bool:
    """ADMIN_PASSWORD env, or bcrypt hash on the seeded admin row."""
    pwd = (password or "").strip()
    if not pwd:
        return False
    if ADMIN_PASSWORD and pwd == ADMIN_PASSWORD:
        return True
    user = await data_store.find_user(email.strip().lower(), db)
    if user and user.get("hashed_password"):
        return verify_password(pwd, user["hashed_password"])
    return False


def _elevate_clerk_admin(user: dict) -> dict:
    """Elevate the allowlisted admin inbox to a full admin account."""
    if not is_admin_email(user.get("email")):
        return user
    user = dict(user)
    user["role"] = "admin"
    user["accountType"] = "b2b"
    user["isWholesale"] = True
    user["wholesaleStatus"] = "approved"
    if not (user.get("businessName") or "").strip():
        user["businessName"] = "Samphone"
    return user


@api_router.get("/security/public-config")
async def security_public_config():
    """Non-secret client config (reCAPTCHA site key, site-lock flag)."""
    from recaptcha import enabled as recaptcha_enabled, site_key_public

    lock_on = (os.environ.get("PRIVATE_PREVIEW") or "1").strip().lower() in {"1", "true", "yes"}
    # Prefer env; frontend also keeps PRIVATE_PREVIEW for UX bootstrapping
    return {
        "recaptcha_enabled": recaptcha_enabled(),
        "recaptcha_site_key": site_key_public() if recaptcha_enabled() else "",
        "site_lock_enabled": lock_on,
    }


@api_router.get("/shipping/dpd-pontos")
async def list_dpd_pontos(
    request: Request,
    address: str = "",
    postal_code: str = "",
    city: str = "",
    country: str = "PT",
    limit: int = 10,
    _user=Depends(get_current_user),
):
    """Nearby DPD Pickup (Ponto) locations for checkout selection."""
    rate_limit(request, "dpd_pontos", limit=30, window_sec=60)
    from integrations.dpd.pickup_points import search_pickup_points

    try:
        items = await search_pickup_points(
            address=(address or "").strip(),
            postal_code=(postal_code or "").strip(),
            city=(city or "").strip(),
            country=(country or "PT").strip() or "PT",
            limit=limit,
        )
    except Exception as exc:
        raise safe_http_error(
            502, "Could not load DPD Pickup points", exc, log_msg="dpd pontos"
        ) from exc
    return {"items": items, "count": len(items)}


@api_router.post("/preview/unlock")
async def preview_unlock(body: PreviewUnlockBody, request: Request):
    """Server-side white-cover unlock — password never ships in the JS bundle."""
    from recaptcha import verify_recaptcha

    reject_honeypot(body.website)
    # Tight limit + lockout: brute-force against the white cover.
    rate_limit(request, "preview_unlock", limit=8, window_sec=60)
    ip = client_ip(request)
    lock_key = f"preview:{ip}"
    login_lockout.assert_allowed(lock_key)
    await verify_recaptcha(body.recaptcha_token, request, action="preview_unlock")
    expected = (os.environ.get("SITE_LOCK_PASSWORD") or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="Site lock is not configured")
    import hmac as _hmac

    submitted = (body.password or "").strip()
    # Length check first — compare_digest requires equal-length inputs.
    password_ok = (
        0 < len(submitted) <= 200
        and len(submitted) == len(expected)
        and _hmac.compare_digest(submitted, expected)
    )
    if not password_ok:
        login_lockout.record_failure(lock_key)
        raise HTTPException(status_code=401, detail="Incorrect password")
    login_lockout.clear(lock_key)
    return {"ok": True, "unlocked": True}


@api_router.post("/auth/register")
async def register(body: UserCreate, request: Request, background_tasks: BackgroundTasks):
    from password_policy import validate_password_strength
    from recaptcha import verify_recaptcha

    reject_honeypot(body.website)
    await verify_recaptcha(body.recaptcha_token, request, action="register")
    email = normalize_login_identity(body.email)
    auth_attempt_limit(request, email, bucket="auth_register", per_account=5, per_ip=40)
    # Uniform reject message — do not distinguish reserved vs already-registered (enumeration).
    register_reject = "Unable to register with this email"
    if email == ADMIN_EMAIL:
        raise HTTPException(status_code=400, detail=register_reject)
    pw_err = validate_password_strength(body.password or "")
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)
    existing = await data_store.find_user(email, db)
    if existing:
        # Never overwrite password for an existing account (account-takeover vector).
        raise HTTPException(status_code=400, detail=register_reject)

    reserve_account_create(client_ip(request))
    user = _build_user_from_register(body)
    # Stage 3: validate VAT/NIF for B2B before entering the wholesale pending queue.
    if user.get("accountType") == "b2b" and (user.get("vatNumber") or "").strip():
        import vat_verification as vv

        vat_result = await _run_vat_verification(
            str(user.get("vatNumber") or ""),
            user_id=str(user.get("id") or ""),
            call_vies=True,
            source="register",
            claim_lock=True,
        )
        user.update(vv.user_fields_from_result(vat_result))
        if not vv.is_vat_strong_enough_for_pending(vat_result):
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "vat_verification_failed",
                    "message": vat_result.message or "Invalid VAT/NIF",
                    "vat": vat_result.to_public(),
                },
            )
        # Format-valid ≠ wholesale. Stay pending until admin approval.
        user["isWholesale"] = False
        if user.get("wholesaleStatus") != "pending":
            user["wholesaleStatus"] = "pending"
    await data_store.insert_user(user, db)
    pending_notice = user.get("role") != "admin" and (
        user.get("accountType") == "b2b" or user.get("wholesaleStatus") == "pending"
    )
    # Welcome / wholesale-pending mail after ownership is proven (verify-email).
    # Stage 2: never issue JWT until email ownership OTP succeeds (admins exempt from email OTP).
    # Stage 4D: admins are NOT exempt from MFA — never mint an admin app JWT here.
    if user.get("role") == "admin" or is_admin_email(user.get("email")):
        user = {**user, "role": "admin"}
        _queue_signup_emails(background_tasks, user, pending_notice=pending_notice)
        return _issue_app_jwt_or_mfa(user, background_tasks, public_user=user_public(user))
    import email_verification as ev

    try:
        ev.issue_challenge(user["email"], background_tasks, force=True)
    except HTTPException as exc:
        if exc.status_code != 429:
            raise
    return ev.verification_pending_payload(user["email"], user_public(user))

@api_router.post("/auth/login")
async def login(body: UserLogin, request: Request, background_tasks: BackgroundTasks):
    from recaptcha import verify_recaptcha

    global ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_EMAILS
    reject_honeypot(body.website)
    await verify_recaptcha(body.recaptcha_token, request, action="login")
    ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_EMAILS = _reload_admin_credentials()
    email = normalize_login_identity(body.email)
    from wholesale import match_temporary_clerk_b2c

    guest_login = match_temporary_clerk_b2c(email=email, phone="")
    password = body.password.strip()
    if is_admin_email(email):
        rate_limit(request, "auth_login_ip", limit=80, window_sec=60)
        _assert_account_lock(email, password, admin=True)
    elif guest_login:
        rate_limit(request, "auth_login_ip", limit=80, window_sec=60)
        _assert_account_lock(email, password, admin=False)
    else:
        auth_attempt_limit(request, email, bucket="auth_login", per_account=8, per_ip=80)
        _assert_account_lock(email, password, admin=False)

    # Single admin inbox — same credentials as /auth/admin-login.
    if email == ADMIN_EMAIL:
        if not admin_password_ok(email, password, ADMIN_EMAIL, ADMIN_PASSWORD or "") and not await _admin_password_matches(email, password):
            record_admin_failure(email, client_ip(request))
            raise HTTPException(status_code=400, detail=GENERIC_AUTH_FAILURE)
        clear_admin_lockout(email)
        from session_security import (
            AUTH_DB_UNAVAILABLE_DETAIL,
            raise_if_pending_blocks_login,
        )

        seed_pwd = ADMIN_PASSWORD or password
        try:
            user = await data_store.seed_admin_user(email, hash_password(seed_pwd), db)
        except Exception as exc:
            logger.warning("Admin seed on login deferred (DB): %s", exc)
            raise HTTPException(status_code=503, detail=AUTH_DB_UNAVAILABLE_DETAIL) from exc
        if not user:
            raise HTTPException(status_code=503, detail=AUTH_DB_UNAVAILABLE_DETAIL)
        user = {**user, "role": "admin", "email": email}
        raise_if_pending_blocks_login(user)
        background_tasks.add_task(_send_login_email_task, dict(user))
        # Stage 4B/4D: never issue an admin app JWT from /auth/login before MFA.
        return _issue_app_jwt_or_mfa(user, background_tasks, public_user=user_public(user))

    user = await data_store.find_user(email, db)
    authenticated = bool(user and verify_password(password, user["hashed_password"]))
    is_new_signup = False
    became_wholesale_pending = False

    # Existing WooCommerce / WordPress customers (wp_users) can sign in with
    # their website password without registering again in the app.
    if not authenticated:
        from wp_auth import authenticate_wp_user, wp_profile_to_app_user

        wp_profile = await asyncio.to_thread(authenticate_wp_user, email, password)
        if wp_profile:
            if (wp_profile.get("email") or "").strip().lower() != email:
                wp_profile = None
        if wp_profile:
            from wp_auth import _wp_account_classification

            bcrypt_hash = hash_password(password)
            account_type, um_status, um_approved = _wp_account_classification(wp_profile)
            if user:
                # Never overwrite app password from WP login (ATO / password-clobber vector).
                # Wholesale flags come only from PT approval sync below — not from WP login.
                updates: dict = {"source": "website"}
                if not (user.get("name") or "").strip():
                    updates["name"] = wp_profile.get("name") or user.get("name") or ""
                if not (user.get("phone") or "").strip() and wp_profile.get("phone"):
                    updates["phone"] = wp_profile["phone"]
                if wp_profile.get("businessName") and not (user.get("businessName") or "").strip():
                    updates["businessName"] = wp_profile.get("businessName") or ""
                if wp_profile.get("vatNumber") and not (user.get("vatNumber") or "").strip():
                    # Stage 3A: never copy an unverified WP VAT onto a business account
                    # without format/VIES checks; personal NIF may be stored normalized only.
                    import vat_verification as vv

                    wp_vat = str(wp_profile.get("vatNumber") or "").strip()
                    if str(user.get("accountType") or "").lower() == "b2b" or bool(
                        user.get("businessName") or wp_profile.get("businessName")
                    ):
                        vat_result = await _run_vat_verification(
                            wp_vat,
                            user_id=str(user.get("id") or ""),
                            call_vies=True,
                            source="wp_login",
                            claim_lock=True,
                        )
                        if vv.is_vat_strong_enough_for_pending(vat_result):
                            updates.update(vv.user_fields_from_result(vat_result))
                        else:
                            log_security_event(
                                "wp_vat_rejected",
                                user_id=user.get("id"),
                                status=vat_result.status,
                            )
                    else:
                        parse = vv.parse_and_validate_format(wp_vat)
                        updates["vatNumber"] = parse.normalized or wp_vat
                        updates["vatNormalized"] = parse.normalized
                        updates["vatVerificationStatus"] = (
                            vv.STATUS_FORMAT_VALID if parse.format_valid else vv.STATUS_FORMAT_INVALID
                        )
                if len(updates) > 1:
                    user = await data_store.update_user(email, updates, db) or {**user, **updates}
            else:
                user = wp_profile_to_app_user(wp_profile, hashed_password=bcrypt_hash)
                user["email"] = email
                await data_store.insert_user(user, db)
                user = await data_store.find_user(user["email"], db) or user
                is_new_signup = True
                if (user.get("wholesaleStatus") or "").strip().lower() == "pending":
                    became_wholesale_pending = True
            authenticated = True

    if not authenticated or not user:
        record_login_failure(email, client_ip(request))
        raise HTTPException(status_code=400, detail=GENERIC_AUTH_FAILURE)

    if (user.get("role") or "") != "admin":
        try:
            from wp_auth import pt_account_for_email

            pt_account = await asyncio.to_thread(pt_account_for_email, user.get("email") or email)
        except Exception:
            logger.warning("Could not read samphone.pt approval during login", exc_info=True)
            pt_account = None
        if pt_account:
            account_type, um_status, um_approved = pt_account
            current_status = str(user.get("wholesaleStatus") or "").strip().lower() or None
            eu_approved = current_status == "approved" or bool(user.get("isWholesale"))
            # Promote PT approved onto EU; never demote an EU admin approval.
            if eu_approved:
                pass
            elif um_approved and um_status == "approved":
                updates = {
                    "accountType": account_type or "b2b",
                    "wholesaleStatus": "approved",
                    "isWholesale": True,
                    "source": "website",
                }
                user = await data_store.update_user(email, updates, db) or {**user, **updates}
            elif (
                (user.get("accountType") or "") != account_type
                or current_status != (um_status or None)
                or bool(user.get("isWholesale")) != bool(um_approved)
            ) and not eu_approved:
                updates = {
                    "accountType": account_type,
                    "wholesaleStatus": um_status or None,
                    "isWholesale": um_approved,
                    "source": "website",
                }
                user = await data_store.update_user(email, updates, db) or {**user, **updates}

    clear_login_lockout(email)

    # Durable session-security recovery: password proven → revoke → clear pending.
    from session_security import (
        is_clerk_sync_pending,
        set_clerk_sync_pending,
    )

    user = await _recover_session_security_after_password(email, user)

    if is_clerk_sync_pending(user):
        try:
            import requests

            synced = False
            for row in _clerk_find_users_by_email(email) or []:
                uid = str(row.get("id") or "").strip()
                if not uid:
                    continue
                resp = requests.patch(
                    f"https://api.clerk.com/v1/users/{uid}",
                    headers=_clerk_headers(),
                    json={"password": password},
                    timeout=15,
                )
                if resp.status_code < 400:
                    synced = True
            if synced:
                await set_clerk_sync_pending(email, data_store=data_store, db=db, pending=False)
                user = await data_store.find_user(email, db) or user
        except Exception as exc:
            logger.debug("Clerk sync on login deferred: %s", exc)

    elevated = _elevate_clerk_admin(user)
    if elevated.get("role") != user.get("role") or elevated.get("wholesaleStatus") != user.get("wholesaleStatus"):
        user = await data_store.update_user(
            email,
            {
                "role": elevated.get("role"),
                "accountType": elevated.get("accountType"),
                "isWholesale": elevated.get("isWholesale"),
                "wholesaleStatus": elevated.get("wholesaleStatus"),
                "businessName": elevated.get("businessName"),
            },
            db,
        ) or elevated
    else:
        user = elevated

    if is_new_signup and user.get("role") != "admin":
        pending_notice = user.get("accountType") == "b2b" or user.get("wholesaleStatus") == "pending"
        _queue_signup_emails(background_tasks, user, pending_notice=pending_notice)
    elif became_wholesale_pending and user.get("role") != "admin":
        _queue_signup_emails(background_tasks, user, pending_notice=True)
        _notify_admin_wholesale_pending(user)
    else:
        background_tasks.add_task(_send_login_email_task, dict(user))
    import mfa as mfa_mod

    if mfa_mod.login_mfa_required(user):
        return mfa_mod.issue_challenge(user["email"], background_tasks)
    return _issue_app_token_or_verification(user, background_tasks)


class EmailVerifyBody(BaseModel):
    email: str
    code: str


class EmailResendBody(BaseModel):
    email: str


@api_router.post("/auth/verify-email")
async def verify_email(body: EmailVerifyBody, request: Request, background_tasks: BackgroundTasks):
    """Consume one-time email OTP and issue application JWT. Never grants wholesale."""
    import email_verification as ev

    email = normalize_login_identity(body.email)
    auth_attempt_limit(request, email, bucket="auth_verify_email", per_account=10, per_ip=40)
    verified_email = ev.verify_code(email, body.code)
    user = await data_store.find_user(verified_email, db)
    if not user:
        # Enumeration-safe: treat as invalid code outcome.
        raise HTTPException(status_code=400, detail="Invalid verification code")
    user = await _mark_email_verified(verified_email) or {
        **user,
        "emailVerified": True,
        "emailVerifiedAt": datetime.now(timezone.utc).isoformat(),
    }
    user = _elevate_clerk_admin(user)
    pending_notice = user.get("role") != "admin" and (
        user.get("accountType") == "b2b" or user.get("wholesaleStatus") == "pending"
    )
    if user.get("role") != "admin":
        _queue_signup_emails(background_tasks, user, pending_notice=pending_notice)
    # Wholesale remains gated by wholesaleStatus — email verify does not change it.
    # Stage 4D: admin elevation after verify still requires MFA before app JWT.
    return _issue_app_jwt_or_mfa(user, background_tasks, public_user=user_public(user))


@api_router.post("/auth/resend-verification")
async def resend_email_verification(
    body: EmailResendBody, request: Request, background_tasks: BackgroundTasks
):
    """Enumeration-safe resend: always ok=true; only sends for known unverified accounts."""
    import email_verification as ev

    email = normalize_login_identity(body.email)
    auth_attempt_limit(request, email, bucket="auth_resend_verify", per_account=5, per_ip=20)
    user = await data_store.find_user(email, db)
    if user and not ev.is_email_verified(user):
        try:
            ev.issue_challenge(email, background_tasks, force=False)
        except HTTPException as exc:
            if exc.status_code == 429:
                raise
            # Swallow other errors for enumeration safety.
            logger.debug("resend verification deferred: %s", exc)
    return {"ok": True}


@api_router.post("/auth/admin-login")
async def admin_login(body: UserLogin, request: Request, background_tasks: BackgroundTasks):
    """Dedicated admin login — password from ADMIN_PASSWORD env only."""
    global ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_EMAILS
    from recaptcha import verify_recaptcha

    reject_honeypot(body.website)
    await verify_recaptcha(body.recaptcha_token, request, action="login")
    ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_EMAILS = _reload_admin_credentials()
    email = normalize_login_identity(body.email)
    password = body.password.strip()
    rate_limit(request, "auth_admin_login_ip", limit=80, window_sec=60)
    if not is_admin_email(email):
        auth_attempt_limit(request, email, bucket="auth_admin_login", per_account=12, per_ip=40)
    _assert_account_lock(email, password, admin=True)
    if not admin_password_ok(email, password, ADMIN_EMAIL, ADMIN_PASSWORD or "") and not await _admin_password_matches(email, password):
        record_admin_failure(email, client_ip(request))
        raise HTTPException(status_code=400, detail=GENERIC_AUTH_FAILURE)
    clear_admin_lockout(email)
    from session_security import (
        AUTH_DB_UNAVAILABLE_DETAIL,
        raise_if_pending_blocks_login,
    )

    try:
        seed_pwd = ADMIN_PASSWORD or password.strip()
        user = await data_store.seed_admin_user(email, hash_password(seed_pwd), db)
    except Exception as exc:
        logger.warning("Admin seed on admin-login deferred (DB): %s", exc)
        raise HTTPException(status_code=503, detail=AUTH_DB_UNAVAILABLE_DETAIL) from exc
    if not user:
        raise HTTPException(status_code=503, detail=AUTH_DB_UNAVAILABLE_DETAIL)
    user = {**user, "role": "admin", "email": email}
    raise_if_pending_blocks_login(user)
    return _issue_app_jwt_or_mfa(user, background_tasks, public_user=user_public(user))


@api_router.post("/auth/clerk-sync")
async def clerk_sync(body: ClerkSyncBody, request: Request, background_tasks: BackgroundTasks):
    """
    Verify Clerk session JWT and issue an app JWT so product APIs apply business pricing.
    Creates / upgrades the app user as B2B when Clerk metadata (or body) says business.
    Allowlisted ADMIN_EMAIL becomes a full admin session (Google / Clerk password OK).

    Stage 2B: guest allowlist never remaps Clerk email onto another Samphone inbox.
    """
    global ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_EMAILS
    rate_limit(request, "auth_clerk_sync", limit=120, window_sec=60)
    clerk = _verify_clerk_session_token(body.clerk_token.strip())
    clerk_sid = _clerk_sid_from_payload(clerk)
    # Stage 4B: a Clerk sid marked at app logout cannot mint a new app JWT.
    if clerk_sid:
        assert_clerk_session_not_revoked(clerk_sid)
    import email_verification as ev
    import clerk_account_linking as cal

    decision = cal.resolve_link_identity(
        clerk,
        body_email=body.email or "",
        body_phone=str(body.phone or ""),
    )
    email = decision.account_email
    ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_EMAILS = _reload_admin_credentials()

    cal.acquire_link_lock(decision.clerk_id, email)
    try:
        # Allowlisted admin inbox — Clerk already verified the email (incl. Google OAuth).
        if is_admin_email(email):
            from session_security import (
                AUTH_DB_UNAVAILABLE_DETAIL,
                raise_if_pending_blocks_login,
            )

            pwd_hash = hash_password(ADMIN_PASSWORD or secrets.token_urlsafe(24))
            try:
                user = await data_store.seed_admin_user(email, pwd_hash, db)
            except Exception as exc:
                logger.warning("Admin seed via clerk-sync deferred for %s: %s", email, exc)
                raise HTTPException(status_code=503, detail=AUTH_DB_UNAVAILABLE_DETAIL) from exc
            if not user:
                raise HTTPException(status_code=503, detail=AUTH_DB_UNAVAILABLE_DETAIL)
            # Refuse pending accounts before any clerk-sync mutation.
            raise_if_pending_blocks_login(user)
            user = {
                **user,
                "role": "admin",
                "email": email,
                "accountType": "b2b",
                "isWholesale": True,
                "wholesaleStatus": "approved",
                "name": (clerk.get("name") or user.get("name") or "Admin"),
            }
            try:
                user = await data_store.update_user(
                    email,
                    {
                        "role": "admin",
                        "accountType": "b2b",
                        "isWholesale": True,
                        "wholesaleStatus": "approved",
                        "name": user.get("name"),
                        **cal.clerk_id_user_update(decision),
                    },
                    db,
                ) or user
            except Exception:
                pass
            cal.assert_bindings_allow(decision, user)
            cal.bind_clerk_identity(decision)
            raise_if_pending_blocks_login(user)
            # Stage 4B/4D: Clerk admin sync cannot mint JWT before MFA.
            return _issue_app_jwt_or_mfa(
                user, background_tasks, clerk_sid=clerk_sid or "", public_user=user_public(user)
            )

        meta = clerk.get("unsafe_metadata") or {}
        if not isinstance(meta, dict):
            meta = {}
        verified_phone = str(clerk.get("phone") or "").strip()
        phone = (decision.guest_phone or body.phone or verified_phone or meta.get("phone") or "").strip()
        guest = decision.guest_b2c
        existing = await data_store.find_user(email, db)
        cal.assert_bindings_allow(decision, existing)
        if existing:
            from session_security import raise_if_pending_blocks_login as _raise_pending_before_mutate

            # Clerk sync is not password recovery and must not mutate a pending account.
            _raise_pending_before_mutate(existing)

        from wholesale import is_business_account, preserve_business_account_type

        if guest:
            account_type = "b2c"
            business_name = ""
            vat_number = ""
            business_type = ""
            has_business = False
            display_name = (
                (body.name or "").strip()
                or decision.guest_display_name
                or clerk.get("name")
                or email.split("@")[0]
            )
        else:
            raw_type = (
                body.account_type
                or meta.get("accountType")
                or meta.get("account_type")
                or ""
            )
            account_type = str(raw_type).strip().lower()
            if account_type not in {"b2b", "b2c"}:
                account_type = ""
            business_name = (body.business_name or meta.get("businessName") or "").strip()
            vat_number = (body.vat_number or meta.get("vatNumber") or "").strip()
            business_type = (body.business_type or meta.get("businessType") or "").strip()
            display_name = (
                (body.name or "").strip()
                or str(meta.get("displayName") or "").strip()
                or clerk.get("name")
                or email.split("@")[0]
            )
            # Existing B2B / pending dealers must never be rewritten as personal B2C.
            if existing and is_business_account(existing):
                account_type = "b2b"
            elif account_type != "b2c" and (
                account_type == "b2b" or business_name or vat_number
            ):
                account_type = "b2b"
            elif not account_type:
                account_type = "b2c"
            has_business = account_type == "b2b" or bool(business_name or (vat_number and account_type != "b2c"))

        send_pending = False
        is_new_signup = False
        if existing:
            updates: dict = {
                "name": display_name or existing.get("name") or email.split("@")[0],
                "phone": phone or existing.get("phone") or "",
                **cal.clerk_id_user_update(decision),
            }
            if (body.address or "").strip():
                updates["address"] = body.address.strip()
            if (body.city or "").strip():
                updates["city"] = body.city.strip()
            if (body.postal_code or "").strip():
                updates["postal_code"] = body.postal_code.strip()
            if (body.country or "").strip():
                updates["country"] = body.country.strip()
            if has_business:
                status = (existing.get("wholesaleStatus") or "").strip().lower()
                updates["accountType"] = "b2b"
                updates["businessName"] = business_name or existing.get("businessName") or ""
                updates["vatNumber"] = vat_number or existing.get("vatNumber") or ""
                updates["businessType"] = business_type or existing.get("businessType") or ""
                updates["companyAddress"] = (body.company_address or "").strip() or existing.get("companyAddress") or ""
                if status not in {"approved", "suspended"}:
                    updates["isWholesale"] = False
                    updates["wholesaleStatus"] = "pending"
                    send_pending = status != "pending"
                # Stage 3A: verify VAT when supplied / changed (normalized); never
                # auto-approve wholesale. Approved dealers changing VAT are demoted.
                vat_for_check = str(updates.get("vatNumber") or "").strip()
                prev_vat = str(existing.get("vatNumber") or "").strip()
                if vat_for_check:
                    import vat_verification as vv

                    vat_changed = not vv.vat_values_equal(prev_vat, vat_for_check)
                    missing_status = not (
                        existing.get("vatVerificationStatus") or existing.get("vat_verification_status")
                    )
                    if vat_changed or missing_status:
                        vat_result = await _run_vat_verification(
                            vat_for_check,
                            user_id=str(existing.get("id") or ""),
                            call_vies=True,
                            source="clerk_sync",
                            claim_lock=vat_changed,
                        )
                        if not vv.is_vat_strong_enough_for_pending(vat_result):
                            raise HTTPException(
                                status_code=400,
                                detail={
                                    "code": "vat_verification_failed",
                                    "message": vat_result.message or "Invalid VAT/NIF",
                                    "vat": vat_result.to_public(),
                                },
                            )
                        updates.update(vv.user_fields_from_result(vat_result))
                        if vat_changed and vv.wholesale_must_repend_on_vat_change(
                            existing, vat_for_check
                        ):
                            updates.update(vv.demote_wholesale_for_vat_change())
                            send_pending = True
                            log_security_event(
                                "vat_change_demoted_wholesale",
                                user_id=existing.get("id"),
                                source="clerk_sync",
                            )
                        elif status not in {"approved", "suspended"}:
                            # Never invent wholesale from VAT verification alone.
                            updates["isWholesale"] = False
            elif guest:
                updates.update(cal.guest_updates_for_existing(existing, decision))
            elif is_business_account(existing):
                # Repair wrongly stored B2C rows that still sit in the wholesale queue.
                updates["accountType"] = preserve_business_account_type(existing, "b2b")
                if not (existing.get("wholesaleStatus") or "").strip():
                    updates["wholesaleStatus"] = "pending"
                    updates["isWholesale"] = False
            elif vat_number:
                # Personal (non-business) path only — store normalized NIF, no wholesale.
                import vat_verification as vv

                parse = vv.parse_and_validate_format(vat_number)
                updates["vatNumber"] = parse.normalized or vat_number
                updates["vatNormalized"] = parse.normalized
                updates["vatVerificationStatus"] = (
                    vv.STATUS_FORMAT_VALID if parse.format_valid else vv.STATUS_FORMAT_INVALID
                )
            elevated = _elevate_clerk_admin({**existing, **updates})
            if elevated.get("role") == "admin":
                updates.update(
                    {
                        "role": "admin",
                        "accountType": elevated.get("accountType"),
                        "isWholesale": elevated.get("isWholesale"),
                        "wholesaleStatus": elevated.get("wholesaleStatus"),
                        "businessName": elevated.get("businessName"),
                    }
                )
                send_pending = False
            user = await data_store.update_user(email, updates, db) or {**existing, **updates}
        else:
            fake_body = UserCreate(
                email=email,
                password=secrets.token_urlsafe(24),
                name=display_name,
                account_type="b2b" if has_business else "b2c",
                business_name=business_name,
                vat_number=vat_number,
                company_address=(body.company_address or "").strip(),
                business_type=business_type,
                phone=phone,
                country=(body.country or "").strip(),
            )
            user = _build_user_from_register(fake_body)
            user.update(cal.clerk_id_user_update(decision))
            if has_business and (vat_number or "").strip():
                import vat_verification as vv

                vat_result = await _run_vat_verification(
                    vat_number,
                    user_id=str(user.get("id") or ""),
                    call_vies=True,
                    source="clerk_sync",
                    claim_lock=True,
                )
                if not vv.is_vat_strong_enough_for_pending(vat_result):
                    raise HTTPException(
                        status_code=400,
                        detail={
                            "code": "vat_verification_failed",
                            "message": vat_result.message or "Invalid VAT/NIF",
                            "vat": vat_result.to_public(),
                        },
                    )
                user.update(vv.user_fields_from_result(vat_result))
                user["isWholesale"] = False
                user["wholesaleStatus"] = "pending"
            reserve_account_create(client_ip(request))
            await data_store.insert_user(user, db)
            is_new_signup = True
            send_pending = user.get("role") != "admin" and (
                user.get("accountType") == "b2b" or user.get("wholesaleStatus") == "pending"
            )

        cal.bind_clerk_identity(decision)

        if send_pending:
            _queue_signup_emails(background_tasks, user, pending_notice=True)
            # insert_user already notifies for brand-new B2B rows; only alert on upgrades.
            if existing:
                _notify_admin_wholesale_pending(user)
        elif is_new_signup:
            # New personal (B2C) account via Clerk — welcome user + notify admin inbox.
            _queue_signup_emails(background_tasks, user, pending_notice=False)
        elif body.notify_login is not False and user.get("role") != "admin":
            # Returning user after logout / new Clerk session — security sign-in notice.
            if _clerk_login_email_due(clerk.get("sid") or "", email):
                background_tasks.add_task(_send_login_email_task, dict(user))

        from session_security import raise_if_pending_blocks_login

        raise_if_pending_blocks_login(user)

        ownership = cal.assert_session_email_ownership(decision, user)
        if ownership.get("force_otp"):
            # Remapped / synthetic — never trust prior emailVerified for JWT.
            try:
                ev.issue_challenge(user["email"], background_tasks, force=True)
            except HTTPException as exc:
                if exc.status_code != 429:
                    raise
            return ev.verification_pending_payload(user["email"], user_public(user))
        if ownership.get("allow_auto_verify"):
            if not ev.is_email_verified(user):
                user = await _mark_email_verified(user["email"]) or {
                    **user,
                    "emailVerified": True,
                    "emailVerifiedAt": datetime.now(timezone.utc).isoformat(),
                }
            return _issue_app_jwt_or_mfa(
                user, background_tasks, clerk_sid=clerk_sid or "", public_user=user_public(user)
            )
        # Authenticated Clerk session without a verified primary email → OTP gate (no JWT).
        return _issue_app_token_or_verification(user, background_tasks, clerk_sid=clerk_sid)
    finally:
        cal.release_link_lock(decision.clerk_id, email)


@api_router.post("/auth/vat/validate")
async def auth_vat_validate(body: VatValidateBody, request: Request):
    """Stage 3: format/checksum (+ optional VIES). Never grants wholesale access."""
    rate_limit(request, "auth_vat_validate", limit=30, window_sec=60)
    result = await _run_vat_verification(
        body.vat_number,
        call_vies=bool(body.call_vies),
        source="validate_endpoint",
    )
    return result.to_public()


@api_router.get("/auth/vat/status")
async def auth_vat_status(current=Depends(get_current_user)):
    """Return stored VAT verification fields for the signed-in user."""
    return {
        "vatNumber": current.get("vatNumber") or "",
        "vatNormalized": current.get("vatNormalized") or current.get("vat_normalized") or "",
        "vatVerificationStatus": current.get("vatVerificationStatus")
        or current.get("vat_verification_status")
        or "",
        "vatVerifiedAt": current.get("vatVerifiedAt") or current.get("vat_verified_at"),
        "vatViesName": current.get("vatViesName") or current.get("vat_vies_name") or "",
        "grantsWholesale": False,
        "wholesaleStatus": current.get("wholesaleStatus"),
        "isWholesale": bool(current.get("isWholesale")),
    }


@api_router.get("/admin/vat/{user_id}/history")
async def admin_vat_history(user_id: str, _admin=Depends(get_current_admin)):
    """Audit trail for VAT checks (admin)."""
    events = await data_store.list_vat_verification_events(user_id=user_id, limit=100, mongo_db=db)
    return {"items": events}


@api_router.get("/auth/clerk-email-status")
async def clerk_email_status(request: Request, email: str = ""):
    """Disabled: previously allowed unauthenticated Clerk email enumeration."""
    rate_limit(request, "auth_clerk_email_status", limit=10, window_sec=60)
    raise HTTPException(status_code=404, detail="Not found")


@api_router.post("/auth/clerk-bootstrap")
async def clerk_bootstrap(request: Request, body: ClerkBootstrapBody):
    """Disabled: unauthenticated Clerk user creation enabled account takeover (VULN-001)."""
    rate_limit(request, "auth_clerk_bootstrap", limit=5, window_sec=60)
    log_security_event("clerk_bootstrap_blocked", path="/auth/clerk-bootstrap")
    reject_public_clerk_bootstrap(str(body.email or ""), str(body.password or ""))


@api_router.get("/auth/me")
async def me(current=Depends(get_current_user)):
    from website_routes import enrich_website_user

    raw = {k: v for k, v in current.items() if not str(k).startswith("_")}
    return await enrich_website_user(raw, db)


@api_router.api_route("/auth/export", methods=["GET", "HEAD"])
async def export_account(current=Depends(get_current_user)):
    """GDPR data export: profile + orders."""
    profile = {k: v for k, v in current.items() if not str(k).startswith("_")}
    orders = []
    try:
        orders = await data_store.list_orders(current["id"], db)
    except Exception as exc:
        logger.warning("Account export orders failed for %s: %s", current.get("id"), exc)
        orders = []
    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "user": profile,
        "orders": orders,
    }


@api_router.delete("/auth/account")
async def delete_account(current=Depends(get_current_user)):
    """Real account delete: anonymise user, drop Clerk + push tokens, keep orders.

    Revoke sessions **before** mutating the account. If Redis revocation fails,
    the account is left intact and the client can retry. If revocation succeeds
    but a later step fails, old JWTs stay dead (fail-secure for session theft).
    """
    if (current.get("role") or "") == "admin":
        raise HTTPException(status_code=403, detail="Admin accounts cannot be deleted this way")
    email = (current.get("email") or "").strip().lower()
    user_id = current.get("id")
    if not email or not user_id:
        raise HTTPException(status_code=400, detail="Account is incomplete")

    # Fail before mutation when session kill cannot be persisted.
    revoke_user_sessions(email)

    clerk_deleted = 0
    try:
        if os.environ.get("CLERK_SECRET_KEY"):
            clerk_deleted = await asyncio.to_thread(_clerk_delete_users_by_email, email)
    except Exception as exc:
        logger.warning("Clerk account delete failed for %s: %s", email, exc)

    try:
        await data_store.delete_push_tokens_for_user(user_id, db)
    except Exception as exc:
        logger.warning("Push token cleanup failed for %s: %s", user_id, exc)

    anonymized = await data_store.anonymize_user(email, db)
    if not anonymized:
        raise HTTPException(status_code=404, detail="User not found")
    try:
        from platform_sync_bus import local_put

        local_put("customer", email, {"email": email, "deleted": True, "name": "", "phone": "", "address": ""})
    except Exception:
        logger.exception("Could not enqueue customer deletion sync")
    _admin_user_cache.pop(email, None)
    log_security_event("account_deleted", email_domain=(email.split("@")[-1] if "@" in email else ""))
    return {"ok": True, "deleted": True, "clerk_deleted": clerk_deleted}


class LogoutBody(BaseModel):
    """Optional Clerk session JWT — used to block clerk-sync reuse of the same Clerk sid.

    Providing this does not call Clerk's revoke API; it only blocks Samphone app JWT minting
    from that Clerk session until the user signs in to Clerk again (new sid).
    """

    clerk_token: Optional[str] = None


@api_router.post("/auth/logout")
async def logout(
    request: Request,
    creds: Optional[HTTPAuthorizationCredentials] = Depends(security),
):
    """Invalidate the current app JWT and bind any presented Clerk sid as unusable for sync."""
    clerk_token = None
    try:
        data = await request.json()
        if isinstance(data, dict):
            clerk_token = (data.get("clerk_token") or data.get("clerkToken") or "").strip() or None
    except Exception:
        clerk_token = None

    if creds is None and not clerk_token:
        return {"ok": True, "revoked": False}

    email = ""
    ttl = None
    app_revoked = False
    if creds is not None:
        try:
            from jwt_session import decode_access_token

            payload = decode_access_token(
                creds.credentials,
                secret=JWT_SECRET,
                algorithm=JWT_ALGORITHM,
                verify_exp=False,
            )
            jti = str(payload.get("jti") or "").strip()
            email = str(payload.get("sub") or "").strip().lower()
            ttl = revoke_ttl_seconds_from_claims(payload)
            # Kill this JWT and all other app JWTs for the inbox.
            if jti:
                revoke_jti(jti, ttl_sec=ttl)
            if email:
                revoke_user_sessions(email, ttl_sec=ttl)
            app_revoked = bool(jti or email)
        except HTTPException as exc:
            if exc.status_code == 503:
                raise
            raise HTTPException(status_code=401, detail="Invalid token") from exc

    sid = ""
    if clerk_token:
        try:
            clerk = _verify_clerk_session_token(clerk_token)
            sid = _clerk_sid_from_payload(clerk)
            if not email:
                email = str(clerk.get("email") or "").strip().lower()
        except HTTPException:
            sid = ""
    if not sid and email:
        sid = lookup_clerk_session(email) or ""
    if sid:
        revoke_clerk_session(sid, ttl_sec=ttl)
    if email:
        _admin_user_cache.pop(email, None)
    try:
        from security_events import CATEGORY_AUTH, SEVERITY_INFO, emit_security_event

        emit_security_event(
            category=CATEGORY_AUTH,
            severity=SEVERITY_INFO,
            reason="logout",
            action="revoke_session",
            details={"had_app_bearer": bool(creds), "had_clerk_sid": bool(sid)},
        )
    except Exception:
        pass
    return {"ok": True, "revoked": bool(app_revoked)}


class PasswordResetRequestBody(BaseModel):
    email: str
    website: Optional[str] = None


class PasswordResetConfirmBody(BaseModel):
    email: str
    code: str
    password: str
    website: Optional[str] = None


class PasswordResetVerifyBody(BaseModel):
    email: str
    code: str
    website: Optional[str] = None


@api_router.post("/auth/password-reset/request")
async def password_reset_request(
    body: PasswordResetRequestBody, request: Request, background_tasks: BackgroundTasks
):
    """Enumeration-safe reset OTP. Always returns ok=true for well-formed emails."""
    import password_reset as pwreset

    reject_honeypot(body.website)
    email = normalize_login_identity(body.email)
    rate_limit(request, "auth_pwreset_ip", limit=20, window_sec=60)
    auth_attempt_limit(request, email, bucket="auth_pwreset_request", per_account=5, per_ip=20)
    if "@" not in email:
        return {"ok": True}
    user = await data_store.find_user(email, db)
    if user and user.get("hashed_password") and str(user.get("hashed_password")) not in {"", "!"}:
        try:
            # Enumeration-safe: never surface 429/404 differences to the client.
            pwreset.issue_challenge(email, background_tasks)
        except HTTPException as exc:
            if exc.status_code == 503:
                # Shared failure mode — still avoid confirming account existence.
                logger.warning("password reset store unavailable")
            else:
                logger.debug("password reset issue deferred: %s", exc)
    return {"ok": True}


@api_router.post("/auth/password-reset/verify")
async def password_reset_verify(body: PasswordResetVerifyBody, request: Request):
    """Check a reset OTP without consuming it. Confirm still consumes the code."""
    import password_reset as pwreset

    reject_honeypot(body.website)
    email = normalize_login_identity(body.email)
    rate_limit(request, "auth_pwreset_verify_ip", limit=30, window_sec=60)
    auth_attempt_limit(request, email, bucket="auth_pwreset_verify", per_account=10, per_ip=30)
    pwreset.verify_challenge(email, body.code)
    return {"ok": True}


@api_router.post("/auth/password-reset/confirm")
async def password_reset_confirm(body: PasswordResetConfirmBody, request: Request):
    """Consume reset OTP, set new password, revoke all sessions."""
    import password_reset as pwreset

    reject_honeypot(body.website)
    email = normalize_login_identity(body.email)
    password = (body.password or "").strip()
    rate_limit(request, "auth_pwreset_confirm_ip", limit=30, window_sec=60)
    auth_attempt_limit(request, email, bucket="auth_pwreset_confirm", per_account=10, per_ip=30)
    from password_policy import validate_password_strength

    pw_err = validate_password_strength(password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)
    verified = pwreset.verify_and_consume(email, body.code)
    user = await data_store.find_user(verified, db)
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired reset code")
    # Revoke first so a failed password write cannot leave old JWTs alive after a retry succeeds.
    revoke_user_sessions(verified)
    updated = await data_store.update_user(
        verified, {"hashed_password": hash_password(password)}, db
    )
    if not updated:
        raise HTTPException(status_code=400, detail="Invalid or expired reset code")
    _admin_user_cache.pop(verified, None)
    await _mark_and_sync_clerk_password(verified, password)
    log_security_event("password_reset_completed", email_domain=(verified.split("@")[-1] if "@" in verified else ""))
    return {"ok": True}


@api_router.patch("/auth/profile")
async def update_profile(
    body: UserProfileUpdate,
    background_tasks: BackgroundTasks,
    current=Depends(get_current_user),
):
    email = current["email"]
    updates: dict = {}
    if body.name is not None:
        updates["name"] = body.name.strip() or current.get("name", "")
    if body.phone is not None:
        updates["phone"] = body.phone.strip()
    if body.address is not None:
        updates["address"] = body.address.strip()
    if body.city is not None:
        updates["city"] = body.city.strip()
    if body.postal_code is not None:
        updates["postal_code"] = body.postal_code.strip()
    if body.country is not None:
        updates["country"] = body.country.strip()
    if body.business_name is not None:
        updates["businessName"] = body.business_name.strip()
    if body.vat_number is not None:
        updates["vatNumber"] = body.vat_number.strip()
    if body.company_address is not None:
        updates["companyAddress"] = body.company_address.strip()
    if body.business_type is not None:
        updates["businessType"] = body.business_type.strip()
    if body.language is not None:
        updates["language"] = normalize_language(body.language)

    # A company name turns a personal account into a business application.
    # A NIF on a personal account stays personal and keeps retail prices.
    prev_status = (current.get("wholesaleStatus") or "").strip().lower()
    next_business = (updates.get("businessName") if "businessName" in updates else current.get("businessName")) or ""
    next_vat = (updates.get("vatNumber") if "vatNumber" in updates else current.get("vatNumber")) or ""
    became_pending = False
    if str(next_business).strip() and current.get("accountType") != "b2b":
        updates["accountType"] = "b2b"
        if current.get("wholesaleStatus") not in {"approved", "suspended"}:
            updates["wholesaleStatus"] = "pending"
            updates["isWholesale"] = False
            became_pending = prev_status != "pending"
    elif (str(next_business).strip() or next_vat) and current.get("accountType") == "b2b":
        if current.get("wholesaleStatus") not in {"approved", "suspended"} and prev_status != "pending":
            updates["wholesaleStatus"] = "pending"
            updates["isWholesale"] = False
            became_pending = True

    # Stage 3 / 3A: re-verify when VAT changes (normalized). Already-verified same
    # number is a no-op; approved dealers changing VAT lose wholesale until re-approved.
    next_account = updates.get("accountType") or current.get("accountType") or "b2c"
    if "vatNumber" in updates and str(next_vat).strip():
        import vat_verification as vv

        prev_vat = str(current.get("vatNumber") or "")
        vat_changed = not vv.vat_values_equal(prev_vat, str(next_vat))
        needs_business_check = str(next_account).lower() == "b2b" or vv.wholesale_must_repend_on_vat_change(
            current, str(next_vat)
        )
        if needs_business_check and (vat_changed or not (
            current.get("vatVerificationStatus") or current.get("vat_verification_status")
        )):
            vat_result = await _run_vat_verification(
                str(next_vat),
                user_id=str(current.get("id") or ""),
                call_vies=True,
                source="profile_update",
                claim_lock=vat_changed,
            )
            if not vv.is_vat_strong_enough_for_pending(vat_result):
                raise HTTPException(
                    status_code=400,
                    detail={
                        "code": "vat_verification_failed",
                        "message": vat_result.message or "Invalid VAT/NIF",
                        "vat": vat_result.to_public(),
                    },
                )
            updates.update(vv.user_fields_from_result(vat_result))
            if vat_changed and vv.wholesale_must_repend_on_vat_change(current, str(next_vat)):
                updates.update(vv.demote_wholesale_for_vat_change())
                became_pending = True
                log_security_event(
                    "vat_change_demoted_wholesale",
                    user_id=current.get("id"),
                    prev_status=prev_status or "",
                )
        elif vat_changed and str(next_account).lower() != "b2b":
            # Personal account NIF change — store normalized form, no VIES privilege path.
            parse = vv.parse_and_validate_format(str(next_vat))
            updates["vatNumber"] = parse.normalized or str(next_vat).strip()
            updates["vatNormalized"] = parse.normalized
            updates["vat_normalized"] = parse.normalized
            updates["vatVerificationStatus"] = (
                vv.STATUS_FORMAT_VALID if parse.format_valid else vv.STATUS_FORMAT_INVALID
            )
            updates["vat_verification_status"] = updates["vatVerificationStatus"]

    user = await data_store.update_user(email, updates, db)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    try:
        from platform_sync_bus import local_put

        local_put(
            "customer",
            email,
            {
                "email": email,
                "name": user.get("name"),
                "phone": user.get("phone"),
                "address": user.get("address"),
                "city": user.get("city"),
                "postal_code": user.get("postal_code"),
                "country": user.get("country"),
                "language": user.get("language"),
            },
        )
    except Exception:
        logger.exception("Could not enqueue customer profile sync")

    if became_pending and user.get("role") != "admin":
        _queue_signup_emails(background_tasks, user, pending_notice=True)
        _notify_admin_wholesale_pending(user)

    return user_public(user)


# ---------------- Voice search (STT + LLM filters → existing /products) ----------------
def _voice_request_id(request: Request) -> str:
    rid = (request.headers.get("x-voice-request-id") or "").strip()
    if rid:
        return rid
    return f"VS_{int(time.time())}"


@api_router.get("/voice/status")
async def voice_status(request: Request):
    rid = _voice_request_id(request)
    voice_logger.log_step(rid, "Voice Status", "START")
    configured = openai_configured()
    vocab_counts: dict = {}
    try:
        from catalog_vocab import load_catalog_vocab

        vocab_counts = dict(load_catalog_vocab().source_counts)
    except Exception:
        pass
    voice_logger.log_step(
        rid,
        "Voice Status",
        "SUCCESS",
        openaiConfigured=configured,
        CatalogVocab=vocab_counts,
    )
    return {
        "openaiConfigured": configured,
        "catalogVocab": vocab_counts,
    }


def _voice_response_payload(*, transcript: str, filters: dict, request_id: str) -> dict:
    raw = dict(filters or {})
    raw.pop("_meta", None)
    if not filters_have_search_signal(raw):
        return {
            "transcript": transcript,
            "displayQuery": "",
            "filters": raw,
            "productParams": {},
            "requestId": request_id,
            "empty": True,
        }
    display = (raw.get("query") or "").strip()
    if not is_meaningful_search_query(display):
        # Prefer structured fields over a filler transcript
        display = " ".join(
            str(raw[k]).strip()
            for k in ("brand", "product", "model", "color", "storage")
            if raw.get(k)
        ).strip() or (transcript if is_meaningful_search_query(transcript) else "")
    product_params = filters_to_product_params(
        raw,
        bar_query=display if is_meaningful_search_query(display) else None,
        request_id=request_id,
    )
    # Never ship filler q=You to the catalog
    q = str(product_params.get("q") or "").strip()
    if q and not is_meaningful_search_query(q):
        product_params.pop("q", None)
    if not product_params:
        return {
            "transcript": transcript,
            "displayQuery": "",
            "filters": raw,
            "productParams": {},
            "requestId": request_id,
            "empty": True,
        }
    return {
        "transcript": transcript,
        "displayQuery": display or q,
        "filters": raw,
        "productParams": product_params,
        "requestId": request_id,
        "empty": False,
    }


@api_router.post("/voice/transcribe")
async def voice_transcribe(
    request: Request,
    file: UploadFile = File(...),
    language: Optional[str] = Form(None),
):
    """Upload recorded audio → OpenAI Whisper transcript."""
    rate_limit(request, "voice_transcribe", limit=15, window_sec=60)
    rid = _voice_request_id(request)
    if not openai_configured():
        voice_logger.log_error(
            rid,
            "Audio Upload",
            RuntimeError("OPENAI_API_KEY missing"),
            response_code=503,
        )
        raise HTTPException(status_code=503, detail="Voice search is not configured (OPENAI_API_KEY)")
    raw = await file.read()
    voice_logger.log_step(
        rid,
        "Audio Upload",
        "SUCCESS",
        File_Name=file.filename,
        File_Size=f"{len(raw)} bytes",
        Content_Type=file.content_type,
    )
    if not raw:
        voice_logger.log_error(rid, "Audio Upload", ValueError("Empty audio upload"), response_code=400)
        raise HTTPException(status_code=400, detail="Empty audio upload")
    # Cap ~30s of compressed speech (~3MB generous)
    if len(raw) > 3_500_000:
        voice_logger.log_error(rid, "Audio Upload", ValueError("Audio too large"), response_code=413)
        raise HTTPException(status_code=413, detail="Audio too large — keep recording under 30 seconds")
    try:
        transcript = await transcribe_audio(
            raw,
            filename=file.filename or "voice.m4a",
            content_type=file.content_type or "audio/m4a",
            language=language,
            request_id=rid,
        )
    except ValueError as exc:
        voice_logger.log_error(rid, "Speech To Text", exc, response_code=400)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        voice_logger.log_error(rid, "Speech To Text", exc, response_code=502)
        logger.warning("voice_transcribe failed: %s", exc)
        raise HTTPException(status_code=502, detail="Speech-to-text failed") from exc
    return {
        "transcript": transcript,
        "requestId": rid,
    }


@api_router.post("/voice/parse")
async def voice_parse(request: Request, body: VoiceParseBody):
    """Convert spoken/typed shopping language into structured catalog filters."""
    rate_limit(request, "voice_parse", limit=30, window_sec=60)
    rid = _voice_request_id(request)
    text = (body.text or "").strip()
    if not is_meaningful_search_query(text):
        voice_logger.log_error(rid, "Speech To Text", ValueError("Empty transcript"), response_code=400)
        raise HTTPException(status_code=400, detail="Empty transcript")
    filters = await parse_search_query(text, request_id=rid)
    payload = _voice_response_payload(transcript=text, filters=filters, request_id=rid)
    if payload.get("empty"):
        raise HTTPException(status_code=400, detail="Empty transcript")
    return payload


@api_router.post("/voice/search")
async def voice_search(
    request: Request,
    file: Optional[UploadFile] = File(None),
    text: Optional[str] = Form(None),
    language: Optional[str] = Form(None),
):
    """
    One-shot: audio and/or text → transcript + LLM filters + params for GET /products.
    Does not run catalog search itself — client calls existing /products with productParams.
    """
    rate_limit(request, "voice_search", limit=15, window_sec=60)
    rid = _voice_request_id(request)
    voice_logger.log_step(rid, "Voice Search Pipeline", "START")
    transcript = (text or "").strip()
    if file is not None:
        if not openai_configured():
            voice_logger.log_error(
                rid,
                "Audio Upload",
                RuntimeError("OPENAI_API_KEY missing"),
                response_code=503,
            )
            raise HTTPException(status_code=503, detail="Voice search is not configured (OPENAI_API_KEY)")
        raw = await file.read()
        voice_logger.log_step(
            rid,
            "Audio Upload",
            "SUCCESS",
            File_Name=file.filename,
            File_Size=f"{len(raw)} bytes",
            Content_Type=file.content_type,
            Upload_URL=str(request.url),
        )
        if not raw:
            voice_logger.log_error(rid, "Audio Upload", ValueError("Empty audio upload"), response_code=400)
            raise HTTPException(status_code=400, detail="Empty audio upload")
        if len(raw) > 3_500_000:
            voice_logger.log_error(rid, "Audio Upload", ValueError("Audio too large"), response_code=413)
            raise HTTPException(status_code=413, detail="Audio too large — keep recording under 30 seconds")
        try:
            transcript = await transcribe_audio(
                raw,
                filename=file.filename or "voice.m4a",
                content_type=file.content_type or "audio/m4a",
                language=language,
                request_id=rid,
            )
        except ValueError as exc:
            voice_logger.log_error(rid, "Speech To Text", exc, response_code=400)
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            voice_logger.log_error(rid, "Speech To Text", exc, response_code=502)
            logger.warning("voice_search STT failed: %s", exc)
            raise HTTPException(status_code=502, detail="Speech-to-text failed") from exc

    if not transcript:
        voice_logger.log_error(rid, "Speech To Text", ValueError("Empty transcript"), response_code=400)
        raise HTTPException(status_code=400, detail="Empty transcript")
    if not is_meaningful_search_query(transcript):
        voice_logger.log_error(
            rid,
            "Speech To Text",
            ValueError(f"Filler transcript rejected: {transcript!r}"),
            response_code=400,
        )
        raise HTTPException(status_code=400, detail="Empty transcript")

    filters = await parse_search_query(transcript, request_id=rid)
    payload = _voice_response_payload(transcript=transcript, filters=filters, request_id=rid)
    if payload.get("empty"):
        voice_logger.log_error(rid, "Speech To Text", ValueError("Empty transcript"), response_code=400)
        raise HTTPException(status_code=400, detail="Empty transcript")
    voice_logger.log_step(
        rid,
        "Voice Search Pipeline",
        "SUCCESS",
        query=transcript,
        Transcript=transcript,
        Filters=payload.get("filters"),
        Product_Params=payload.get("productParams"),
    )
    return payload


# ---------------- Product routes ----------------
@api_router.get("/products")
async def list_products(
    request: Request,
    q: Optional[str] = None,
    category: Optional[str] = None,
    brand: Optional[str] = None,
    subcategory: Optional[str] = None,
    model: Optional[str] = None,
    model_wc_id: Optional[int] = None,
    leaf_category: Optional[str] = None,
    category_group: Optional[str] = None,
    best_seller: Optional[bool] = None,
    new_arrival: Optional[bool] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    sort: str = "date_desc",
    limit: int = 50,
    offset: int = 0,
    viewer=Depends(get_optional_user),
):
    started = time.perf_counter()
    if q:
        rate_limit(request, "products_search", limit=60, window_sec=60)
    # Phase-1 Redis: public list pages only (never free-text search).
    redis_list_parts = None
    if not q and redis_cache.public_price_bucket(viewer) == "public":
        redis_list_parts = redis_cache.products_list_key_parts(
            limit=limit,
            offset=offset,
            q="",
            category=category or "",
            brand=brand or "",
            subcategory=subcategory or "",
            model=model or "",
            model_wc_id=model_wc_id or "",
            leaf_category=leaf_category or "",
            category_group=category_group or "",
            best_seller=best_seller,
            new_arrival=new_arrival,
            min_price=min_price,
            max_price=max_price,
            sort=sort or "date_desc",
        )
        cached_page, redis_status = await redis_cache.get_json("products", *redis_list_parts)
        if cached_page is not None:
            headers = redis_cache.cache_headers(redis_status)
            headers["X-Catalog-Cache"] = "redis"
            return JSONResponse(content=cached_page, headers=headers)
    if _woo_catalog_enabled():
        woo = get_woo_db()
        try:
            result = await asyncio.to_thread(
                woo.filter_products,
                q=q,
                category=category,
                brand=brand,
                subcategory=subcategory,
                model=model,
                model_wc_id=model_wc_id,
                leaf_category=leaf_category,
                category_group=category_group,
                best_seller=best_seller,
                new_arrival=new_arrival,
                min_price=min_price,
                max_price=max_price,
                sort=sort or "date_desc",
                limit=limit,
                offset=offset,
                user=viewer,
            )
        except Exception as exc:
            if _is_catalog_quota_error(exc):
                raise HTTPException(status_code=503, detail="Catalog temporarily unavailable")
            if _is_catalog_connectivity_error(exc):
                _enable_memory_catalog_fallback(str(exc))
            else:
                raise
        else:
            _mark_catalog_mysql_live(reason="products_ok")
            from catalog_pagination import ensure_product_page

            page = ensure_product_page(
                result,
                limit=limit,
                offset=offset,
                model_query=model_wc_id is not None or bool(model),
            )
            total_ms = int((time.perf_counter() - started) * 1000)
            if total_ms >= 800:
                logger.warning(
                    "Slow GET /products %sms items=%s total=%s q=%r brand=%r group=%r",
                    total_ms,
                    len(page.get("items") or []),
                    page.get("total"),
                    q,
                    brand,
                    category_group,
                )
            accept = (request.headers.get("accept") or "").lower()
            if "text/html" in accept and "application/json" not in accept:
                from catalog_html import render_products_page

                return HTMLResponse(render_products_page(page))
            # Public catalog pages (Cards/Tools/home) — allow short browser/CDN cache.
            # Vary on Authorization so a guest response is not reused for an admin.
            headers = {"Vary": "Authorization"}
            # Model pages must not serve stale membership (gap fills / PT sync).
            if model_wc_id is not None or model:
                headers["Cache-Control"] = "private, no-store"
                headers["X-Catalog-Cache"] = "model"
            elif not viewer and not q:
                headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=120"
                headers["X-Catalog-Cache"] = "list"
            else:
                headers["Cache-Control"] = "private, no-store"
            if redis_list_parts is not None:
                await redis_cache.set_json(
                    "products", page, redis_cache.TTL_PRODUCT_LIST, *redis_list_parts
                )
                headers["X-Redis-Cache"] = "MISS"
            return JSONResponse(content=page, headers=headers)
    if USE_MEMORY:
        return memory_store.filter_products_page(
            q=q,
            category=category,
            brand=brand,
            subcategory=subcategory,
            model=model,
            model_wc_id=model_wc_id,
            leaf_category=leaf_category,
            category_group=category_group,
            best_seller=best_seller,
            new_arrival=new_arrival,
            limit=limit,
            offset=offset,
            user=viewer,
        )
    from catalog_pagination import product_page

    query = {}
    if category:
        query["category"] = category
    if brand:
        query["brand"] = brand
    if subcategory:
        query["subcategory"] = subcategory
    model_name = None
    if model_wc_id is not None or model:
        from model_match import filter_by_model, resolve_model_name

        model_name = resolve_model_name(brand, model, model_wc_id)
    if leaf_category:
        from category_groups import filter_by_leaf

        docs = await db.products.find(query, {"_id": 0}).to_list(50000)
        docs = sort_catalog_products(
            sanitize_products(filter_by_leaf(docs, leaf_category), viewer),
            leaf_category=leaf_category,
        )
        return product_page(docs[offset : offset + limit], len(docs), limit=limit, offset=offset)
    if category_group:
        from category_groups import filter_by_group, normalize_group_title

        docs = await db.products.find(query, {"_id": 0}).to_list(50000)
        grouped = filter_by_group(docs, normalize_group_title(category_group) or category_group)
        docs = sort_catalog_products(
            sanitize_products(grouped, viewer),
            category_group=category_group,
        )
        return product_page(docs[offset : offset + limit], len(docs), limit=limit, offset=offset)
    if best_seller is not None:
        query["best_seller"] = best_seller
    if new_arrival is not None:
        query["new_arrival"] = new_arrival
    if q:
        query["$or"] = [
            {"title": {"$regex": q, "$options": "i"}},
            {"brand": {"$regex": q, "$options": "i"}},
            {"category": {"$regex": q, "$options": "i"}},
            {"subcategory": {"$regex": q, "$options": "i"}},
            {"model": {"$regex": q, "$options": "i"}},
            {"sku": {"$regex": q, "$options": "i"}},
            {"leaf_category": {"$regex": q, "$options": "i"}},
            {"part_type": {"$regex": q, "$options": "i"}},
        ]
    docs = await db.products.find(query, {"_id": 0}).to_list(50000)
    if model_name is not None or model_wc_id is not None:
        from model_match import filter_by_model

        docs = filter_by_model(docs, brand, model, model_wc_id)
    docs = sort_catalog_products(
        sanitize_products(docs, viewer),
        category=category,
        category_group=category_group,
        leaf_category=leaf_category,
        model=model,
        model_wc_id=model_wc_id,
    )
    return product_page(docs[offset : offset + limit], len(docs), limit=limit, offset=offset)


@api_router.get("/brands/{brand}/models")
async def list_brand_models(brand: str, _viewer=Depends(get_optional_user)):
    brand_key = (brand or "").strip().lower()

    async def _load():
        if _woo_catalog_enabled():
            return await asyncio.to_thread(get_woo_db().brand_models, brand)
        return memory_store.brand_models(brand)

    payload, redis_status = await redis_cache.get_or_set_public(
        _viewer,
        "brand-models",
        redis_cache.TTL_BRAND_MODELS,
        ("public", brand_key),
        _load,
    )
    return JSONResponse(content=payload, headers=redis_cache.cache_headers(redis_status))


@api_router.get("/products-search")
async def search_products(
    q: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    brand: Optional[str] = None,
    category: Optional[str] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    sort: str = "date_desc",
    viewer=Depends(get_optional_user),
):
    if _woo_catalog_enabled():
        woo = get_woo_db()
        return await asyncio.to_thread(
            woo.filter_products,
            q=q,
            brand=brand,
            category=category,
            min_price=min_price,
            max_price=max_price,
            sort=sort,
            limit=limit,
            offset=offset,
            user=viewer,
        )
    if USE_MEMORY:
        return memory_store.filter_products_page(
            q=q,
            brand=brand,
            category=category,
            limit=limit,
            offset=offset,
            user=viewer,
        )
    raise HTTPException(status_code=503, detail="Catalog MySQL not configured")


@api_router.get("/media/cover-recolor.png")
async def cover_recolor_image(src: str, color: str):
    from fastapi.responses import FileResponse
    from cover_color_media import render_recolor

    try:
        path = await asyncio.to_thread(render_recolor, src, color)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Could not recolor cover image") from exc
    return FileResponse(
        path,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=604800, immutable"},
    )


@api_router.get("/products/{product_id}")
async def get_product(product_id: str, viewer=Depends(get_optional_user)):
    async def _load():
        if _woo_catalog_enabled():
            woo = get_woo_db()

            def _fetch():
                try:
                    return woo.get_product_by_uuid(product_id, enrich=True, user=viewer)
                except TypeError:
                    doc = woo.get_product_by_uuid(product_id, enrich=True)
                    return sanitize_product(doc, viewer) if doc else None

            try:
                doc = await asyncio.to_thread(_fetch)
            except Exception as exc:
                if _is_catalog_quota_error(exc):
                    raise HTTPException(status_code=503, detail="Catalog temporarily unavailable")
                if _is_catalog_connectivity_error(exc):
                    _enable_memory_catalog_fallback(str(exc))
                    doc = memory_store.get_product(product_id, viewer)
                    if doc:
                        return doc
                    raise HTTPException(status_code=404, detail="Product not found") from exc
                raise
            if doc:
                return doc
            doc = memory_store.get_product(product_id, viewer)
            if doc:
                return doc
            raise HTTPException(status_code=404, detail="Product not found")
        if USE_MEMORY:
            doc = memory_store.get_product(product_id, viewer)
        else:
            doc = await db.products.find_one({"id": product_id}, {"_id": 0})
            if doc:
                from stock import normalize_stock

                doc = sanitize_product(normalize_stock(dict(doc)), viewer)
        if not doc:
            raise HTTPException(status_code=404, detail="Product not found")
        return doc

    payload, redis_status = await redis_cache.get_or_set_public(
        viewer,
        "product",
        redis_cache.TTL_PRODUCT_DETAIL,
        ("public", str(product_id)),
        _load,
    )
    return JSONResponse(content=payload, headers=redis_cache.cache_headers(redis_status))


@api_router.get("/categories")
async def list_categories(_viewer=Depends(get_optional_user)):
    async def _load():
        if _woo_catalog_enabled():
            woo = get_woo_db()
            if hasattr(woo, "list_categories"):
                return {"items": await asyncio.to_thread(woo.list_categories)}
            raise HTTPException(status_code=501, detail="Categories require catalog MySQL")
        if USE_MEMORY:
            return {"items": memory_store.list_categories()}
        raise HTTPException(status_code=503, detail="Catalog MySQL not configured")

    payload, redis_status = await redis_cache.get_or_set_public(
        _viewer, "categories", redis_cache.TTL_CATEGORIES, ("public",), _load
    )
    return JSONResponse(content=payload, headers=redis_cache.cache_headers(redis_status))


@api_router.get("/brands")
async def list_brands(_viewer=Depends(get_optional_user)):
    async def _load():
        if _woo_catalog_enabled():
            woo = get_woo_db()
            if hasattr(woo, "list_brands"):
                return {"items": await asyncio.to_thread(woo.list_brands)}
            raise HTTPException(status_code=501, detail="Brands require catalog MySQL")
        if USE_MEMORY:
            return {"items": memory_store.list_brands()}
        raise HTTPException(status_code=503, detail="Catalog MySQL not configured")

    payload, redis_status = await redis_cache.get_or_set_public(
        _viewer, "brands", redis_cache.TTL_BRANDS, ("public",), _load
    )
    return JSONResponse(content=payload, headers=redis_cache.cache_headers(redis_status))


def _curated_banner_items(limit: int = 8) -> list[dict]:
    from seed_data import get_banners
    from independent_media import rewrite_media_url

    lim = max(1, min(int(limit or 8), 12))
    items: list[dict] = []
    for i, raw in enumerate(get_banners()[:lim], start=1):
        url = rewrite_media_url(str(raw or "").strip())
        if not url:
            continue
        items.append(
            {
                "id": f"seed-{i}",
                "wc_id": i,
                "title": "SAMPHONE",
                "image": url,
                "image_url": url,
                "src": url,
                "url": "",
                "link": "",
            }
        )
    return items


@api_router.get("/banners")
async def list_banners(limit: int = 8, _viewer=Depends(get_optional_user)):
    """Home header / hero carousel. Website + APK share the same curated slides."""
    lim = max(1, min(int(limit or 8), 12))

    async def _load():
        if _woo_catalog_enabled():
            woo = get_woo_db()
            if hasattr(woo, "list_banners"):
                items = await asyncio.to_thread(woo.list_banners, limit=lim)
                if items:
                    return {"items": items, "banners": items}
        items = _curated_banner_items(lim)
        return {"items": items, "banners": items}

    payload, redis_status = await redis_cache.get_or_set_public(
        _viewer, "banners", redis_cache.TTL_BANNERS, ("public", str(lim)), _load
    )
    headers = redis_cache.cache_headers(redis_status)
    headers["Cache-Control"] = "public, max-age=30, must-revalidate"
    return JSONResponse(content=payload, headers=headers)


@api_router.post("/admin/banners/publish")
async def admin_publish_banners(_admin=Depends(get_current_admin)):
    """Optionally push curated banners to samphone.pt (no-op unless SAMPHONE_PUSH_TO_PT=1)."""
    from live_mysql import push_home_banners_to_site
    from platform_sync import push_to_pt_enabled
    from seed_data import BANNERS

    urls = [str(u).strip() for u in BANNERS if str(u).strip()]
    if not push_to_pt_enabled():
        return {
            "ok": True,
            "skipped": True,
            "reason": "SAMPHONE_PUSH_TO_PT off — banners stay on samphone.eu only",
            "items": _curated_banner_items(len(urls)),
        }
    result = await asyncio.to_thread(push_home_banners_to_site, urls)
    if not result.get("ok"):
        raise HTTPException(status_code=502, detail=str(result.get("error") or result.get("reason") or "banner publish failed"))
    try:
        await redis_cache.bump_catalog_generation()
    except Exception:
        pass
    return {"ok": True, **result, "items": _curated_banner_items(len(urls))}


def _empty_catalog_page(*, limit: int = 0, offset: int = 0) -> dict:
    return {"items": [], "total": 0, "limit": int(limit or 0), "offset": int(offset or 0), "has_more": False}


def _soft_catalog_or_raise(exc: BaseException) -> bool:
    return _is_catalog_quota_error(exc) or _is_mysql_quota_error(exc) or "paused after Hostinger" in str(exc)


@api_router.get("/featured")
async def featured_products(limit: int = 50, viewer=Depends(get_optional_user)):
    lim = max(1, min(int(limit or 50), 100))

    async def _load():
        if _woo_catalog_enabled():
            woo = get_woo_db()
            if hasattr(woo, "featured_products"):
                return await asyncio.to_thread(woo.featured_products, limit=lim, user=viewer)
            return await asyncio.to_thread(woo.filter_products, best_seller=True, limit=lim, offset=0, user=viewer)
        if USE_MEMORY:
            return memory_store.filter_products_page(best_seller=True, limit=lim, offset=0, user=viewer)
        page = await _mongo_products_page({"best_seller": True}, limit=lim, offset=0, viewer=viewer)
        if page and page.get("items"):
            return page
        page = await _mongo_products_page({}, limit=lim, offset=0, viewer=viewer)
        if page:
            return page
        raise HTTPException(status_code=503, detail="Catalog MySQL not configured")

    try:
        payload, redis_status = await redis_cache.get_or_set_public(
            viewer, "featured", redis_cache.TTL_FEATURED, ("public", str(lim)), _load
        )
        return JSONResponse(content=payload, headers=redis_cache.cache_headers(redis_status))
    except Exception as exc:
        if _soft_catalog_or_raise(exc):
            logger.warning("featured soft-fail during MySQL pause: %s", exc)
            return JSONResponse(
                content=_empty_catalog_page(limit=lim),
                headers={"Cache-Control": "public, max-age=15"},
            )
        raise

_new_arrivals_cache: dict[str, tuple[float, dict]] = {}
_NEW_ARRIVALS_TTL_SEC = 120.0


@api_router.get("/new-arrivals")
async def new_arrivals(limit: int = 200, viewer=Depends(get_optional_user)):
    """Newest non-parts auto-fill; parts appear only after admin marks them New."""
    cap = max(1, min(int(limit or 200), 200))
    bucket = _home_rails_cache_bucket(viewer)
    cache_key = f"{cap}:{bucket}"
    now = time.time()

    async def _load_new_arrivals():
        mem = _new_arrivals_cache.get(cache_key)
        if mem and now - mem[0] < _NEW_ARRIVALS_TTL_SEC:
            return mem[1]
        if _woo_catalog_enabled():
            woo = get_woo_db()
            if hasattr(woo, "new_arrivals"):
                payload = await asyncio.to_thread(woo.new_arrivals, limit=cap, user=viewer)
            else:
                payload = {"items": [], "total": 0, "limit": cap, "offset": 0, "has_more": False}
        elif USE_MEMORY:
            payload = memory_store.new_arrivals(limit=cap, user=viewer)
        else:
            payload = {"items": [], "total": 0, "limit": cap, "offset": 0, "has_more": False}
        _new_arrivals_cache[cache_key] = (time.time(), payload)
        if len(_new_arrivals_cache) > 24:
            oldest = min(_new_arrivals_cache.items(), key=lambda kv: kv[1][0])[0]
            _new_arrivals_cache.pop(oldest, None)
        return payload

    try:
        if bucket == "public":
            payload, redis_status = await redis_cache.get_or_set_public(
                viewer,
                "new-arrivals",
                redis_cache.TTL_NEW_ARRIVALS,
                ("public", str(cap)),
                _load_new_arrivals,
            )
            headers = redis_cache.cache_headers(redis_status)
            return JSONResponse(content=payload, headers=headers)

        payload = await _load_new_arrivals()
        headers = {
            "Vary": "Authorization",
            "Cache-Control": "private, no-cache",
        }
        return JSONResponse(content=payload, headers=headers)
    except Exception as exc:
        if _soft_catalog_or_raise(exc):
            logger.warning("new-arrivals soft-fail during MySQL pause: %s", exc)
            return JSONResponse(
                content=_empty_catalog_page(limit=cap),
                headers={"Cache-Control": "public, max-age=15"},
            )
        raise


_home_rails_cache: dict[str, tuple[float, dict]] = {}
_home_rails_refreshing: set[str] = set()
_HOME_RAILS_DISK = ROOT_DIR / ".cache" / "home-rails-public.json"
_HOME_RAILS_FRESH_SEC = 180.0
_HOME_RAILS_STALE_SEC = 86400.0


def _read_public_home_rails_disk() -> Optional[dict]:
    try:
        data = json.loads(_HOME_RAILS_DISK.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("sections"), list):
        return None
    return data


def _write_public_home_rails_disk(payload: dict) -> None:
    try:
        _HOME_RAILS_DISK.parent.mkdir(parents=True, exist_ok=True)
        tmp = _HOME_RAILS_DISK.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(_HOME_RAILS_DISK)
    except Exception:
        logger.warning("Could not persist home rails cache", exc_info=True)


def _remember_home_rails(cache_key: str, payload: dict) -> None:
    _home_rails_cache[cache_key] = (time.time(), payload)
    if cache_key == "woo:all:18:public":
        _write_public_home_rails_disk(payload)
        now = time.time()
        for part_key in ("priority", "sections"):
            _home_rails_cache[f"woo:{part_key}:18:public"] = (now, payload)


def _schedule_home_rails_refresh(cache_key: str, part_key: str, lim: int, viewer: Optional[dict]) -> None:
    if cache_key in _home_rails_refreshing:
        return
    _home_rails_refreshing.add(cache_key)

    async def _refresh() -> None:
        try:
            if not _woo_catalog_enabled():
                return
            payload = await asyncio.to_thread(
                get_woo_db().home_rails, part=part_key, limit=lim, user=viewer
            )
            _remember_home_rails(cache_key, payload)
        except Exception:
            logger.warning("Home rails refresh failed", exc_info=True)
        finally:
            _home_rails_refreshing.discard(cache_key)

    asyncio.create_task(_refresh())


def _seed_public_home_rails_from_disk() -> None:
    payload = _read_public_home_rails_disk()
    if not payload:
        return
    # Age 0 forces a background refresh while the saved rails still render immediately.
    # Old enough to refresh in the background, still inside the serve window.
    _home_rails_cache.setdefault(
        "woo:all:18:public",
        (time.time() - _HOME_RAILS_FRESH_SEC - 1, payload),
    )


def _clear_home_rails_cache() -> None:
    """Drop Home rails + catalog list caches after an admin price or catalog edit.

    Also drop new-arrivals cache so admin flags show up quickly. The disk
    snapshot is removed too. Otherwise the next guest request seeds the old
    B2B/public price and keeps showing it until a later refresh.

    Redis catalog:gen is bumped so every website API worker drops shared
    list/detail keys. Anonymous search pages are scanned out separately
    because they do not use the generation prefix.
    """
    _new_arrivals_cache.clear()
    _home_rails_cache.clear()
    try:
        _HOME_RAILS_DISK.unlink(missing_ok=True)
    except Exception:
        logger.warning("Could not drop home rails disk cache", exc_info=True)
    try:
        if _woo_catalog_enabled():
            woo = get_woo_db()
            if hasattr(woo, "clear_list_cache"):
                woo.clear_list_cache()
    except Exception:
        pass
    try:
        redis_cache.bump_catalog_generation_sync()
    except Exception:
        logger.warning("Redis catalog invalidation failed", exc_info=True)
    try:
        from search_cache import invalidate_public_search

        invalidate_public_search()
    except Exception:
        logger.warning("Search cache invalidation failed", exc_info=True)


def _home_rails_cache_bucket(viewer: Optional[dict]) -> str:
    if not viewer:
        return "public"
    if (viewer.get("role") or "") == "admin":
        return "admin"
    if is_wholesale_approved(viewer):
        return "b2b"
    # Pending and personal accounts see the same public prices. Rebuilding
    # rails per user made the homepage and product pages wait several seconds.
    if viewer.get("_active_discounts"):
        return f"user:{viewer.get('id') or 'x'}"
    return "public"


@api_router.api_route("/home-rails", methods=["GET", "HEAD"])
async def home_rails(
    request: Request,
    part: str = "all",
    limit: int = 8,
    viewer=Depends(get_optional_user),
):
    """Cached Home rails — one response instead of 7 /products calls."""
    part_key = (part or "all").strip().lower()
    if part_key not in {"all", "priority", "sections"}:
        part_key = "all"
    lim = max(1, min(int(limit or 8), 24))
    bucket = _home_rails_cache_bucket(viewer)
    cache_key = f"{'mem' if not _woo_catalog_enabled() else 'woo'}:{part_key}:{lim}:{bucket}"
    now = time.time()
    redis_status = "skip"

    # Shared Redis layer across workers (public guest prices only).
    if bucket == "public":
        redis_payload, redis_status = await redis_cache.get_json(
            "home-rails", "public", part_key, str(lim)
        )
        if redis_payload is not None:
            _remember_home_rails(cache_key, redis_payload)
            headers = {
                "Cache-Control": "public, max-age=0, must-revalidate",
                "Vary": "Authorization",
                "X-Home-Rails-Cache": "REDIS",
                "X-Redis-Cache": "HIT",
            }
            return JSONResponse(content=redis_payload, headers=headers)

    if bucket == "public" and cache_key not in _home_rails_cache:
        _seed_public_home_rails_from_disk()
    cached = _home_rails_cache.get(cache_key)
    if cached:
        age = now - cached[0]
        if age >= _HOME_RAILS_FRESH_SEC:
            _schedule_home_rails_refresh(cache_key, part_key, lim, None if bucket == "public" else viewer)
        if bucket == "public" and age < _HOME_RAILS_FRESH_SEC:
            await redis_cache.set_json(
                "home-rails", cached[1], redis_cache.TTL_HOME_RAILS, "public", part_key, str(lim)
            )
        headers = {
            "Cache-Control": "private, no-cache" if bucket != "public" else "public, max-age=0, must-revalidate",
            "Vary": "Authorization",
            "X-Home-Rails-Cache": "HIT" if age < _HOME_RAILS_FRESH_SEC else "STALE",
            "X-Redis-Cache": redis_status.upper(),
        }
        return JSONResponse(content=cached[1], headers=headers)

    if not _woo_catalog_enabled():
        if USE_MEMORY:
            payload = await asyncio.to_thread(
                memory_store.home_rails, part=part_key, limit=lim, user=viewer
            )
        else:
            best = await _mongo_products_page({"best_seller": True}, limit=lim, offset=0, viewer=viewer)
            if not best or not best.get("items"):
                best = await _mongo_products_page({}, limit=lim, offset=0, viewer=viewer)
            fresh = await _mongo_products_page({"new_arrival": True}, limit=lim, offset=0, viewer=viewer)
            best_items = (best or {}).get("items") or []
            fresh_items = (fresh or {}).get("items") or best_items
            if not (best_items or fresh_items):
                raise HTTPException(status_code=503, detail="Catalog MySQL not configured")
            payload = {
                "part": part_key,
                "limit": lim,
                "best": best_items if part_key in {"all", "priority"} else [],
                "fresh": fresh_items if part_key in {"all", "priority"} else [],
                "sections": [],
            }
    else:
        woo = get_woo_db()
        payload = await asyncio.to_thread(woo.home_rails, part=part_key, limit=lim, user=viewer)

    _remember_home_rails(cache_key, payload)
    if bucket == "public":
        await redis_cache.set_json(
            "home-rails", payload, redis_cache.TTL_HOME_RAILS, "public", part_key, str(lim)
        )
    if len(_home_rails_cache) > 24:
        stale = sorted(_home_rails_cache.items(), key=lambda kv: kv[1][0])
        for key, _ in stale[:12]:
            _home_rails_cache.pop(key, None)
    headers = {
        "Cache-Control": "private, no-cache" if bucket != "public" else "public, max-age=0, must-revalidate",
        "Vary": "Authorization",
        "X-Home-Rails-Cache": "MISS",
        "X-Redis-Cache": "MISS" if bucket == "public" else "SKIP",
    }
    return JSONResponse(content=payload, headers=headers)


@api_router.get("/related/{product_id}")
async def related_products(product_id: str, limit: int = 12, viewer=Depends(get_optional_user)):
    lim = max(1, min(int(limit or 12), 48))

    async def _load():
        if _woo_catalog_enabled():
            woo = get_woo_db()
            if hasattr(woo, "related_products"):
                items = await asyncio.to_thread(woo.related_products, product_id, limit=lim, user=viewer)
                return {"items": items}
            raise HTTPException(status_code=501, detail="Related products require catalog MySQL")
        if USE_MEMORY:
            return {"items": memory_store.related_products(product_id, limit=lim, user=viewer)}
        raise HTTPException(status_code=503, detail="Catalog MySQL not configured")

    payload, redis_status = await redis_cache.get_or_set_public(
        viewer,
        "related",
        redis_cache.TTL_RELATED,
        ("public", str(product_id), str(lim)),
        _load,
    )
    return JSONResponse(content=payload, headers=redis_cache.cache_headers(redis_status))


class B2CPriceBody(BaseModel):
    b2c_price: Optional[float] = None
    markup: Optional[float] = None


class B2CMarkupBody(BaseModel):
    markup: float = Field(gt=0)


@api_router.post("/admin/products/{product_id}/b2c-price")
async def admin_set_b2c_price(product_id: str, body: B2CPriceBody, _admin=Depends(get_current_admin)):
    """Set EU-app B2C/public price only. samphone.pt (B2B) is updated via B2B/regular_price edits."""
    from repositories.product_repository import get_product_repository

    woo = get_woo_db()
    doc = await asyncio.to_thread(woo.get_product_by_uuid, product_id, False)
    if not doc or not doc.get("wc_id"):
        raise HTTPException(status_code=404, detail="Product not found")
    repo = get_product_repository()
    await asyncio.to_thread(repo.upsert_b2c_price, int(doc["wc_id"]), body.b2c_price, body.markup)
    _clear_home_rails_cache()
    return await asyncio.to_thread(woo.get_admin_product, product_id)


@api_router.post("/admin/pricing/markup")
async def admin_set_default_markup(body: B2CMarkupBody, _admin=Depends(get_current_admin)):
    from repositories.product_repository import get_product_repository

    repo = get_product_repository()
    await asyncio.to_thread(repo.set_default_markup, float(body.markup))
    _clear_home_rails_cache()
    return {"ok": True, "markup": float(body.markup)}


@api_router.get("/admin/pricing/public-bands")
async def admin_public_price_bands(_admin=Depends(get_current_admin)):
    from repositories.product_repository import get_product_repository
    from wholesale import PARTS_PUBLIC_PRICE_BANDS, PUBLIC_PRICE_BANDS

    repo = get_product_repository()
    try:
        rows = await asyncio.to_thread(repo.list_public_price_bands)
    except Exception:
        rows = []
    if not rows:
        rows = [
            {"cost_min": lo, "cost_max": hi, "public_price": pub, "sort_order": i}
            for i, (lo, hi, pub) in enumerate(PUBLIC_PRICE_BANDS)
        ]
    parts = [
        {"cost_min": lo, "cost_max": hi, "public_price": pub, "sort_order": i}
        for i, (lo, hi, pub) in enumerate(PARTS_PUBLIC_PRICE_BANDS)
    ]
    return {
        "items": rows,
        "parts_items": parts,
        "applies_to": "guests_and_personal_accounts",
        "accessories_note": "Accessories, Hoco, glass, covers, repairing tools",
        "parts_note": "Phone repair parts on brand/model pages",
    }


@api_router.post("/admin/pricing/sync-public-prices")
async def admin_sync_public_prices(_admin=Depends(get_current_admin)):
    """Persist accessory public_price columns from band table / PUBLIC_PRICE_BANDS."""
    woo = get_woo_db()
    if not hasattr(woo, "sync_accessory_public_prices"):
        raise HTTPException(status_code=501, detail="Catalog MySQL required")
    return await asyncio.to_thread(woo.sync_accessory_public_prices)


# ---------------- Catalog MySQL routes (u552904336_samappdb) ----------------
def _woo_or_503():
    woo = get_woo_db()
    if not woo.configured():
        raise HTTPException(
            status_code=503,
            detail="Catalog MySQL not configured. Set CATALOG_MYSQL_* / DB_* in backend/.env",
        )
    return woo


@api_router.get("/woo/health")
async def woo_health(_admin=Depends(get_current_admin)):
    return get_woo_db().health()


@api_router.post("/woo/warm")
async def woo_warm_cache(_admin=Depends(get_current_admin)):
    """Admin-only: public warm was a cheap DoS / catalog-load amplifier."""
    woo = _woo_or_503()
    try:
        return await asyncio.to_thread(woo.warm_catalog)
    except Exception as exc:
        raise safe_http_error(502, "Catalog warm failed", exc, log_msg="woo warm") from exc


@api_router.get("/woo/stats")
async def woo_stats(_admin=Depends(get_current_admin)):
    woo = _woo_or_503()
    try:
        return woo.stats()
    except Exception as exc:
        raise safe_http_error(502, "Catalog stats failed", exc, log_msg="woo stats") from exc


@api_router.get("/woo/categories")
def woo_categories(parent: Optional[int] = None):
    woo = _woo_or_503()
    try:
        return {"items": woo.list_categories(parent=parent), "source": "catalog_mysql"}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@api_router.get("/woo/models")
def woo_models(brand: Optional[str] = None):
    woo = _woo_or_503()
    try:
        return {"items": woo.list_models(brand=brand), "source": "catalog_mysql"}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@api_router.get("/woo/brands/{brand}/models")
def woo_brand_models(brand: str):
    woo = _woo_or_503()
    try:
        return woo.list_models(brand=brand)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@api_router.get("/woo/products")
def woo_list_products(
    q: Optional[str] = None,
    category: Optional[str] = None,
    brand: Optional[str] = None,
    subcategory: Optional[str] = None,
    model: Optional[str] = None,
    model_wc_id: Optional[int] = None,
    leaf_category: Optional[str] = None,
    in_stock: Optional[bool] = None,
    limit: int = 48,
    offset: int = 0,
    viewer=Depends(get_optional_user),
):
    woo = _woo_or_503()
    try:
        result = woo.list_products(
            q=q,
            category=category,
            brand=brand,
            subcategory=subcategory,
            model=model,
            model_wc_id=model_wc_id,
            leaf_category=leaf_category,
            in_stock=in_stock,
            limit=min(limit, 200),
            offset=offset,
        )
        result["items"] = sanitize_products(result["items"], viewer)
        return result
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@api_router.get("/woo/products/slug/{slug}")
def woo_get_product_by_slug(slug: str, viewer=Depends(get_optional_user)):
    woo = _woo_or_503()
    try:
        doc = woo.get_product_by_slug(slug)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    if not doc:
        raise HTTPException(status_code=404, detail="Product not found")
    return sanitize_product(doc, viewer)


@api_router.get("/woo/products/{wc_id}")
def woo_get_product(wc_id: int, viewer=Depends(get_optional_user)):
    woo = _woo_or_503()
    try:
        doc = woo.get_product(wc_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    if not doc:
        raise HTTPException(status_code=404, detail="Product not found")
    return sanitize_product(doc, viewer)


@api_router.post("/stock/purchase")
async def purchase_stock(body: StockPurchase, request: Request, _admin=Depends(get_current_admin)):
    """Decrement stock — admin only. Customer checkout uses POST /orders."""
    rate_limit(request, "stock_purchase", limit=10, window_sec=60)
    lines = [i.model_dump() if hasattr(i, "model_dump") else i.dict() for i in body.items]
    if not lines:
        raise HTTPException(status_code=400, detail="No items")
    if _woo_catalog_enabled():
        try:
            updated = await asyncio.to_thread(get_woo_db().decrement_stock, lines)
            return {"ok": True, "updated": updated}
        except ValueError as e:
            raise HTTPException(status_code=400, detail="Insufficient stock") from e
        except Exception as exc:
            raise safe_http_error(502, "Stock update failed", exc, log_msg="stock purchase") from exc
    if USE_MEMORY:
        try:
            updated = memory_store.decrement_stock(lines)
            return {"ok": True, "updated": updated}
        except ValueError as e:
            raise HTTPException(status_code=400, detail="Insufficient stock") from e
    raise HTTPException(status_code=501, detail="Stock purchase requires WooCommerce or USE_MEMORY=1")


@api_router.get("/admin/products")
async def admin_list_products(
    q: Optional[str] = None,
    limit: int = 80,
    offset: int = 0,
    sort: str = "date_desc",
    in_stock: Optional[bool] = None,
    new_arrival: Optional[bool] = None,
    _admin=Depends(get_current_admin),
):
    """List admin products. Pass in_stock=false for exact Woo out-of-stock rows."""

    def _list_admin_memory():
        try:
            return memory_store.list_admin_products(
                q=q,
                limit=limit,
                offset=offset,
                sort=sort or "date_desc",
                in_stock=in_stock,
                new_arrival=new_arrival,
            )
        except TypeError:
            return memory_store.list_admin_products(q=q, limit=limit, offset=offset)

    def _list_admin_catalog():
        if _woo_catalog_enabled():
            try:
                fn = getattr(get_woo_db(), "list_admin_products", None)
                if callable(fn):
                    try:
                        return fn(
                            q=q,
                            limit=limit,
                            offset=offset,
                            sort=sort or "date_desc",
                            in_stock=in_stock,
                            new_arrival=new_arrival,
                        )
                    except TypeError:
                        try:
                            return fn(
                                q=q,
                                limit=limit,
                                offset=offset,
                                sort=sort or "date_desc",
                                in_stock=in_stock,
                            )
                        except TypeError:
                            return fn(q=q, limit=limit, offset=offset)
                return get_woo_db().filter_products(
                    q=q,
                    limit=limit,
                    offset=offset,
                    sort=sort or "date_desc",
                    in_stock=in_stock,
                    new_arrival=new_arrival,
                    user={
                        "role": "admin",
                        "accountType": "b2b",
                        "isWholesale": True,
                        "wholesaleStatus": "approved",
                    },
                )
            except Exception as exc:
                if _is_mysql_quota_error(exc) or _is_catalog_connectivity_error(exc):
                    _enable_memory_catalog_fallback(str(exc))
                    return _list_admin_memory()
                raise
        if USE_MEMORY:
            return _list_admin_memory()
        raise HTTPException(status_code=501, detail="Admin stock requires WooCommerce or USE_MEMORY=1")

    return await asyncio.to_thread(_list_admin_catalog)


@api_router.get("/admin/products/{product_id}")
async def admin_get_product(product_id: str, _admin=Depends(get_current_admin)):
    if _woo_catalog_enabled():
        doc = await asyncio.to_thread(get_woo_db().get_admin_product, product_id)
        if not doc:
            raise HTTPException(status_code=404, detail="Product not found")
        return doc
    raise HTTPException(status_code=501, detail="Admin product requires WooCommerce")


def _queue_restock_if_available(background_tasks: BackgroundTasks, product_id: str, product: Optional[dict]) -> None:
    qty = 0
    in_stock = False
    if product:
        in_stock = bool(product.get("in_stock"))
        try:
            qty = int(product.get("stock_quantity") or 0)
        except (TypeError, ValueError):
            qty = 0
    if not (in_stock or qty > 0):
        return

    async def _run() -> None:
        from jobs.alert_emails import process_restock_for_product

        await process_restock_for_product(product_id)

    background_tasks.add_task(_run)


@api_router.patch("/admin/products/{product_id}")
async def admin_update_stock(
    product_id: str,
    body: StockUpdate,
    background_tasks: BackgroundTasks,
    _admin=Depends(get_current_admin),
):
    b2c = body.b2c_price if body.b2c_price is not None else body.retailPrice
    wholesale = body.regularPrice
    price_edit = b2c is not None or wholesale is not None
    if _woo_catalog_enabled() and price_edit and hasattr(get_woo_db(), "update_product_admin"):
        try:
            updated = await asyncio.to_thread(
                get_woo_db().update_product_admin,
                product_id,
                stock_quantity=body.stock_quantity,
                in_stock=body.in_stock,
                regular_price=wholesale,
                b2c_price=b2c,
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc))
        if not updated:
            raise HTTPException(status_code=404, detail="Product not found")
        _queue_restock_if_available(background_tasks, product_id, updated)
        _clear_home_rails_cache()
        return updated
    if body.stock_quantity is None and body.in_stock is None:
        raise HTTPException(status_code=400, detail="No product fields to update")
    if _woo_catalog_enabled():
        try:
            if body.in_stock is not None and hasattr(get_woo_db(), "update_product_admin"):
                updated = await asyncio.to_thread(
                    get_woo_db().update_product_admin,
                    product_id,
                    stock_quantity=body.stock_quantity,
                    in_stock=body.in_stock,
                )
            else:
                updated = await asyncio.to_thread(get_woo_db().update_product_stock, product_id, body.stock_quantity)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc))
        if not updated:
            raise HTTPException(status_code=404, detail="Product not found")
        _queue_restock_if_available(background_tasks, product_id, updated)
        return updated
    if USE_MEMORY:
        updated = memory_store.update_product_stock(product_id, body.stock_quantity)
        if not updated:
            raise HTTPException(status_code=404, detail="Product not found")
        _queue_restock_if_available(background_tasks, product_id, updated)
        return updated
    raise HTTPException(status_code=501, detail="Admin stock requires WooCommerce or USE_MEMORY=1")


@api_router.put("/admin/products/{product_id}/edit")
async def admin_edit_product(
    product_id: str,
    body: AdminProductEdit,
    background_tasks: BackgroundTasks,
    _admin=Depends(get_current_admin),
):
    """Update price, sale, public override, image, and/or stock for a catalog product."""
    if not _woo_catalog_enabled():
        raise HTTPException(status_code=501, detail="Catalog MySQL required for product edits")

    woo = get_woo_db()
    if not hasattr(woo, "update_product_admin"):
        raise HTTPException(status_code=501, detail="Catalog service missing update_product_admin")
    try:
        updated = await asyncio.to_thread(
            woo.update_product_admin,
            product_id,
            stock_quantity=body.stock_quantity,
            in_stock=body.in_stock,
            regular_price=body.regular_price,
            sale_price=body.sale_price,
            clear_sale=body.clear_sale,
            b2c_price=body.b2c_price,
            clear_b2c=body.clear_b2c,
            compare_at_price=body.compare_at_price,
            image_url=body.image_url,
            clear_image=body.clear_image,
            taxonomy_top=body.taxonomy_top,
            taxonomy_sub=body.taxonomy_sub,
            new_arrival=body.new_arrival,
            name=body.name,
            description=body.description,
            short_description=body.short_description,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Product not found")
    if body.stock_quantity is not None:
        _queue_restock_if_available(background_tasks, product_id, updated)
    _clear_home_rails_cache()
    return updated


class AdminNewArrivalBody(BaseModel):
    new_arrival: bool


@api_router.put("/admin/products/{product_id}/new-arrival")
async def admin_set_new_arrival(
    product_id: str,
    body: AdminNewArrivalBody,
    _admin=Depends(get_current_admin),
):
    """Toggle admin-curated New Arrivals flag (controls /new + home carousel)."""
    if not _woo_catalog_enabled():
        raise HTTPException(status_code=501, detail="Catalog MySQL required")
    woo = get_woo_db()
    if not hasattr(woo, "update_product_admin"):
        raise HTTPException(status_code=501, detail="Catalog service missing update_product_admin")
    try:
        updated = await asyncio.to_thread(
            woo.update_product_admin,
            product_id,
            new_arrival=bool(body.new_arrival),
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Product not found")
    _clear_home_rails_cache()
    return {
        "id": updated.get("id") or product_id,
        "wc_id": updated.get("wc_id"),
        "new_arrival": bool(updated.get("new_arrival")),
        "title": updated.get("title") or updated.get("name") or "",
    }


@api_router.post("/admin/products")
async def admin_create_product(body: AdminProductCreate, _admin=Depends(get_current_admin)):
    if not _woo_catalog_enabled():
        raise HTTPException(status_code=501, detail="Catalog MySQL required to add products")
    woo = get_woo_db()
    if not hasattr(woo, "create_product_admin"):
        raise HTTPException(status_code=501, detail="Product create is not available")
    b2b = body.b2b_price if body.b2b_price is not None else body.regular_price
    try:
        created = await asyncio.to_thread(
            woo.create_product_admin,
            name=body.name,
            sku=body.sku or "",
            regular_price=b2b,
            b2c_price=body.b2c_price,
            image_url=body.image_url or "",
            description=body.description or "",
            stock_quantity=body.stock_quantity,
            taxonomy_top=body.taxonomy_top,
            taxonomy_sub=body.taxonomy_sub,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    _clear_home_rails_cache()
    return created


@api_router.delete("/admin/products/{product_id}")
async def admin_delete_product(product_id: str, _admin=Depends(get_current_admin)):
    if not _woo_catalog_enabled():
        raise HTTPException(status_code=501, detail="Catalog MySQL required to delete products")
    woo = get_woo_db()
    if not hasattr(woo, "delete_product_admin"):
        raise HTTPException(status_code=501, detail="Product delete is not available")
    try:
        ok = await asyncio.to_thread(woo.delete_product_admin, product_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(status_code=404, detail="Product not found")
    _clear_home_rails_cache()
    return {"ok": True}


@api_router.post("/admin/products/{product_id}/image")
async def admin_upload_product_image(
    product_id: str,
    request: Request,
    file: UploadFile = File(...),
    _admin=Depends(get_current_admin),
):
    """Upload a product image override (served from /uploads/products/).

    Uploads are normalized to a white-background 1080×1080 JPEG to match
    existing catalogue images.
    """
    if not _woo_catalog_enabled():
        raise HTTPException(status_code=501, detail="Catalog MySQL required")
    woo = get_woo_db()
    doc = await asyncio.to_thread(woo.get_product_by_uuid, product_id, False)
    if not doc or not doc.get("wc_id"):
        raise HTTPException(status_code=404, detail="Product not found")

    data = await file.read()
    # Reject non-images / polyglots before Pillow processing.
    assert_safe_image_bytes(data, max_bytes=8 * 1024 * 1024)

    from product_image_process import process_product_upload_safe

    # Admin crop UI uploads finished squares named product-crop-*.jpg — keep framing.
    fname_hint = (file.filename or "").lower()
    preserve_crop = "product-crop" in fname_hint or (request.query_params.get("preserve_crop") or "") in {
        "1",
        "true",
        "yes",
    }
    processed = await asyncio.to_thread(process_product_upload_safe, data, preserve_crop=preserve_crop)
    if processed.get("processed"):
        data = processed["data"]
        ext = processed["ext"]
    else:
        ext = assert_safe_image_bytes(data, max_bytes=8 * 1024 * 1024)

    upload_dir = ROOT_DIR / "uploads" / "products"
    upload_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{int(doc['wc_id'])}_{int(time.time())}{ext}"
    dest = (upload_dir / fname).resolve()
    if not str(dest).startswith(str(upload_dir.resolve())):
        raise HTTPException(status_code=400, detail="Invalid upload path")
    dest.write_bytes(data)

    # Public absolute URL so samphone.pt can sideload the file into Woo media.
    public_base = (
        os.environ.get("PUBLIC_SITE_URL")
        or os.environ.get("SITE_URL")
        or os.environ.get("WC_SITE_URL")
        or "https://www.samphone.pt"
    ).strip().rstrip("/")
    if "127.0.0.1" in public_base or "localhost" in public_base:
        public_base = "https://www.samphone.pt"
    if public_base.startswith("http://"):
        public_base = "https://" + public_base[len("http://") :]
    if "://" in public_base and "www.samphone.pt" not in public_base and "samphone.pt" in public_base:
        public_base = public_base.replace("://samphone.pt", "://www.samphone.pt")
    image_url = f"{public_base}/uploads/products/{fname}"
    try:
        await asyncio.to_thread(woo.update_product_admin, product_id, image_url=image_url)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)[:300]) from exc
    _clear_home_rails_cache()
    updated = await asyncio.to_thread(woo.get_admin_product, product_id)
    return {
        "ok": True,
        "image_url": image_url,
        "product": updated,
        "processed": bool(processed.get("processed")),
        "size": "1080x1080",
        "pushed_to_pt": True,
    }


@api_router.get("/admin/stats")
async def admin_stats(_admin=Depends(get_current_admin)):
    if USE_MEMORY or _app_mysql_enabled():
        stats = await data_store.admin_stats(db)
        if _woo_catalog_enabled():
            try:
                woo_stats = await asyncio.to_thread(get_woo_db().admin_stats)
                # Catalog stock figures still come from WooCommerce clone.
                stats["total_products"] = woo_stats.get("total_products", stats.get("total_products", 0))
                stats["low_stock"] = woo_stats.get("low_stock", stats.get("low_stock", 0))
                stats["out_of_stock"] = woo_stats.get("out_of_stock", stats.get("out_of_stock", 0))
            except Exception:
                pass
        return stats
    if _woo_catalog_enabled():
        # No app order store — return catalog stats with zero app orders.
        stats = await asyncio.to_thread(get_woo_db().admin_stats)
        stats["total_orders"] = 0
        stats["total_revenue"] = 0
        stats["total_customers"] = 0
        return stats
    raise HTTPException(status_code=501, detail="Admin stats require WooCommerce, app MySQL, or USE_MEMORY=1")


@api_router.get("/admin/orders")
async def admin_list_orders(
    limit: int = 2000,
    source: Optional[str] = None,
    _admin=Depends(get_current_admin),
):
    """List app orders and live WooCommerce website orders (newest first)."""
    fetch_limit = max(1, min(int(limit or 2000), 5000))
    source_norm = (source or "").strip().lower()
    if source_norm in {"website", "woocommerce", "wc"}:
        source_norm = "website"
    elif source_norm not in {"", "all", "app"}:
        source_norm = ""

    app_rows: list[dict] = []
    website_rows: list[dict] = []

    if source_norm in {"", "all", "app"}:
        if USE_MEMORY or _app_mysql_enabled():
            try:
                raw_app = await data_store.list_all_orders(limit=fetch_limit, mongo_db=db)
                for o in raw_app:
                    row = dict(o)
                    row["source"] = _normalize_order_channel(row.get("source"), order_id=str(row.get("id") or ""))
                    app_rows.append(row)
            except Exception as exc:
                logger.warning("Failed to load app orders: %s", exc)
        elif source_norm == "app":
            raise HTTPException(status_code=501, detail="Admin orders require app MySQL or USE_MEMORY=1")

    if source_norm in {"", "all", "website"}:
        try:
            woo = get_woo_db()
            if woo.configured():
                website_rows = await asyncio.to_thread(woo.list_woocommerce_orders, fetch_limit)
                for row in website_rows:
                    # WooCommerce live shop = samphone.pt
                    row["source"] = "website"
        except Exception as exc:
            logger.warning("Failed to load website orders: %s", exc)

    if source_norm == "app":
        merged = app_rows
    elif source_norm == "website":
        merged = website_rows
    else:
        merged = app_rows + website_rows

    def _sort_key(o: dict):
        raw = str(o.get("created_at") or "").strip()
        if not raw:
            return datetime.min.replace(tzinfo=timezone.utc)
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return datetime.min.replace(tzinfo=timezone.utc)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    merged.sort(key=_sort_key, reverse=True)  # newest → oldest
    # Safety: never show unfinished WooCommerce checkouts on the real Orders page.
    draft_statuses = {"checkout_draft", "checkout-draft", "wc-checkout-draft"}
    items = [
        o
        for o in merged
        if str(o.get("status") or "").strip().lower() not in draft_statuses
        and str(o.get("wc_status") or "").strip().lower() not in draft_statuses
    ][:fetch_limit]
    return {
        "items": items,
        "counts": {
            "all": len(app_rows) + len(website_rows),
            "website": len(website_rows),
            "app": len(app_rows),
        },
        "source": source_norm or "all",
    }


@api_router.get("/admin/checkout-drafts")
async def admin_list_checkout_drafts(
    limit: int = 200,
    _admin=Depends(get_current_admin),
):
    """Abandoned / unfinished WooCommerce checkouts — not real paid orders."""
    fetch_limit = max(1, min(int(limit or 200), 1000))
    items: list[dict] = []
    try:
        woo = get_woo_db()
        if woo.configured() and hasattr(woo, "list_woocommerce_checkout_drafts"):
            items = await asyncio.to_thread(woo.list_woocommerce_checkout_drafts, fetch_limit)
            for row in items:
                row["source"] = "website"
                row["kind"] = "checkout_draft"
                row["status"] = "checkout_draft"
    except Exception as exc:
        logger.warning("Failed to load checkout drafts: %s", exc)
    return {
        "items": items,
        "counts": {"checkout_drafts": len(items)},
        "title": "Abandoned checkouts",
        "description": (
            "Customers started checkout on the website but did not finish payment. "
            "These are not confirmed orders."
        ),
    }


@api_router.get("/admin/orders/{order_id}")
async def admin_get_order(order_id: str, _admin=Depends(get_current_admin)):
    raw_id = (order_id or "").strip()
    if USE_MEMORY or _app_mysql_enabled():
        doc = await data_store.get_admin_order(raw_id, db)
        if doc:
            row = dict(doc)
            row["source"] = _normalize_order_channel(row.get("source"), order_id=str(row.get("id") or raw_id))
            return row

    # WooCommerce website orders use ids like wc-50903
    try:
        woo = get_woo_db()
        if woo.configured():
            wc_doc = await asyncio.to_thread(woo.get_woocommerce_order, raw_id)
            if wc_doc:
                wc_doc["source"] = "website"
                return wc_doc
    except Exception as exc:
        logger.warning("Failed to load website order %s: %s", raw_id, exc)

    raise HTTPException(status_code=404, detail="Order not found")


class AdminOrderEdit(BaseModel):
    status: Optional[str] = Field(default=None, max_length=64)
    customer_email: Optional[str] = Field(default=None, max_length=255)
    customer_name: Optional[str] = Field(default=None, max_length=255)
    full_name: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=64)
    address: Optional[str] = Field(default=None, max_length=512)
    city: Optional[str] = Field(default=None, max_length=128)
    postal_code: Optional[str] = Field(default=None, max_length=32)
    country: Optional[str] = Field(default=None, max_length=8)
    shipping_method: Optional[str] = Field(default=None, max_length=64)
    shipping_cost: Optional[float] = Field(default=None, ge=0)
    total: Optional[float] = Field(default=None, ge=0)
    subtotal: Optional[float] = Field(default=None, ge=0)
    notes: Optional[str] = Field(default=None, max_length=4000)
    company_name: Optional[str] = Field(default=None, max_length=255)
    fatura_number: Optional[str] = Field(default=None, max_length=64)
    fatura_date: Optional[str] = Field(default=None, max_length=32)
    items: Optional[list[dict]] = None
    vat_number: Optional[str] = Field(default=None, max_length=64)
    payment_method: Optional[str] = Field(default=None, max_length=64)
    tracking_number: Optional[str] = Field(default=None, max_length=128)
    carrier: Optional[str] = Field(default=None, max_length=64)


def _normalize_admin_order_edit_fields(fields: dict) -> dict:
    """Keep line items fatura-ready and keep total in sync with lines + shipping."""
    out = dict(fields)
    items = out.get("items")
    if isinstance(items, list):
        normalized: list[dict] = []
        goods = 0.0
        for raw in items:
            if not isinstance(raw, dict):
                continue
            title = str(raw.get("title") or raw.get("name") or "Item").strip() or "Item"
            try:
                qty = max(1, int(float(raw.get("quantity") or raw.get("qty") or 1)))
            except (TypeError, ValueError):
                qty = 1
            try:
                unit = float(raw.get("price") or raw.get("unit_price") or 0)
            except (TypeError, ValueError):
                unit = 0.0
            line_total = round(unit * qty, 2)
            goods += line_total
            item_id = raw.get("order_item_id")
            normalized.append(
                {
                    "order_item_id": str(item_id).strip() if item_id not in (None, "") else "",
                    "title": title,
                    "name": title,
                    "quantity": qty,
                    "qty": qty,
                    "price": round(unit, 2),
                    "line_total": line_total,
                }
            )
        out["items"] = normalized
        out["subtotal"] = round(goods, 2)
        try:
            ship = float(out["shipping_cost"]) if out.get("shipping_cost") is not None else 0.0
        except (TypeError, ValueError):
            ship = 0.0
        # Line edits must move the panel total — ignore a stale typed total from the form.
        out["total"] = round(goods + max(0.0, ship), 2)
    return out


@api_router.put("/admin/orders/{order_id}")
async def admin_edit_order(
    order_id: str,
    body: AdminOrderEdit,
    _admin=Depends(get_current_admin),
):
    """Edit customer / address / status / notes / fatura lines on an app or website order."""
    raw_id = (order_id or "").strip()
    if not raw_id:
        raise HTTPException(status_code=400, detail="Order id is required")
    fields = _normalize_admin_order_edit_fields(
        {k: v for k, v in body.model_dump().items() if v is not None}
    )
    if not fields:
        raise HTTPException(status_code=400, detail="No fields to update")

    # App / EU shop orders first.
    if USE_MEMORY or _app_mysql_enabled():
        try:
            updated = await data_store.update_admin_order(raw_id, fields, db)
            if updated:
                row = dict(updated)
                row["source"] = _normalize_order_channel(row.get("source"), order_id=str(row.get("id") or raw_id))
                return row
        except Exception as exc:
            logger.warning("Admin edit app order %s failed: %s", raw_id, exc)

    # WooCommerce website orders (wc-…).
    try:
        woo = get_woo_db()
        if woo.configured() and hasattr(woo, "update_woocommerce_order"):
            wc_doc = await asyncio.to_thread(woo.update_woocommerce_order, raw_id, fields)
            if wc_doc:
                wc_doc["source"] = "website"
                return wc_doc
    except Exception as exc:
        logger.warning("Admin edit website order %s failed: %s", raw_id, exc)
        raise HTTPException(status_code=502, detail="Could not update website order") from exc

    raise HTTPException(status_code=404, detail="Order not found")


@api_router.delete("/admin/orders/{order_id}")
async def admin_delete_order(order_id: str, _admin=Depends(get_current_admin)):
    """Delete an app order, or trash a WooCommerce website order."""
    raw_id = (order_id or "").strip()
    if not raw_id:
        raise HTTPException(status_code=400, detail="Order id is required")

    if USE_MEMORY or _app_mysql_enabled():
        try:
            deleted = await data_store.delete_admin_order(raw_id, db)
            if deleted:
                return {"ok": True, "id": raw_id, "source": "samphone.eu"}
        except Exception as exc:
            logger.warning("Admin delete app order %s failed: %s", raw_id, exc)

    try:
        woo = get_woo_db()
        if woo.configured() and hasattr(woo, "delete_woocommerce_order"):
            trashed = await asyncio.to_thread(woo.delete_woocommerce_order, raw_id)
            if trashed:
                return {"ok": True, "id": raw_id, "source": "website", "trashed": True}
    except Exception as exc:
        logger.warning("Admin delete website order %s failed: %s", raw_id, exc)
        raise HTTPException(status_code=502, detail="Could not delete website order") from exc

    raise HTTPException(status_code=404, detail="Order not found")


@api_router.post("/admin/orders/{order_id}/return-amount")
async def admin_return_order_amount(order_id: str, _admin=Depends(get_current_admin)):
    """Send the captured Stripe payment back. This is the only refund path."""
    import stripe_service

    raw_id = (order_id or "").strip()
    if not raw_id:
        raise HTTPException(status_code=400, detail="Order id is required")
    if not (USE_MEMORY or _app_mysql_enabled()):
        raise HTTPException(status_code=501, detail="Order refunds require app storage")

    existing = await data_store.get_admin_order(raw_id, db)
    if not existing:
        raise HTTPException(status_code=404, detail="Order not found")

    status = str(existing.get("status") or "").strip().lower()
    if status == "refunded":
        return existing
    if str(existing.get("payment_state") or "").strip().lower() == "awaiting_payment":
        raise HTTPException(status_code=400, detail="This order has no captured payment to return")

    pi = (
        existing.get("stripe_payment_intent_id")
        or existing.get("stripe_checkout_session_id")
        or ""
    ).strip()
    if not pi:
        raise HTTPException(status_code=400, detail="This order has no Stripe payment to return")
    if not os.environ.get("STRIPE_SECRET_KEY"):
        raise HTTPException(status_code=503, detail="Stripe is not configured for refunds")

    try:
        await asyncio.to_thread(stripe_service.refund_payment_intent, pi)
    except Exception as exc:
        msg = str(exc).lower()
        if "already been refunded" in msg or "already_refunded" in msg:
            logger.info("Stripe refund already done for order %s: %s", raw_id, exc)
        else:
            logger.warning("Stripe refund failed for order %s: %s", raw_id, exc)
            raise HTTPException(status_code=502, detail="Payment refund failed") from exc

    updated = await data_store.update_order_status_by_id(raw_id, "refunded", db)
    return updated or {**existing, "status": "refunded"}


async def _load_admin_order_doc(order_id: str) -> dict:
    """Resolve app or WooCommerce order for admin fatura actions."""
    raw_id = (order_id or "").strip()
    if not raw_id:
        raise HTTPException(status_code=400, detail="Order id is required")
    if USE_MEMORY or _app_mysql_enabled():
        doc = await data_store.get_admin_order(raw_id, db)
        if doc:
            row = dict(doc)
            row["source"] = _normalize_order_channel(row.get("source"), order_id=str(row.get("id") or raw_id))
            return row
    try:
        woo = get_woo_db()
        if woo.configured():
            wc_doc = await asyncio.to_thread(woo.get_woocommerce_order, raw_id)
            if wc_doc:
                wc_doc["source"] = "website"
                return wc_doc
    except Exception as exc:
        logger.warning("Failed to load order %s for fatura: %s", raw_id, exc)
    raise HTTPException(status_code=404, detail="Order not found")


@api_router.get("/admin/orders/{order_id}/fatura.pdf")
async def admin_download_fatura(order_id: str, _admin=Depends(get_current_admin)):
    """Download provisional Portuguese-style ORIGINAL fatura PDF."""
    from fastapi.responses import Response
    from fatura_service import build_fatura_pdf_bytes, fatura_filename

    order = await _load_admin_order_doc(order_id)
    try:
        pdf = await asyncio.to_thread(build_fatura_pdf_bytes, order)
    except Exception as exc:
        logger.exception("Fatura PDF failed for %s", order_id)
        raise HTTPException(status_code=500, detail="Could not generate fatura PDF") from exc
    filename = fatura_filename(order)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@api_router.post("/admin/orders/{order_id}/fatura/email")
async def admin_email_fatura(order_id: str, _admin=Depends(get_current_admin)):
    """Generate fatura PDF and email it to the customer."""
    from email_service import send_fatura_email
    from fatura_service import build_fatura_pdf_bytes, fatura_filename

    order = await _load_admin_order_doc(order_id)
    email_addr = str(
        order.get("customer_email") or order.get("email") or order.get("billing_email") or ""
    ).strip()
    if not email_addr:
        raise HTTPException(status_code=400, detail="This order has no customer email")
    try:
        pdf = await asyncio.to_thread(build_fatura_pdf_bytes, order)
        filename = fatura_filename(order)
        ok = await asyncio.to_thread(send_fatura_email, order, pdf, filename)
    except Exception as exc:
        logger.exception("Fatura email failed for %s", order_id)
        raise HTTPException(status_code=500, detail="Could not send fatura email") from exc
    if not ok:
        raise HTTPException(status_code=503, detail="Email could not be sent (check SMTP)")
    return {"ok": True, "email": email_addr, "filename": filename}


@api_router.get("/admin/users")
async def admin_list_users(_admin=Depends(get_current_admin)):
    """App + optional Clerk directory. Fast list — personal discounts load on user detail."""
    global _admin_users_list_cache
    import time as _time

    now = _time.monotonic()
    if _admin_users_list_cache and now - _admin_users_list_cache[0] < _ADMIN_USERS_LIST_TTL:
        return _admin_users_list_cache[1]

    async def _load_app() -> list[dict]:
        if not (USE_MEMORY or _app_mysql_enabled()):
            return []
        try:
            # list_users already returns user_public_wholesale rows — do not N+1 enrich.
            return await data_store.list_users(db)
        except Exception:
            logger.exception("Admin list app users failed")
            return []

    app_users, clerk_users = await asyncio.gather(
        _load_app(),
        asyncio.to_thread(_clerk_list_admin_users),
    )
    merged = _merge_admin_users(app_users, clerk_users)
    if not merged and not app_users and not clerk_users:
        if not (USE_MEMORY or _app_mysql_enabled()):
            raise HTTPException(status_code=501, detail="Admin users require app MySQL, Clerk, or USE_MEMORY=1")
    # Never cache an empty result — a transient MySQL/Clerk blip would blank the admin panel.
    if merged:
        _admin_users_list_cache = (_time.monotonic(), merged)
    return merged


@api_router.get("/admin/users/search")
async def admin_search_users(q: str = "", limit: int = 2000, _admin=Depends(get_current_admin)):
    if USE_MEMORY or _app_mysql_enabled():
        fetch = max(1, min(int(limit or 2000), 5000))
        return await data_store.search_users(q=q, limit=fetch, mongo_db=db)
    raise HTTPException(status_code=501, detail="Admin users require app MySQL or USE_MEMORY=1")


@api_router.get("/admin/users/website")
@api_router.get("/admin/customers/website")
async def admin_list_website_customers(
    q: str = "",
    limit: int = 2000,
    offset: int = 0,
    _admin=Depends(get_current_admin),
):
    """
    WooCommerce / WordPress customers from the catalog MySQL clone (`wp_users`).
    Same DB as products — no extra env keys. Optional later: live sync if the clone lags.
    """
    from wp_auth import list_um_approved_dealers, list_website_customers, sync_pt_approval_onto_app_users

    try:
        await asyncio.to_thread(sync_pt_approval_onto_app_users)
    except Exception:
        logger.warning("Could not copy samphone.pt approval onto app accounts", exc_info=True)

    result = await asyncio.to_thread(
        list_website_customers,
        q=q,
        limit=limit,
        offset=offset,
    )
    items = list(result.get("items") or [])
    try:
        dealers = await asyncio.to_thread(list_um_approved_dealers)
    except Exception:
        logger.warning("Could not merge UM-approved dealers into website customers", exc_info=True)
        dealers = []
    seen = {(row.get("email") or "").strip().lower() for row in items if row.get("email")}
    needle = (q or "").strip().lower()
    for dealer in dealers:
        email = (dealer.get("email") or "").strip().lower()
        if needle and needle not in " ".join(
            str(dealer.get(k) or "") for k in ("email", "name", "businessName", "vatNumber")
        ).lower():
            continue
        if email and email in seen:
            dealer_signal = bool(
                dealer.get("isWholesaleRole")
                or (dealer.get("businessName") or "").strip()
                or (dealer.get("vatNumber") or "").strip()
            )
            if not dealer_signal:
                continue
            for row in items:
                if (row.get("email") or "").strip().lower() == email:
                    row["accountType"] = "b2b"
                    row["wholesaleStatus"] = row.get("wholesaleStatus") or "approved"
                    row["isWholesale"] = True
                    row["isWholesaleRole"] = bool(row.get("isWholesaleRole") or dealer.get("isWholesaleRole"))
                    row["source"] = row.get("source") or "website"
                    row["businessName"] = row.get("businessName") or dealer.get("businessName") or ""
                    row["vatNumber"] = row.get("vatNumber") or dealer.get("vatNumber") or ""
                    break
            continue
        if email:
            seen.add(email)
        items.append(dealer)

    # Annotate app accounts and prefer app wholesale status (source of truth for B2B prices).
    app_by_email: dict[str, dict] = {}
    if USE_MEMORY or _app_mysql_enabled():
        try:
            app_users = await data_store.list_users(db)
            app_by_email = {
                (u.get("email") or "").strip().lower(): u
                for u in app_users
                if (u.get("email") or "").strip()
            }
        except Exception:
            logger.debug("Could not load app users for website-customer overlay", exc_info=True)
    for row in items:
        email = (row.get("email") or "").strip().lower()
        app = app_by_email.get(email) if email else None
        row["has_app_account"] = bool(app)
        row["source"] = "website"
        # Prefer EU/app approval when the admin already approved on samphone.eu.
        app_status = str((app or {}).get("wholesaleStatus") or "").strip().lower()
        pt_status = str(row.get("wholesaleStatus") or "").strip().lower()
        if app_status == "approved" or bool((app or {}).get("isWholesale")):
            row["accountType"] = "b2b"
            row["wholesaleStatus"] = "approved"
            row["isWholesale"] = True
        elif pt_status == "approved":
            row["accountType"] = "b2b"
            row["wholesaleStatus"] = "approved"
            row["isWholesale"] = True
        else:
            row["isWholesale"] = pt_status == "approved"
        if app and app.get("accountDiscountPercent") is not None:
            row["accountDiscountPercent"] = app.get("accountDiscountPercent")

    result["items"] = items
    # has_more must reflect remaining WP rows, not filtered-out staff on this page.
    try:
      total = int(result.get("total") or 0)
      off = int(result.get("offset") or 0)
      lim = int(result.get("limit") or 0)
      result["has_more"] = (off + lim) < total if lim > 0 else False
    except Exception:
      pass
    return result


async def _resolve_discount_owner(user_id: str, email: str = "") -> dict:
    """
    Map admin UI customer id (app UUID, Clerk user_*, wp-*, or email) to an app users row.
    Special id __all__ = site-wide discount for every signed-in shopper.
    """
    from user_discounts import GLOBAL_DISCOUNT_USER_ID

    uid = (user_id or "").strip()
    em = (email or "").strip().lower()
    if uid == GLOBAL_DISCOUNT_USER_ID or uid.lower() in {"all", "everyone", "*"}:
        return {"id": GLOBAL_DISCOUNT_USER_ID, "email": "", "name": "All customers"}

    is_wp = uid.startswith("wp-") or uid.startswith("wc-")
    resolved_name = ""

    def _quota_or_raise(exc: BaseException) -> None:
        if _is_mysql_quota_error(exc) or "paused after Hostinger" in str(exc):
            raise HTTPException(
                status_code=503,
                detail="Database is temporarily busy (connection limit). Try again in a few minutes.",
            ) from exc

    try:
        user = await data_store.find_user_by_id(uid, db) if uid and not is_wp else None
        if not user and uid.startswith("user_"):
            user = await data_store.find_user_by_clerk_id(uid, db)
        if not user and em and "@" in em:
            user = await data_store.find_user(em, db)
        if not user and uid and "@" in uid:
            user = await data_store.find_user(uid.lower(), db)

        # Admin customer list uses wp-{ID} for WordPress / WooCommerce shoppers.
        if not user and is_wp:
            try:
                from wp_auth import find_wp_user_by_id

                numeric = int(uid.split("-", 1)[1])
                wp = await asyncio.to_thread(find_wp_user_by_id, numeric)
            except Exception:
                wp = None
                logger.warning("WP lookup for discount owner %s failed", uid, exc_info=True)
            if wp:
                wp_email = (wp.get("email") or "").strip().lower()
                resolved_name = (wp.get("name") or "").strip()
                if wp_email and "@" in wp_email:
                    em = em or wp_email
                    user = await data_store.find_user(wp_email, db)

        if not user and (em or uid.startswith("user_") or is_wp):
            # Clerk/WP-only shopper: create a minimal app row so discounts have a real user_id FK.
            import secrets
            import uuid as _uuid
            from datetime import datetime, timezone

            from wholesale import default_wholesale_user_fields

            target_email = em if em and "@" in em else ""
            display_name = resolved_name
            if not target_email and uid.startswith("user_"):
                secret = os.environ.get("CLERK_SECRET_KEY", "").strip()
                if secret:
                    try:
                        resp = await asyncio.to_thread(
                            lambda: __import__("requests").get(
                                f"https://api.clerk.com/v1/users/{uid}",
                                headers={
                                    "Authorization": f"Bearer {secret}",
                                    "User-Agent": "samphone-backend/1.0",
                                },
                                timeout=15,
                            )
                        )
                        if resp.status_code == 200:
                            cu = resp.json() if isinstance(resp.json(), dict) else {}
                            target_email, _ = _clerk_email_from_user(cu)
                            display_name = (
                                f"{cu.get('first_name') or ''} {cu.get('last_name') or ''}".strip()
                                or (cu.get("username") or "")
                            )
                    except Exception:
                        logger.warning("Clerk lookup for discount owner %s failed", uid, exc_info=True)
            if not target_email:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "Could not resolve this website customer. Select them again or include their email."
                        if is_wp
                        else "Customer email is required to assign a discount to this Clerk account."
                    ),
                )
            existing = await data_store.find_user(target_email, db)
            if existing:
                # Link Clerk id when missing so future lookups hit clerk_id.
                if uid.startswith("user_") and not (existing.get("clerk_id") or existing.get("clerkId")):
                    try:
                        await data_store.update_user(
                            target_email, {"clerk_id": uid, "clerkId": uid}, db
                        )
                        existing = await data_store.find_user(target_email, db) or existing
                    except Exception:
                        pass
                user = existing
            else:
                row = {
                    "id": str(_uuid.uuid4()),
                    "email": target_email,
                    "name": display_name or target_email.split("@")[0],
                    "hashed_password": hash_password(secrets.token_urlsafe(24)),
                    "role": "customer",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    **default_wholesale_user_fields(),
                    "accountType": "b2c",
                    "source": "website" if is_wp else "samphone.eu",
                    "clerk_id": uid if uid.startswith("user_") else None,
                }
                await data_store.insert_user(row, db)
                user = await data_store.find_user(target_email, db) or row

        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        return user
    except HTTPException:
        raise
    except Exception as exc:
        _quota_or_raise(exc)
        raise


@api_router.get("/admin/users/{user_id}/discounts")
async def admin_list_user_discounts(
    user_id: str,
    email: str = "",
    _admin=Depends(get_current_admin),
):
    from user_discounts import GLOBAL_DISCOUNT_USER_ID, row_to_public

    if not (USE_MEMORY or _app_mysql_enabled()):
        raise HTTPException(status_code=501, detail="User discounts require app MySQL or USE_MEMORY=1")
    owner = await _resolve_discount_owner(user_id, email)
    owner_id = str(owner.get("id") or user_id)
    rows = await data_store.list_user_discounts(owner_id, db)
    if owner_id != GLOBAL_DISCOUNT_USER_ID:
        try:
            rows = list(rows or []) + list(await data_store.list_user_discounts(GLOBAL_DISCOUNT_USER_ID, db) or [])
        except Exception:
            pass
    return {"items": [row_to_public(r, include_reason=True) for r in rows], "user_id": owner_id}


class UserDiscountBody(BaseModel):
    discount_type: Optional[str] = None
    discountType: Optional[str] = None
    discount_value: Optional[float] = None
    discountValue: Optional[float] = None
    applies_to: Optional[str] = None
    appliesTo: Optional[str] = None
    target_ids: Optional[List[str]] = None
    targetIds: Optional[List[str]] = None
    reason: Optional[str] = None
    is_active: Optional[bool] = None
    isActive: Optional[bool] = None
    starts_at: Optional[str] = None
    startsAt: Optional[str] = None
    expires_at: Optional[str] = None
    expiresAt: Optional[str] = None
    email: Optional[str] = None


@api_router.post("/admin/users/{user_id}/discounts")
async def admin_create_user_discount(
    user_id: str,
    body: UserDiscountBody,
    background_tasks: BackgroundTasks,
    admin=Depends(get_current_admin),
):
    from user_discounts import GLOBAL_DISCOUNT_USER_ID, row_to_public, validate_discount_payload

    if not (USE_MEMORY or _app_mysql_enabled()):
        raise HTTPException(status_code=501, detail="User discounts require app MySQL or USE_MEMORY=1")
    owner = await _resolve_discount_owner(user_id, body.email or "")
    owner_id = str(owner.get("id") or user_id)
    payload = body.model_dump(exclude_none=True)
    payload.pop("email", None)
    try:
        data = validate_discount_payload(payload, partial=False)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if owner_id == GLOBAL_DISCOUNT_USER_ID and not data.get("reason"):
        data["reason"] = "Site-wide discount (all customers)"
    try:
        row = await data_store.create_user_discount(owner_id, data, created_by=admin.get("id"), mongo_db=db)
    except Exception as exc:
        if _is_mysql_quota_error(exc) or "paused after Hostinger" in str(exc):
            raise HTTPException(
                status_code=503,
                detail="Database is temporarily busy (connection limit). Try again in a few minutes.",
            ) from exc
        raise
    public = row_to_public(row, include_reason=True)

    async def _discount_push():
        if owner_id == GLOBAL_DISCOUNT_USER_ID:
            return
        from notify import notify_user

        dtype = public.get("discount_type")
        val = public.get("discount_value")
        label = f"{val}%" if dtype == "percentage" else f"€{val}"
        await notify_user(
            owner_id,
            "personal_discount",
            "Paaji, a discount just found you",
            f"You got a {label} discount. Use it before your future self complains.",
            data={"route": "/home"},
            mongo_db=db,
        )

    background_tasks.add_task(_discount_push)
    return public


@api_router.patch("/admin/users/{user_id}/discounts/{discount_id}")
async def admin_update_user_discount(
    user_id: str,
    discount_id: str,
    body: UserDiscountBody,
    _admin=Depends(get_current_admin),
):
    from user_discounts import row_to_public, validate_discount_payload

    if not (USE_MEMORY or _app_mysql_enabled()):
        raise HTTPException(status_code=501, detail="User discounts require app MySQL or USE_MEMORY=1")
    owner = await _resolve_discount_owner(user_id, body.email or "")
    owner_id = str(owner.get("id") or user_id)
    payload = body.model_dump(exclude_none=True)
    payload.pop("email", None)
    try:
        data = validate_discount_payload(payload, partial=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=400, detail="No fields to update")
    row = await data_store.update_user_discount(owner_id, discount_id, data, mongo_db=db)
    if not row:
        raise HTTPException(status_code=404, detail="Discount not found")
    return row_to_public(row, include_reason=True)


@api_router.delete("/admin/users/{user_id}/discounts/{discount_id}")
async def admin_delete_user_discount(
    user_id: str,
    discount_id: str,
    email: str = "",
    _admin=Depends(get_current_admin),
):
    if not (USE_MEMORY or _app_mysql_enabled()):
        raise HTTPException(status_code=501, detail="User discounts require app MySQL or USE_MEMORY=1")
    owner = await _resolve_discount_owner(user_id, email)
    owner_id = str(owner.get("id") or user_id)
    ok = await data_store.delete_user_discount(owner_id, discount_id, mongo_db=db)
    if not ok:
        raise HTTPException(status_code=404, detail="Discount not found")
    return {"ok": True}


@api_router.get("/admin/wholesale-requests")
async def admin_wholesale_requests(status: Optional[str] = None, _admin=Depends(get_current_admin)):
    if not (USE_MEMORY or _app_mysql_enabled()):
        raise HTTPException(status_code=501, detail="Wholesale admin requires app MySQL or USE_MEMORY=1")

    rows = await data_store.list_wholesale_requests(status=status, mongo_db=db)
    status_norm = (status or "").strip().lower()
    for row in rows:
        row.setdefault("source", "samphone.eu")

    # Merge Ultimate Member–approved website dealers (live shop, then clone).
    if status_norm in {"", "approved"}:
        from wp_auth import list_um_approved_dealers

        try:
            website_dealers = await asyncio.to_thread(list_um_approved_dealers)
        except Exception:
            logger.warning("Could not load UM-approved dealers", exc_info=True)
            website_dealers = []

        seen_emails = {
            (r.get("email") or "").strip().lower()
            for r in rows
            if (r.get("email") or "").strip()
        }
        for dealer in website_dealers:
            email = (dealer.get("email") or "").strip().lower()
            if email and email in seen_emails:
                continue
            if email:
                seen_emails.add(email)
            dealer.setdefault("source", "website")
            rows.append(dealer)

    def _wholesale_sort_key(row: dict):
        raw = str(row.get("approvedAt") or row.get("created_at") or "").strip()
        if not raw:
            return datetime.min.replace(tzinfo=timezone.utc)
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return datetime.min.replace(tzinfo=timezone.utc)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt

    rows.sort(key=_wholesale_sort_key, reverse=True)
    # List endpoint stays fast — discount/personal pricing loads when opening a customer.
    return rows


@api_router.get("/admin/pricing-tiers")
async def admin_pricing_tiers(_admin=Depends(get_current_admin)):
    from wholesale import list_pricing_tiers

    return {"items": list_pricing_tiers()}


@api_router.post("/admin/wholesale/{user_id}/approve")
async def admin_approve_wholesale(
    user_id: str,
    background_tasks: BackgroundTasks,
    body: WholesaleApproveBody = WholesaleApproveBody(),
    admin=Depends(get_current_admin),
):
    if USE_MEMORY or _app_mysql_enabled():
        from wholesale import is_business_account, normalize_dealer_tier
        import vat_verification as vv

        existing = await data_store.find_user_by_id(user_id, db)
        if not existing:
            raise HTTPException(status_code=404, detail="User not found")
        # Admin approval promotes the account to B2B even if they first signed up as personal.
        if not is_business_account(existing):
            existing = await data_store.update_user(
                existing["email"],
                {
                    "accountType": "b2b",
                    "businessName": (existing.get("businessName") or "").strip()
                    or (existing.get("name") or existing.get("email") or "B2B dealer"),
                },
                db,
            ) or {**existing, "accountType": "b2b"}
        # Stage 3: format-valid / VIES-valid are not enough alone — admin still approves,
        # but format_invalid / vies_invalid / duplicates block unless override_vat_check.
        ok, reason = vv.can_admin_approve_wholesale(
            existing, allow_override=bool(body.override_vat_check)
        )
        if not ok:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "vat_approval_blocked",
                    "message": reason,
                    "vatVerificationStatus": existing.get("vatVerificationStatus")
                    or existing.get("vat_verification_status"),
                },
            )
        if body.override_vat_check:
            prev_vat_status = str(
                existing.get("vatVerificationStatus")
                or existing.get("vat_verification_status")
                or ""
            )
            log_security_event(
                "vat_approval_override",
                admin_id=admin.get("id"),
                user_id=user_id,
                status=prev_vat_status,
            )
            override_row = vv.audit_admin_vat_override(
                admin_id=str(admin.get("id") or ""),
                user_id=user_id,
                vat_normalized=str(
                    existing.get("vatNormalized")
                    or existing.get("vat_normalized")
                    or existing.get("vatNumber")
                    or ""
                ),
                previous_status=prev_vat_status,
            )
            try:
                await data_store.insert_vat_verification_event(override_row, mongo_db=db)
            except Exception:
                pass
        tier = normalize_dealer_tier(body.dealer_tier)
        row = await data_store.approve_wholesale(user_id, admin["id"], db, dealer_tier=tier)
        if not row:
            raise HTTPException(status_code=404, detail="User not found")

        discount_row = None
        pct = body.discount_percent
        if pct is not None and float(pct) > 0:
            from user_discounts import row_to_public, validate_discount_payload

            applies = (body.applies_to or "all").strip().lower()
            if applies not in {"all", "category"}:
                applies = "all"
            cats = [str(c).strip() for c in (body.categories or []) if str(c).strip()]
            try:
                payload = validate_discount_payload(
                    {
                        "discount_type": "percentage",
                        "discount_value": float(pct),
                        "applies_to": applies,
                        "target_ids": cats if applies == "category" else None,
                        "reason": "Assigned on wholesale approval",
                        "is_active": True,
                    }
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            discount_row = await data_store.create_user_discount(
                user_id, payload, created_by=admin.get("id"), mongo_db=db
            )
            if discount_row:
                discount_row = row_to_public(discount_row)

        user = await data_store.find_user(row.get("email") or "", db)
        if user:
            background_tasks.add_task(_send_wholesale_decision_email_task, dict(user), approved=True)
            try:
                from wp_auth import push_eu_approval_to_wordpress

                approve_email = str(user.get("email") or "").strip()
                if approve_email:
                    background_tasks.add_task(
                        push_eu_approval_to_wordpress,
                        approve_email,
                        {
                            "name": user.get("name") or "",
                            "businessName": user.get("businessName") or "",
                            "vatNumber": user.get("vatNumber") or "",
                            "phone": user.get("phone") or "",
                        },
                    )
            except Exception:
                logger.warning("Could not queue WordPress approval push", exc_info=True)

        async def _approved_push():
            from notify import notify_user

            await notify_user(
                user_id,
                "wholesale_approved",
                "Wholesale approved",
                "Your business account is approved — wholesale prices are now unlocked.",
                data={"route": "/home"},
                mongo_db=db,
                persist=False,
            )
            if discount_row:
                dtype = discount_row.get("discount_type")
                val = discount_row.get("discount_value")
                label = f"{val}%" if dtype == "percentage" else f"€{val}"
                await notify_user(
                    user_id,
                    "personal_discount",
                    "Paaji, a welcome discount",
                    f"You also picked up a {label} discount. Go spend it before you forget.",
                    data={"route": "/home"},
                    mongo_db=db,
                )

        background_tasks.add_task(_approved_push)

        out = dict(row)
        if discount_row:
            out["discount"] = discount_row
        return out
    raise HTTPException(status_code=501, detail="Wholesale admin requires app MySQL or USE_MEMORY=1")


@api_router.post("/admin/wholesale/{user_id}/reject")
async def admin_reject_wholesale(
    user_id: str,
    body: WholesaleRejectBody,
    background_tasks: BackgroundTasks,
    admin=Depends(get_current_admin),
):
    if USE_MEMORY or _app_mysql_enabled():
        row = await data_store.reject_wholesale(user_id, admin["id"], body.reason, db)
        if not row:
            raise HTTPException(status_code=404, detail="User not found")
        user = await data_store.find_user(row.get("email") or "", db)
        if user:
            background_tasks.add_task(
                _send_wholesale_decision_email_task,
                dict(user),
                approved=False,
                reason=body.reason or "",
            )

        async def _rejected_push():
            from notify import notify_user

            await notify_user(
                user_id,
                "wholesale_rejected",
                "Wholesale application update",
                "Your business application was not approved. Check the app for details.",
                data={"route": "/account"},
                mongo_db=db,
                persist=False,
            )

        background_tasks.add_task(_rejected_push)
        return row
    raise HTTPException(status_code=501, detail="Wholesale admin requires app MySQL or USE_MEMORY=1")


@api_router.post("/admin/wholesale/{user_id}/suspend")
async def admin_suspend_wholesale(user_id: str, admin=Depends(get_current_admin)):
    if USE_MEMORY or _app_mysql_enabled():
        row = await data_store.suspend_wholesale(user_id, admin["id"], db)
        if not row:
            raise HTTPException(status_code=404, detail="User not found")
        suspend_email = str((row or {}).get("email") or "").strip().lower()
        if suspend_email:
            # Stage 4B: fail closed — do not report suspend success if revoke cannot persist.
            revoke_user_sessions(suspend_email)
            sid = lookup_clerk_session(suspend_email)
            if sid:
                revoke_clerk_session(sid)
            _admin_user_cache.pop(suspend_email, None)
        return row
    raise HTTPException(status_code=501, detail="Wholesale admin requires app MySQL or USE_MEMORY=1")


@api_router.get("/notifications")
async def list_user_notifications(current=Depends(get_current_user)):
    if USE_MEMORY or _app_mysql_enabled():
        return await data_store.list_notifications(current["id"], db)
    raise HTTPException(status_code=501, detail="Notifications require app MySQL or USE_MEMORY=1")


@api_router.post("/notifications/{note_id}/read")
async def read_notification(note_id: str, current=Depends(get_current_user)):
    if USE_MEMORY or _app_mysql_enabled():
        ok = await data_store.mark_notification_read(note_id, current["id"], db)
        if not ok:
            raise HTTPException(status_code=404, detail="Notification not found")
        return {"ok": True}
    raise HTTPException(status_code=501, detail="Notifications require app MySQL or USE_MEMORY=1")


class PushTokenBody(BaseModel):
    token: str = Field(min_length=10, max_length=512)
    platform: Optional[str] = ""


class NotificationPrefsBody(BaseModel):
    orderUpdates: Optional[bool] = None
    orders: Optional[bool] = None
    promotions: Optional[bool] = None
    newArrivals: Optional[bool] = None
    restock: Optional[bool] = None
    push: Optional[bool] = None
    cartReminders: Optional[bool] = None


class AdminBroadcastBody(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=500)
    kind: Optional[str] = "promotion"  # promotion | new_product
    route: Optional[str] = "/home"


@api_router.post("/push/register")
async def register_push_token(body: PushTokenBody, current=Depends(get_current_user)):
    if not (USE_MEMORY or _app_mysql_enabled()):
        raise HTTPException(status_code=501, detail="Push requires app MySQL or USE_MEMORY=1")
    await data_store.upsert_push_token(
        current["id"], body.token.strip(), (body.platform or "").strip(), db
    )
    return {"ok": True}


@api_router.post("/push/unregister")
async def unregister_push_token(body: PushTokenBody, current=Depends(get_current_user)):
    if not (USE_MEMORY or _app_mysql_enabled()):
        raise HTTPException(status_code=501, detail="Push requires app MySQL or USE_MEMORY=1")
    await data_store.delete_push_token(body.token.strip(), current["id"], db)
    return {"ok": True}


@api_router.get("/notifications/prefs")
async def get_notification_prefs(current=Depends(get_current_user)):
    from push_service import PREF_DEFAULTS

    prefs = {**PREF_DEFAULTS, **(current.get("notificationPrefs") or {})}
    prefs["orders"] = bool(prefs.get("orderUpdates", True))
    return prefs


@api_router.patch("/notifications/prefs")
async def update_notification_prefs(body: NotificationPrefsBody, current=Depends(get_current_user)):
    from push_service import PREF_DEFAULTS

    if not (USE_MEMORY or _app_mysql_enabled()):
        raise HTTPException(status_code=501, detail="Prefs require app MySQL or USE_MEMORY=1")
    current_prefs = {**PREF_DEFAULTS, **(current.get("notificationPrefs") or {})}
    patch = body.model_dump(exclude_none=True)
    if "orders" in patch:
        patch["orderUpdates"] = patch.pop("orders")
    next_prefs = {**current_prefs, **patch}
    user = await data_store.update_user(current["email"], {"notificationPrefs": next_prefs}, db)
    prefs = {**PREF_DEFAULTS, **((user or {}).get("notificationPrefs") or next_prefs)}
    prefs["orders"] = bool(prefs.get("orderUpdates", True))
    return prefs


@api_router.post("/admin/broadcast")
async def admin_broadcast(body: AdminBroadcastBody, admin=Depends(get_current_admin)):
    """Notify all customers about a new product or promotion."""
    if not (USE_MEMORY or _app_mysql_enabled()):
        raise HTTPException(status_code=501, detail="Broadcast requires app MySQL or USE_MEMORY=1")
    from notify import broadcast_customers

    kind = (body.kind or "promotion").strip().lower()
    if kind not in {"promotion", "new_product"}:
        kind = "promotion"
    result = await broadcast_customers(
        kind,
        body.title.strip(),
        body.message.strip(),
        data={"route": (body.route or "/home").strip() or "/home"},
        mongo_db=db,
    )
    logger.info("Admin %s broadcast kind=%s → %s", admin.get("email"), kind, result)
    return {"ok": True, **result}


@api_router.get("/admin/notifications")
async def admin_notifications(_admin=Depends(get_current_admin)):
    if USE_MEMORY or _app_mysql_enabled():
        return await data_store.list_notifications("admin", db)
    raise HTTPException(status_code=501, detail="Notifications require app MySQL or USE_MEMORY=1")


@api_router.post("/admin/notifications/{note_id}/read")
async def admin_read_notification(note_id: str, _admin=Depends(get_current_admin)):
    """Mark an admin feed notification read (stored under user_id='admin')."""
    if USE_MEMORY or _app_mysql_enabled():
        ok = await data_store.mark_notification_read(note_id, "admin", db)
        if not ok:
            raise HTTPException(status_code=404, detail="Notification not found")
        return {"ok": True}
    raise HTTPException(status_code=501, detail="Notifications require app MySQL or USE_MEMORY=1")


def _order_charge(subtotal: float, *, country: str, shipping_method: str, user: dict) -> tuple[float, float]:
    """Product subtotal plus the same shipping the checkout page shows."""
    goods = round(float(subtotal or 0), 2)
    shipping = round(
        quote_shipping(
            country=country,
            subtotal=goods,
            user=user,
            shipping_method=shipping_method,
        ),
        2,
    )
    return round(goods + shipping, 2), shipping


def _stripe_success_url(success_url: str) -> str:
    """Stripe only returns the Checkout Session id when the URL contains this token."""
    url = (success_url or "").strip()
    if not url or "{CHECKOUT_SESSION_ID}" in url:
        return url
    joiner = "&" if "?" in url else "?"
    return f"{url}{joiner}session_id={{CHECKOUT_SESSION_ID}}"


# ---------------- Stripe payments ----------------
@api_router.get("/payments/stripe/config")
async def stripe_config():
    import stripe_service

    if not stripe_service.stripe_enabled():
        raise HTTPException(status_code=503, detail="Stripe is not configured")
    return {
        "publishable_key": stripe_service.get_publishable_key(),
        # Primary: PaymentIntent + Payment Element / CardField
        "intent_available": True,
        "intent_path": "/api/payments/stripe/intent",
        "mode": "payment_intent",
        # Optional fallback: hosted / embedded Checkout Session
        "checkout_available": True,
        "checkout_path": "/api/payments/stripe/checkout-session",
        "payment_methods": ["card", "mb_way", "multibanco"],
        "qr_pay_path": "/api/payments/qr/intent",
        "qr_pay_min_cents": __import__("qr_shop_payments").min_amount_cents(),
        "qr_pay_max_cents": __import__("qr_shop_payments").max_amount_cents(),
    }


# ---------------- QR shop payments (/pay) ----------------
@api_router.post("/payments/qr/intent")
async def qr_shop_create_intent(body: QrShopPaymentCreate, request: Request):
    """
    Public endpoint: customer enters EUR amount on https://samphone.eu/pay.
    Creates a PaymentIntent with purpose=qr_shop_payment. Not a product order.
    """
    import stripe_service
    import qr_shop_payments as qr_pay

    rate_limit(request, "qr_shop_intent", limit=20, window_sec=60)
    if not stripe_service.stripe_enabled():
        raise HTTPException(status_code=503, detail="Stripe is not configured")
    try:
        amount_cents = qr_pay.parse_amount_to_cents(body.amount)
        fields = qr_pay.sanitize_customer_fields(
            name=body.customer_name,
            email=body.customer_email,
            reference=body.payment_reference,
        )
    except qr_pay.QrAmountError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    payment_id = str(uuid.uuid4())
    status_token = qr_pay.new_status_token()
    try:
        created = await asyncio.to_thread(
            qr_pay.create_qr_payment_intent,
            amount_cents=amount_cents,
            customer_name=fields["customer_name"],
            customer_email=fields["customer_email"],
            payment_reference=fields["payment_reference"],
            payment_id=payment_id,
        )
    except qr_pay.QrAmountError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise safe_http_error(502, "Payment setup failed", exc, log_msg="qr shop intent") from exc

    # Persist after Stripe create. Amount stored is the Stripe intent amount (server truth).
    db = get_app_db()
    try:
        row = await asyncio.to_thread(
            db.insert_qr_shop_payment,
            {
                "id": payment_id,
                "stripe_payment_intent_id": created["payment_intent_id"],
                "amount_cents": int(created["amount_cents"]),
                "currency": created.get("currency") or "eur",
                "status": created.get("status") or "requires_payment_method",
                "customer_name": fields["customer_name"],
                "customer_email": fields["customer_email"],
                "payment_reference": fields["payment_reference"],
                "status_token": status_token,
                "purpose": qr_pay.PURPOSE,
            },
        )
    except Exception as exc:
        # Best-effort cancel so an orphaned PI is not left open for abuse.
        try:
            import stripe as _stripe

            if _stripe.api_key and created.get("payment_intent_id"):
                await asyncio.to_thread(
                    _stripe.PaymentIntent.cancel, created["payment_intent_id"]
                )
        except Exception:
            logging.getLogger(__name__).warning("QR PI cancel after DB insert failure failed")
        raise safe_http_error(502, "Payment setup failed", exc, log_msg="qr shop persist") from exc

    return {
        "payment_id": row["id"],
        "status_token": status_token,
        "client_secret": created["client_secret"],
        "amount_cents": int(row["amount_cents"]),
        "amount_eur": round(int(row["amount_cents"]) / 100, 2),
        "currency": row.get("currency") or "eur",
        "status": qr_pay.public_status(str(row.get("status") or "")),
        "publishable_key": stripe_service.get_publishable_key(),
        "purpose": qr_pay.PURPOSE,
        # Do not claim specific methods — Stripe Payment Element shows eligible ones.
        "payment_method_types": created.get("payment_method_types") or [],
    }


@api_router.get("/payments/qr/{payment_id}")
async def qr_shop_payment_status(payment_id: str, request: Request, token: str = ""):
    """
    Public status lookup. Requires the opaque status_token issued at create time.
    Never trusts URL flags alone for success — client must poll this after confirm.
    """
    import qr_shop_payments as qr_pay
    import stripe_service

    rate_limit(request, "qr_shop_status", limit=60, window_sec=60)
    db = get_app_db()
    row = await asyncio.to_thread(
        db.get_qr_shop_payment_for_status, payment_id, (token or "").strip()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Payment not found")

    # Optionally refresh from Stripe for async methods (Multibanco / Klarna / etc.).
    status = str(row.get("status") or "")
    pi_id = str(row.get("stripe_payment_intent_id") or "")
    if (
        stripe_service.stripe_enabled()
        and pi_id.startswith("pi_")
        and status not in {"succeeded", "canceled", "cancelled", "refunded"}
    ):
        try:
            import stripe as _stripe

            intent = await asyncio.to_thread(_stripe.PaymentIntent.retrieve, pi_id)
            live = str(getattr(intent, "status", "") or "")
            live_amount = int(getattr(intent, "amount", 0) or 0)
            # Never accept a browser-supplied amount; reject mismatched PI amounts.
            if live_amount and live_amount != int(row.get("amount_cents") or 0):
                logging.getLogger(__name__).error(
                    "QR PI amount mismatch payment=%s stored=%s live=%s",
                    payment_id[:8],
                    row.get("amount_cents"),
                    live_amount,
                )
            elif live and live != status:
                updated = await asyncio.to_thread(
                    db.update_qr_shop_payment_status, payment_id, live
                )
                if updated:
                    row = updated
        except Exception as exc:
            logging.getLogger(__name__).warning("QR status Stripe refresh failed: %s", exc)

    view = qr_pay.public_payment_view(row)
    # Never expose status_token or raw Stripe errors here.
    return view


@api_router.get("/admin/qr-payments")
async def admin_list_qr_payments(
    limit: int = 100,
    offset: int = 0,
    _admin=Depends(get_current_admin),
):
    """Admin-only QR shop payment history. Isolated from product orders."""
    db = get_app_db()
    rows = await asyncio.to_thread(
        db.list_qr_shop_payments, limit=limit, offset=offset
    )
    items = []
    for row in rows:
        items.append(
            {
                "id": row.get("id"),
                "payment_reference": row.get("payment_reference") or "",
                "customer_name": row.get("customer_name") or "",
                "customer_email": row.get("customer_email") or "",
                "amount_cents": int(row.get("amount_cents") or 0),
                "amount_eur": round(int(row.get("amount_cents") or 0) / 100, 2),
                "currency": row.get("currency") or "eur",
                "status": row.get("status") or "",
                "stripe_payment_intent_id": row.get("stripe_payment_intent_id") or "",
                "created_at": row.get("created_at"),
                "updated_at": row.get("updated_at"),
                "purpose": row.get("purpose") or "qr_shop_payment",
            }
        )
    return {"items": items, "count": len(items)}


async def _fetch_product_for_pricing(product_id: str):
    if _woo_catalog_enabled():
        return await asyncio.to_thread(get_woo_db().get_product_by_uuid, product_id, enrich=False)
    if USE_MEMORY:
        return memory_store.get_product(product_id, None)
    if db is not None:
        return await db.products.find_one({"id": product_id}, {"_id": 0})
    return None


@api_router.post("/payments/stripe/intent")
async def stripe_create_intent(
    body: StripePaymentIntentCreate,
    request: Request,
    current=Depends(get_current_user),
):
    """
    Create a PaymentIntent for in-app Payment Element (web) or CardField (native).
    Client confirms with Stripe.js / @stripe/stripe-react-native, then posts the order
    with stripe_payment_intent_id for server-side verify.
    """
    import stripe_service

    rate_limit(request, "stripe_intent", limit=10, window_sec=60)
    if not stripe_service.stripe_enabled():
        raise HTTPException(status_code=503, detail="Stripe is not configured")
    try:
        from pt_source_resilience import assert_checkout_allowed

        checkout_src = assert_checkout_allowed()
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    try:
        _lines, subtotal = await recalculate_line_items(
            body.items,
            current,
            fetch_product=_fetch_product_for_pricing,
            delivery_country=(getattr(body, "country", None) or "").strip() or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if subtotal <= 0:
        raise HTTPException(status_code=400, detail="Invalid cart total")
    charge, shipping_cost = _order_charge(
        subtotal,
        country=(body.country or "").strip(),
        shipping_method=(body.shipping_method or "").strip(),
        user=current,
    )
    email = (body.email or current.get("email") or "").strip()
    meta = {
        "user_id": str(current.get("id") or ""),
        "server_subtotal": f"{subtotal:.2f}",
        "shipping": f"{shipping_cost:.2f}",
        "price_source": str(checkout_src.get("price_source") or ""),
        "inventory_confirmed": "1" if checkout_src.get("inventory_confirmed") else "0",
    }
    if body.order_ref:
        meta["order_ref"] = body.order_ref.strip()
    try:
        result = await asyncio.to_thread(
            stripe_service.create_payment_intent,
            charge,
            email=email,
            metadata=meta,
            payment_method=(body.payment_method or "").strip(),
        )
    except Exception as exc:
        raise safe_http_error(502, "Payment setup failed", exc, log_msg="stripe intent") from exc

    # Stable shape for Expo Payment Element / CardField clients
    return {
        "client_secret": result.get("client_secret") or result.get("clientSecret"),
        "clientSecret": result.get("clientSecret") or result.get("client_secret"),
        "payment_intent_id": result.get("payment_intent_id"),
        "amount": result.get("amount"),
        "currency": result.get("currency") or "eur",
        "payment_method": result.get("payment_method"),
        "payment_method_types": result.get("payment_method_types") or [],
        "status": result.get("status"),
        "mode": "payment_intent",
    }

@api_router.post("/payments/stripe/checkout")
@api_router.post("/payments/stripe/checkout-session")
@api_router.post("/payments/stripe/create-checkout-session")
async def stripe_create_checkout(
    body: StripePaymentIntentCreate,
    request: Request,
    current=Depends(get_current_user),
):
    """
    Optional Checkout Session fallback (Order and Pay primary path is PaymentIntent).
    Default ui_mode=hosted → returns `url` (checkout.stripe.com).
    ui_mode=elements/embedded → clientSecret / branded /pay page.
    """
    import stripe_service

    rate_limit(request, "stripe_checkout", limit=10, window_sec=60)
    if not stripe_service.stripe_enabled():
        raise HTTPException(status_code=503, detail="Stripe is not configured")
    try:
        from pt_source_resilience import assert_checkout_allowed

        checkout_src = assert_checkout_allowed()
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    try:
        _lines, subtotal = await recalculate_line_items(
            body.items,
            current,
            fetch_product=_fetch_product_for_pricing,
            delivery_country=(getattr(body, "country", None) or "").strip() or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if subtotal <= 0:
        raise HTTPException(status_code=400, detail="Invalid cart total")
    charge, shipping_cost = _order_charge(
        subtotal,
        country=(body.country or "").strip(),
        shipping_method=(body.shipping_method or "").strip(),
        user=current,
    )
    email = (body.email or current.get("email") or "").strip()
    meta = {
        "user_id": str(current.get("id") or ""),
        "server_subtotal": f"{subtotal:.2f}",
        "shipping": f"{shipping_cost:.2f}",
        "price_source": str(checkout_src.get("price_source") or ""),
        "inventory_confirmed": "1" if checkout_src.get("inventory_confirmed") else "0",
    }
    if body.order_ref:
        meta["order_ref"] = body.order_ref.strip()
    try:
        result = await asyncio.to_thread(
            stripe_service.create_checkout_session,
            charge,
            email=email,
            metadata=meta,
            success_url=_stripe_success_url(body.success_url or ""),
            cancel_url=(body.cancel_url or "").strip(),
            return_url=(body.return_url or "").strip(),
            ui_mode=(body.ui_mode or "hosted").strip(),
        )
    except Exception as exc:
        raise safe_http_error(502, "Checkout setup failed", exc, log_msg="stripe checkout") from exc

    if result.get("ui_mode") == "hosted" and not result.get("url"):
        raise HTTPException(status_code=502, detail="Stripe did not return a checkout URL")
    if result.get("ui_mode") == "elements" and not result.get("clientSecret"):
        raise HTTPException(status_code=502, detail="Stripe did not return a client secret")
    return result


@api_router.get("/payments/stripe/checkout/{session_id}")
async def stripe_checkout_status(session_id: str, current=Depends(get_current_user)):
    """Poll Checkout Session status by path id (owner only; no client_secret)."""
    import stripe_service

    if not stripe_service.stripe_enabled():
        raise HTTPException(status_code=503, detail="Stripe is not configured")
    try:
        doc = await asyncio.to_thread(
            stripe_service.get_checkout_session,
            session_id,
            str(current.get("id") or ""),
        )
    except Exception as exc:
        raise safe_http_error(502, "Checkout lookup failed", exc, log_msg="stripe checkout status") from exc
    if not doc:
        raise HTTPException(status_code=404, detail="Checkout session not found")
    return doc


@api_router.get("/payments/stripe/session-status")
async def stripe_session_status(session_id: str, current=Depends(get_current_user)):
    """Poll Checkout Session status (Stripe sample query shape)."""
    return await stripe_checkout_status(session_id, current)


@api_router.get("/payments/stripe/return", response_class=HTMLResponse)
async def stripe_checkout_return(session_id: str = "", canceled: str = ""):
    """Landing page after Stripe Checkout (Expo Go / in-app browser)."""
    if canceled in {"1", "true", "yes"}:
        title = "Payment cancelled"
        body = "You can close this window and return to the Samphone app."
    else:
        title = "Payment received"
        body = "You can close this window and return to the Samphone app to finish your order."
    return HTMLResponse(
        f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title></head>
<body style="font-family:system-ui,sans-serif;padding:32px;text-align:center">
<h1>{title}</h1><p>{body}</p>
</body></html>"""
    )


@api_router.post("/webhooks/clerk")
async def clerk_webhook(request: Request, background_tasks: BackgroundTasks):
    """
    Clerk (Svix) webhook for the website backend (samphone.eu).
    Endpoint URL: https://samphone.eu/cloud-api/webhooks/clerk
    """
    import clerk_webhooks

    if not clerk_webhooks.webhook_secret():
        raise HTTPException(status_code=503, detail="CLERK_WEBHOOK_SIGNING_SECRET is not configured")

    payload = await request.body()
    headers = {k: v for k, v in request.headers.items()}
    try:
        event = clerk_webhooks.verify_clerk_webhook(payload, headers)
    except ValueError as exc:
        logger.warning("Clerk webhook verification failed: %s", exc)
        raise HTTPException(status_code=400, detail="Invalid webhook signature") from exc

    event_id = (
        (headers.get("svix-id") or headers.get("Svix-Id") or "").strip()
        or (str(event.get("id") or "") if isinstance(event, dict) else str(getattr(event, "id", "") or ""))
    ).strip()
    if event_id and not mark_webhook_once("clerk", event_id):
        return {"ok": True, "duplicate": True}

    try:
        result = await clerk_webhooks.handle_clerk_event(
            event,
            data_store=data_store,
            db=db,
            elevate_admin=_elevate_clerk_admin,
        )
    except Exception as exc:
        raise safe_http_error(500, "Clerk webhook handling failed", exc, log_msg="clerk webhook") from exc

    if (
        result.get("action") == "created"
        and result.get("accountType") == "b2b"
        and (result.get("wholesaleStatus") or "").lower() == "pending"
        and result.get("email")
    ):
        try:
            user = await data_store.find_user(str(result["email"]), db)
            if user:
                background_tasks.add_task(_send_wholesale_pending_email_task, dict(user))
                background_tasks.add_task(_send_admin_business_application_email_task, dict(user))
                _notify_admin_wholesale_pending(user)
        except Exception as exc:
            logger.warning("Clerk webhook B2B notify failed: %s", exc)

    return {"ok": True, **result}


@api_router.post("/payments/stripe/webhook")
async def stripe_webhook(request: Request):
    """Stripe live webhook — signature verified with STRIPE_WEBHOOK_SECRET."""
    import stripe
    import stripe_service

    if not stripe_service.webhook_secret_configured():
        raise HTTPException(status_code=503, detail="Stripe webhook is not configured")
    payload = await request.body()
    sig = request.headers.get("stripe-signature") or ""
    try:
        event = await asyncio.to_thread(
            stripe_service.construct_webhook_event, payload, sig
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except stripe.SignatureVerificationError as exc:
        raise HTTPException(status_code=400, detail="Invalid Stripe signature") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    # Phase 2: durable replay protection lives in processed_webhook_events
    # (UNIQUE event_key). Redis mark_webhook_once is optional soft cache only —
    # never the sole guard, and never used to skip before DB claim (a Redis hit
    # before a failed apply would drop retries).
    try:
        result = await asyncio.to_thread(stripe_service.handle_webhook_event, event)
    except Exception as exc:
        raise safe_http_error(500, "Webhook handling failed", exc, log_msg="stripe webhook") from exc
    event_id = str(getattr(event, "id", "") or "")
    if isinstance(event, dict):
        event_id = str(event.get("id") or event_id)
    if event_id and result.get("ok") and not result.get("audit_failed"):
        try:
            mark_webhook_once("stripe", event_id)
        except Exception:
            pass
    return {"ok": True, **result}


@api_router.post("/webhooks/woocommerce/products")
async def woocommerce_product_webhook(request: Request):
    """Product create/update events from samphone.pt. Signature uses the product webhook secret."""
    payload = await request.body()
    from wc_product_sync import (
        MysqlSyncStore,
        SyncTablesMissing,
        fetch_remote_product,
        fetch_remote_variations,
        handle_product_webhook,
        product_webhook_secret,
        sync_enabled,
    )

    secret = product_webhook_secret()
    enabled = sync_enabled()
    # Durable store for every signed event. Tests pass their own in-memory store.
    store = MysqlSyncStore()
    try:
        result = await asyncio.to_thread(
            handle_product_webhook,
            payload,
            dict(request.headers),
            store,
            secret=secret,
            enabled=enabled,
            fetch_product=fetch_remote_product,
            fetch_variations=fetch_remote_variations,
        )
    except SyncTablesMissing:
        raise HTTPException(status_code=503, detail="Product sync tables are not installed")
    status_code = int(result.get("status_code") or 0)
    if status_code:
        raise HTTPException(status_code=status_code, detail=result.get("error") or "Webhook rejected")
    return result


@api_router.post("/webhooks/woocommerce")
async def woocommerce_order_webhook(request: Request):
    """Decrement clone catalog stock when an order is paid on samphone.pt (WooCommerce)."""
    payload = await request.body()
    secret = (os.environ.get("WOOCOMMERCE_WEBHOOK_SECRET") or os.environ.get("WC_WEBHOOK_SECRET") or "").strip()
    if not secret:
        raise HTTPException(status_code=503, detail="WooCommerce webhook secret is not configured")
    sig = (request.headers.get("x-wc-webhook-signature") or "").strip()
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).digest()
    import base64

    got = b""
    try:
        got = base64.b64decode(sig)
    except Exception:
        got = b""
    if not got or not hmac.compare_digest(expected, got):
        raise HTTPException(status_code=401, detail="Invalid WooCommerce webhook signature")
    topic = (request.headers.get("x-wc-webhook-topic") or "").lower()
    if topic and "order.created" not in topic:
        return {"ok": True, "ignored": topic}
    try:
        body = json.loads(payload.decode("utf-8") or "{}")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    status = str(body.get("status") or "").lower()
    if status in {"cancelled", "failed", "refunded", "checkout-draft", "auto-draft"}:
        return {"ok": True, "ignored": status}
    items = body.get("line_items") or []
    if not items or not _woo_catalog_enabled():
        return {"ok": True, "updated": 0}
    woo = get_woo_db()
    if not hasattr(woo, "decrement_stock_for_wc_order"):
        return {"ok": True, "updated": 0}
    updated = await asyncio.to_thread(woo.decrement_stock_for_wc_order, items)
    return {"ok": True, "updated": len(updated)}


# ---------------- Order routes ----------------
def _order_items_summary(order: dict, limit: int = 3) -> str:
    titles = [
        str(i.get("title") or i.get("name") or "Product").strip() or "Product"
        for i in (order.get("items") or [])
    ]
    if not titles:
        return ""
    shown = titles[:limit]
    extra = len(titles) - len(shown)
    text = ", ".join(shown)
    if extra > 0:
        text += f" +{extra} more"
    return text


def _order_notify_data(order: dict) -> dict:
    """Push/deep-link payload with line items for the app order UI."""
    items = []
    for i in order.get("items") or []:
        qty = int(i.get("quantity") or 1)
        try:
            price = float(i.get("price") or 0)
        except (TypeError, ValueError):
            price = 0.0
        try:
            line_total = float(i["line_total"]) if i.get("line_total") is not None else round(price * qty, 2)
        except (TypeError, ValueError, KeyError):
            line_total = round(price * qty, 2)
        items.append(
            {
                "product_id": str(i.get("product_id") or ""),
                "title": str(i.get("title") or i.get("name") or "Product").strip() or "Product",
                "image": str(i.get("image") or ""),
                "price": price,
                "quantity": qty,
                "line_total": line_total,
            }
        )
    return {
        "route": "/account/orders",
        "orderId": order.get("id"),
        "orderNumber": order.get("order_number"),
        "subtotal": float(order.get("subtotal") or 0),
        "status": order.get("status"),
        "language": normalize_language(order.get("language")),
        "items": items,
    }


async def _restore_checkout_stock(stock_lines: list[dict]) -> None:
    """Best-effort stock return when order persistence fails after decrement."""
    if not stock_lines:
        return
    try:
        if _woo_catalog_enabled():
            restore = getattr(get_woo_db(), "restore_stock", None)
            if restore:
                await asyncio.to_thread(restore, stock_lines)
        elif USE_MEMORY:
            memory_store.restore_stock(stock_lines)
    except Exception:
        logger.exception("Could not restore stock after failed order insert")


@api_router.post("/orders")
async def create_order(
    body: OrderCreate,
    request: Request,
    background_tasks: BackgroundTasks,
    current=Depends(get_current_user),
):
    from order_tracking import attach_tracking_fields, enrich_order
    import stripe_service

    rate_limit(request, "create_order", limit=10, window_sec=60)

    payment_kind = stripe_service.classify_checkout_payment_method(body.payment_method)
    if payment_kind not in {"stripe", "offline"}:
        raise HTTPException(status_code=400, detail="Unsupported payment method")
    canonical_payment_method = stripe_service.normalize_order_payment_method(body.payment_method)
    if not stripe_service.store_payment_allowed_for_shipping(
        canonical_payment_method, body.shipping_method or ""
    ):
        raise HTTPException(
            status_code=400,
            detail="Pay in store is only available for store pickup",
        )
    if stripe_service.is_b2b_cash_method(canonical_payment_method) and not is_wholesale_approved(current):
        raise HTTPException(
            status_code=400,
            detail="Pay in cash is only available for approved B2B accounts",
        )

    try:
        from pt_source_resilience import assert_checkout_allowed

        checkout_src = assert_checkout_allowed()
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        priced_items, server_subtotal = await recalculate_line_items(
            body.items,
            current,
            fetch_product=_fetch_product_for_pricing,
            delivery_country=(getattr(body, "country", None) or "").strip() or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Distinguish confirmed live inventory from clone-stale pricing during PT outage.
    for line in priced_items:
        line["price_source"] = checkout_src.get("price_source") or "local"
        line["inventory_confirmed"] = bool(checkout_src.get("inventory_confirmed"))

    shipping_method = (body.shipping_method or "").strip()
    shipping_method_l = shipping_method.lower()
    ponto_payload = body.dpd_ponto if isinstance(body.dpd_ponto, dict) else None
    if shipping_method_l == "dpd_ponto":
        from integrations.dpd.pickup_points import (
            encode_ponto_note,
            is_valid_ponto_id,
            normalize_ponto_id,
        )

        if not ponto_payload or not is_valid_ponto_id(str(ponto_payload.get("id") or "")):
            raise HTTPException(
                status_code=400,
                detail="Select a DPD Pickup point near your address",
            )
        ponto_payload = {
            **ponto_payload,
            "id": normalize_ponto_id(str(ponto_payload.get("id") or "")),
        }

    charge, shipping_cost = _order_charge(
        server_subtotal,
        country=(body.country or "").strip(),
        shipping_method=shipping_method,
        user=current,
    )
    stripe_claimed = False
    pay_id = ""
    checkout_session_id = ""
    if stripe_service.is_stripe_paid_method(body.payment_method):
        submitted = (
            (body.stripe_payment_intent_id or "").strip()
            or (body.stripe_checkout_session_id or "").strip()
        )
        if not submitted:
            raise HTTPException(
                status_code=400,
                detail="Card / MB WAY / Multibanco requires a paid Stripe intent or checkout session",
            )
        current_uid = str(current.get("id") or "")
        owner_email = (current.get("email") or "").strip()
        if _app_mysql_enabled():
            from app_db import get_app_db

            already = await asyncio.to_thread(
                get_app_db().find_order_by_stripe_payment_id, submitted
            )
            if already and str(already.get("user_id") or "") == current_uid:
                return already
        resolved = await asyncio.to_thread(
            stripe_service.resolve_canonical_payment,
            submitted,
            charge,
            owner_email=owner_email,
            owner_user_id=current_uid,
        )
        if not resolved.ok or not (resolved.payment_intent_id or "").startswith("pi_"):
            raise HTTPException(status_code=402, detail="Payment not completed or amount mismatch")
        pay_id = resolved.payment_intent_id
        checkout_session_id = (resolved.checkout_session_id or "").strip()
        if _app_mysql_enabled() and checkout_session_id and checkout_session_id != submitted:
            from app_db import get_app_db

            already = await asyncio.to_thread(
                get_app_db().find_order_by_stripe_payment_id, pay_id
            )
            if already and str(already.get("user_id") or "") == current_uid:
                return already
        try:
            stripe_claimed = await data_store.reserve_stripe_payment(pay_id, current_uid)
        except Exception as exc:
            logger.exception("Stripe payment reservation failed")
            raise HTTPException(
                status_code=503,
                detail="Payment protection is temporarily unavailable. Please contact support before retrying.",
            ) from exc
        if not stripe_claimed:
            if _app_mysql_enabled():
                from app_db import get_app_db

                already = await asyncio.to_thread(
                    get_app_db().find_order_by_stripe_payment_id, pay_id
                )
                if already and str(already.get("user_id") or "") == current_uid:
                    return already
                if checkout_session_id:
                    already = await asyncio.to_thread(
                        get_app_db().find_order_by_stripe_payment_id, checkout_session_id
                    )
                    if already and str(already.get("user_id") or "") == current_uid:
                        return already
            raise HTTPException(
                status_code=409,
                detail="This payment has already been used or is being processed.",
            )

    stock_lines = [{"product_id": i["product_id"], "quantity": i["quantity"]} for i in priced_items]
    stock_decremented = False
    if _woo_catalog_enabled():
        try:
            await asyncio.to_thread(get_woo_db().decrement_stock, stock_lines)
        except ValueError as exc:
            if stripe_claimed:
                try:
                    await data_store.mark_stripe_payment_claim(pay_id, "inventory_failed")
                except Exception:
                    logger.exception("Could not update failed Stripe inventory claim")
            raise HTTPException(status_code=400, detail="Insufficient stock") from exc
        except Exception as exc:
            if stripe_claimed:
                try:
                    await data_store.mark_stripe_payment_claim(pay_id, "inventory_failed")
                except Exception:
                    logger.exception("Could not update failed Stripe inventory claim")
            raise safe_http_error(502, "Stock update failed", exc, log_msg="order stock") from exc
    elif USE_MEMORY:
        try:
            memory_store.decrement_stock(stock_lines)
        except ValueError as exc:
            if stripe_claimed:
                try:
                    await data_store.mark_stripe_payment_claim(pay_id, "inventory_failed")
                except Exception:
                    logger.exception("Could not update failed Stripe inventory claim")
            raise HTTPException(status_code=400, detail="Insufficient stock") from exc
    if _woo_catalog_enabled() or USE_MEMORY:
        stock_decremented = True

    from email_service import _is_business_account as _email_is_business

    is_b2b = _email_is_business(current) or bool((body.company_name or "").strip() or (body.vat_number or "").strip())
    order_prefix = "BSP" if is_b2b else "SP"
    company_name = (body.company_name or "").strip() or (current.get("businessName") or current.get("business_name") or "").strip()
    vat_number = (body.vat_number or "").strip() or (current.get("vatNumber") or current.get("vat_number") or "").strip()
    order_channel = _normalize_order_channel(
        body.source
        or current.get("source")
        or current.get("signupSource")
        or current.get("signup_source")
        or "samphone.eu"
    )
    payment_method = canonical_payment_method
    payment_method_title = ""
    if pay_id:
        try:
            resolved_pm = await asyncio.to_thread(stripe_service.resolve_paid_payment_method, pay_id)
        except Exception:
            resolved_pm = None
        if resolved_pm:
            payment_method = resolved_pm.get("payment_method") or payment_method
            payment_method_title = resolved_pm.get("payment_method_title") or ""

    order_address = body.address.strip()
    order_city = body.city.strip()
    order_postal = body.postal_code.strip()
    order_notes = (body.notes or "").strip()
    if shipping_method_l == "dpd_ponto" and ponto_payload:
        from integrations.dpd.pickup_points import encode_ponto_note

        customer_line = f"{order_address}, {order_postal} {order_city}".strip()
        ponto_note = encode_ponto_note(ponto_payload, customer_address=customer_line)
        order_notes = f"{ponto_note}\n{order_notes}".strip() if order_notes else ponto_note
        # Ship-to fields become the selected Ponto so labels/admin show the locker/shop.
        if str(ponto_payload.get("street") or "").strip():
            order_address = str(ponto_payload.get("street") or "").strip()[:500]
        if str(ponto_payload.get("city") or "").strip():
            order_city = str(ponto_payload.get("city") or "").strip()[:120]
        if str(ponto_payload.get("postcode") or "").strip():
            order_postal = str(ponto_payload.get("postcode") or "").strip()[:32]

    order = attach_tracking_fields(
        {
            "id": str(uuid.uuid4()),
            "order_number": order_prefix + datetime.now().strftime("%y%m%d") + str(uuid.uuid4().int)[:5],
            "user_id": current["id"],
            "customer_email": current.get("email", ""),
            "customer_name": current.get("name", ""),
            "account_type": "b2b" if is_b2b else "b2c",
            "accountType": "b2b" if is_b2b else "b2c",
            "items": priced_items,
            "subtotal": server_subtotal,
            "shipping_cost": shipping_cost,
            "total": charge,
            "full_name": body.full_name.strip(),
            "phone": body.phone.strip(),
            "address": order_address,
            "city": order_city,
            "postal_code": order_postal,
            "country": (body.country or "").strip(),
            "company_name": company_name,
            "businessName": company_name,
            "vat_number": vat_number,
            "vatNumber": vat_number,
            "shipping_method": shipping_method,
            "notes": order_notes,
            "payment_method": payment_method,
            "payment_method_title": payment_method_title,
            "stripe_payment_intent_id": pay_id or None,
            "stripe_checkout_session_id": checkout_session_id or None,
            "status": "order_placed",
            "payment_state": "paid" if pay_id else stripe_service.AWAITING_PAYMENT,
            "price_source": checkout_src.get("price_source") or "local",
            "inventory_confirmed": bool(checkout_src.get("inventory_confirmed")),
            "pt_circuit_state": checkout_src.get("circuit_state") or "closed",
            "amount_total_cents": int(round(float(charge) * 100)),
            "amount_refunded_cents": 0,
            "language": normalize_language(current.get("language")),
            "source": order_channel,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    if USE_MEMORY or _app_mysql_enabled():
        try:
            order = await data_store.insert_order_without_stock(order, db)
        except Exception:
            if stock_decremented:
                await _restore_checkout_stock(stock_lines)
            if stripe_claimed:
                try:
                    await data_store.mark_stripe_payment_claim(pay_id, "order_insert_failed")
                except Exception:
                    logger.exception("Could not update failed Stripe order claim")
            raise

        if stripe_claimed:
            try:
                await data_store.mark_stripe_payment_claim(
                    pay_id, "order_created", str(order.get("id") or "")
                )
            except Exception:
                logger.exception("Order saved but Stripe claim status update failed")

        await data_store.mark_cart_converted(current["id"], current.get("email", ""), db)
    else:
        try:
            await db.orders.insert_one(order)
        except Exception:
            if stock_decremented:
                await _restore_checkout_stock(stock_lines)
            raise
        order.pop("_id", None)
        await data_store.mark_cart_converted(current["id"], current.get("email", ""), db)
        order = enrich_order(order)

    async def _order_push():
        from notify import notify_user

        summary = _order_items_summary(order)
        lang = normalize_language(order.get("language"))
        subtotal = f"€{float(order.get('subtotal') or 0):.2f}"
        body = tr(lang, "push.order.confirmed.body", order_number=order.get("order_number"), subtotal=subtotal)
        if summary:
            body = f"{body} {summary}"
        await notify_user(
            current["id"],
            "order_placed",
            tr(lang, "order.confirmed.title"),
            body,
            data=_order_notify_data(order),
            mongo_db=db,
        )

    def _order_emails():
        try:
            from email_service import send_admin_new_order_email, send_order_confirmation_email

            send_order_confirmation_email(order)
            send_admin_new_order_email(order)
        except Exception as exc:
            logger.warning("Order confirmation emails failed for %s: %s", order.get("order_number"), exc)

    background_tasks.add_task(_order_push)
    background_tasks.add_task(_order_emails)
    return order


@api_router.post("/orders/{order_id}/cancel")
async def cancel_order(
    order_id: str,
    background_tasks: BackgroundTasks,
    current=Depends(get_current_user),
):
    from order_tracking import CANCEL_BLOCKED_STATUSES

    if not (USE_MEMORY or _app_mysql_enabled() or db is not None):
        raise HTTPException(status_code=501, detail="Order cancel requires app storage")

    existing = await data_store.get_order(order_id, current["id"], db)
    if not existing:
        raise HTTPException(status_code=404, detail="Order not found")

    status = str(existing.get("status") or "").strip().lower()
    if status == "cancelled":
        return existing
    if status in CANCEL_BLOCKED_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Order cannot be cancelled (status: {status})",
        )

    # Paying, shipping, and delivery do not return the money. Stripe refunds only
    # when an admin uses Return amount.
    updated = await data_store.update_order_status(order_id, current["id"], "cancelled", db)
    if not updated:
        raise HTTPException(status_code=404, detail="Order not found")

    async def _cancel_push():
        from notify import notify_user

        summary = _order_items_summary(updated)
        lang = normalize_language(updated.get("language"))
        body = tr(lang, "push.order.cancelled.body", order_number=updated.get("order_number"))
        if summary:
            body = f"{body} {summary}"
        await notify_user(
            current["id"],
            "order_cancelled",
            tr(lang, "order.cancelled.title"),
            body,
            data=_order_notify_data(updated),
            mongo_db=db,
        )

    def _cancel_emails():
        try:
            from email_service import send_admin_order_cancelled_email, send_order_cancelled_email

            send_order_cancelled_email(updated)
            send_admin_order_cancelled_email(updated)
        except Exception as exc:
            logger.warning("Order cancel emails failed for %s: %s", updated.get("order_number"), exc)

    background_tasks.add_task(_cancel_push)
    background_tasks.add_task(_cancel_emails)
    return updated


@api_router.get("/orders")
async def list_orders(current=Depends(get_current_user)):
    try:
        if USE_MEMORY or _app_mysql_enabled():
            return await data_store.list_orders(current["id"], db)
        docs = await db.orders.find({"user_id": current["id"]}, {"_id": 0}).sort("created_at", -1).to_list(200)
        from order_tracking import enrich_order

        return [enrich_order(d) for d in docs]
    except HTTPException:
        raise
    except Exception as exc:
        msg = str(exc)
        if "max_connections_per_hour" in msg or "1226" in msg:
            raise HTTPException(
                status_code=503,
                detail="Database temporarily unavailable (Hostinger hourly connection quota). Try again later.",
            ) from exc
        raise


def _emails_match(a: str, b: str) -> bool:
    return (a or "").strip().lower() == (b or "").strip().lower() and "@" in (a or "")


async def _lookup_order_for_public_track(order_number: str, email: str) -> Optional[dict]:
    """Find app or WooCommerce order by number when the customer email matches."""
    from order_tracking import public_track_payload_live

    email_n = (email or "").strip().lower()
    needle = (order_number or "").strip()
    if not needle or not email_n:
        return None

    # 1) App / cloud orders (MySQL)
    try:
        doc = await data_store.find_order_for_tracking(needle, email_n, db)
        if doc:
            return await public_track_payload_live(doc)
    except Exception as exc:
        logger.debug("App track lookup failed: %s", exc)

    # 2) Website WooCommerce orders (most live shop orders)
    try:
        woo = get_woo_db()
        if woo.configured() and hasattr(woo, "get_woocommerce_order"):
            wc_doc = await asyncio.to_thread(woo.get_woocommerce_order, needle)
            if wc_doc and _emails_match(str(wc_doc.get("customer_email") or ""), email_n):
                wc_doc = dict(wc_doc)
                wc_doc.setdefault("source", "website")
                return await public_track_payload_live(wc_doc)
    except Exception as exc:
        logger.debug("Website track lookup failed: %s", exc)
    return None


@api_router.post("/orders/track")
async def track_order_public(body: OrderTrackBody, request: Request):
    """Guest-friendly tracking: order number + email used at checkout."""
    reject_honeypot(body.website)
    rate_limit(request, "orders_track", limit=20, window_sec=60)
    found = await _lookup_order_for_public_track(body.order_number, str(body.email))
    if not found:
        # Same message whether missing or email mismatch — avoid enumeration.
        raise HTTPException(
            status_code=404,
            detail="Order not found. Check the order number and the email used at checkout.",
        )
    return found


@api_router.get("/orders/{order_id}")
async def get_order(order_id: str, current=Depends(get_current_user)):
    from order_tracking import enrich_order_live

    if USE_MEMORY or _app_mysql_enabled():
        doc = await data_store.get_order(order_id, current["id"], db)
        if not doc:
            raise HTTPException(status_code=404, detail="Order not found")
        return await enrich_order_live(doc)
    needle = (order_id or "").strip()
    doc = await db.orders.find_one(
        {
            "user_id": current["id"],
            "$or": [
                {"id": needle},
                {"order_number": needle},
                {"tracking_number": needle},
            ],
        },
        {"_id": 0},
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Order not found")
    return await enrich_order_live(doc)


@api_router.post("/notify-stock")
async def notify_stock(body: StockNotify, request: Request, background_tasks: BackgroundTasks):
    reject_honeypot(body.website)
    rate_limit(request, "notify_stock", limit=10, window_sec=60)
    email = str(body.email).strip().lower()
    await data_store.upsert_stock_notification(body.product_id, email, db)
    from jobs.alert_emails import confirm_restock_signup

    background_tasks.add_task(confirm_restock_signup, body.product_id, email)
    return {"ok": True}


@api_router.get("/stock-alerts")
async def list_stock_alerts(current=Depends(get_current_user)):
    email = str(current.get("email") or "").strip().lower()
    rows = await data_store.list_stock_notifications(email, db)
    from jobs.alert_emails import _product_title, resolve_product_sync

    items = []
    for row in rows:
        pid = str(row.get("product_id") or "")
        product = resolve_product_sync(pid) if pid else None
        items.append(
            {
                "product_id": pid,
                "email": email,
                "title": _product_title(product) if product else pid,
                "created_at": row.get("created_at"),
            }
        )
    return {"items": items}


@api_router.delete("/stock-alerts/{product_id}")
async def delete_stock_alert(product_id: str, current=Depends(get_current_user)):
    email = str(current.get("email") or "").strip().lower()
    ok = await data_store.delete_stock_notification(product_id, email, db)
    if not ok:
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"ok": True}


@api_router.put("/cart")
async def upsert_cart(body: SavedCartUpsert, current=Depends(get_current_user)):
    items = [i.dict() for i in body.items]
    await data_store.upsert_saved_cart(
        current["id"],
        current.get("email", ""),
        items,
        body.subtotal,
        db,
    )
    return {"ok": True, "items": len(items)}


@api_router.delete("/cart")
async def delete_cart(current=Depends(get_current_user)):
    await data_store.clear_saved_cart(current["id"], db)
    return {"ok": True}


@api_router.put("/engagement/activity")
async def upsert_engagement_activity(body: EngagementUpsert, current=Depends(get_current_user)):
    """Sync wishlist / recently viewed so reminder emails work for website + app users."""
    wish = [i.dict() for i in (body.wishlist or [])] if body.wishlist is not None else None
    viewed = [i.dict() for i in (body.viewed or [])] if body.viewed is not None else None
    await data_store.upsert_user_engagement(
        current["id"],
        current.get("email", ""),
        wishlist=wish,
        viewed=viewed,
        mongo_db=db,
    )
    return {
        "ok": True,
        "wishlist": len(wish or []),
        "viewed": len(viewed or []),
    }


@api_router.get("/product-360/{product_id}/manifest.json")
async def product_360_manifest(product_id: str):
    import product_360

    try:
        manifest = product_360.public_manifest(product_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    # No spin photos is normal. A 404 here shows up in the browser console
    # on every product card even though the catalog itself loaded.
    if not manifest:
        return {"enabled": False, "frames": []}
    return manifest


@api_router.get("/product-360/{product_id}/{frame_file}")
async def product_360_frame(product_id: str, frame_file: str, variant: str | None = None):
    import product_360

    if not frame_file.endswith(".webp"):
        raise HTTPException(status_code=404, detail="Not found")
    try:
        n = int(frame_file.replace(".webp", ""))
        path = product_360.approved_path(product_id, n, variant)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Not found") from exc
    if path is None:
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path, media_type="image/webp")


@api_router.get("/admin/product-360/{product_id}")
async def admin_product_360_state(product_id: str, _admin=Depends(get_current_admin)):
    import product_360

    try:
        return product_360.admin_state(product_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api_router.post("/admin/product-360/{product_id}/source")
async def admin_product_360_source(product_id: str, request: Request, _admin=Depends(get_current_admin)):
    import product_360

    body = await request.json()
    try:
        return product_360.set_source(product_id, str(body.get("source_image") or ""))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api_router.post("/admin/product-360/{product_id}/enabled")
async def admin_product_360_enabled(product_id: str, request: Request, _admin=Depends(get_current_admin)):
    import product_360

    body = await request.json()
    try:
        return product_360.set_enabled(product_id, bool(body.get("enabled")))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api_router.post("/admin/product-360/{product_id}/frames/{frame}/generate")
async def admin_product_360_generate(product_id: str, frame: int, request: Request, _admin=Depends(get_current_admin)):
    import product_360

    body = await request.json()
    try:
        return await asyncio.to_thread(
            product_360.generate_draft,
            product_id,
            frame,
            str(body.get("source_image") or ""),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@api_router.post("/admin/product-360/{product_id}/frames/{frame}/upload")
async def admin_product_360_upload(
    product_id: str,
    frame: int,
    file: UploadFile = File(...),
    _admin=Depends(get_current_admin),
):
    import product_360

    data = await file.read()
    try:
        product_360.save_frame_bytes(product_id, frame, data, folder="drafts")
        return product_360.admin_state(product_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api_router.get("/admin/product-360/{product_id}/frames/{frame}")
async def admin_product_360_preview(product_id: str, frame: int, kind: str = "draft", _admin=Depends(get_current_admin)):
    import product_360

    folder = "approved" if kind == "approved" else "drafts"
    try:
        path = product_360._dir(product_id) / folder / product_360.frame_name(frame)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No image for this angle")
    return FileResponse(path, media_type="image/webp")


@api_router.post("/admin/product-360/{product_id}/frames/{frame}/approve")
async def admin_product_360_approve(product_id: str, frame: int, _admin=Depends(get_current_admin)):
    import product_360

    try:
        return product_360.approve_frame(product_id, frame)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api_router.post("/admin/product-360/{product_id}/frames/{frame}/reject")
async def admin_product_360_reject(product_id: str, frame: int, _admin=Depends(get_current_admin)):
    import product_360

    try:
        return product_360.reject_frame(product_id, frame)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@api_router.post("/pricing/resolve")
async def pricing_resolve(body: PricingResolveBody, viewer=Depends(get_optional_user)):
    """Personalized unit price for the signed-in viewer. Guests get the catalog amount."""
    from user_discounts import best_discounted_price

    cents = max(0, int(body.basePriceCents or 0))
    euros = cents / 100.0
    source = "catalog"
    user = viewer
    if user and not user.get("_active_discounts"):
        user = await _attach_active_discounts(user)
    discounts = (user or {}).get("_active_discounts") or []
    product = {
        "id": body.productId or "",
        "wc_id": body.wooProductId,
        "category": None,
        "leaf_category": None,
        "part_type": None,
        "subcategory": None,
        "category_group": None,
    }
    if body.categoryIds:
        first = str(body.categoryIds[0])
        product["category"] = first
        product["leaf_category"] = first
        product["subcategory"] = first
        product["category_group"] = first
        product["part_type"] = first
    final = best_discounted_price(euros, discounts, product) if discounts else euros
    if final < euros - 0.001:
        source = "personal_discount"
    out_cents = max(0, int(round(final * 100)))
    return {
        "customerId": str((user or {}).get("id") or ""),
        "resolved": {
            "unitPriceCents": out_cents,
            "basePriceCents": cents,
            "source": source,
            "vatRate": 0.23,
            "vatMode": "inclusive",
        },
        "displayPriceCents": out_cents,
        "displayFormatted": f"€{out_cents / 100:.2f}",
        "netCents": out_cents,
        "grossCents": out_cents,
    }


@api_router.post("/translate")
async def translate_texts(body: TranslateBody, request: Request):
    import asyncio

    rate_limit(request, "translate", limit=120, window_sec=60)
    if len(body.texts or []) > 50:
        raise HTTPException(status_code=400, detail="Too many texts (max 50)")
    target = normalize_language(body.target)
    cleaned = [(translate_service.clean_description(t) if t else "")[:2000] for t in body.texts]
    texts = await asyncio.to_thread(translate_service.translate_batch, cleaned, target)
    return {"texts": texts}


@api_router.get("/app/health")
async def app_db_health(_admin=Depends(get_current_admin)):
    """Admin-only: AppDB health includes host/name/counts."""
    return get_app_db().health()


@api_router.get("/health")
async def api_health():
    """Lightweight production readiness probe (no secrets / integration inventory)."""
    catalog_ok = False
    catalog_products = None
    try:
        if _woo_catalog_enabled():
            h = get_woo_db().health()
            catalog_ok = bool(h.get("ok") or h.get("configured"))
            catalog_products = h.get("published_products")
    except Exception:
        catalog_ok = False
    try:
        await redis_cache.ping()
    except Exception:
        pass
    redis_h = redis_cache.health()
    try:
        from pt_source_resilience import pt_source_status

        pt_status = pt_source_status()
    except Exception:
        pt_status = {"circuit_state": "unknown"}
    diag = _catalog_health_diagnostics()
    if diag.get("catalog_fallback_active"):
        catalog_ok = False
    return {
        "ok": True,
        "environment": os.environ.get("ENVIRONMENT", "development"),
        "catalog_ok": catalog_ok,
        "catalog_published_products": catalog_products,
        "redis_ok": bool(redis_h.get("ok")),
        "pt_source": pt_status,
        "catalog_serves_during_pt_outage": True,
        **diag,
    }


@api_router.get("/")
async def root():
    return {"message": "Samphone API"}


async def _owned_order_for_shipment(order_id: str, user_id: str):
    """Authoritative ownership check for customer shipment/label access."""
    return await data_store.get_order(order_id, user_id, db)


# Ownership for shipment routes is enforced inside require_shipment_access /
# get_current_user — do not pass unsupported kwargs (breaks API boot).
register_shipment_routes(
    api_router,
    get_current_user=get_current_user,
    get_current_admin=get_current_admin,
)
from image_finder_api import register_image_finder_routes

register_image_finder_routes(
    api_router,
    get_current_admin=get_current_admin,
    get_woo_db=get_woo_db,
    woo_catalog_enabled=_woo_catalog_enabled,
)
from image_rights_api import register_image_rights_routes

register_image_rights_routes(
    api_router,
    get_current_admin=get_current_admin,
    get_woo_db=get_woo_db,
    woo_catalog_enabled=_woo_catalog_enabled,
)
from website_routes import register_website_routes

register_website_routes(
    api_router,
    get_current_user=get_current_user,
    get_current_admin=get_current_admin,
    create_token=create_token,
    mongo_db=db,
)
app.include_router(api_router)

# Admin-uploaded product image overrides
_uploads_dir = ROOT_DIR / "uploads"
_uploads_dir.mkdir(parents=True, exist_ok=True)
from fastapi.staticfiles import StaticFiles

app.mount("/uploads", StaticFiles(directory=str(_uploads_dir)), name="uploads")

from independent_media import ensure_placeholder, media_root, resolve_media_file
from sync_api import router as sync_router

ensure_placeholder()
media_root()
app.include_router(sync_router)


@app.get("/media/{media_path:path}")
async def serve_independent_media(media_path: str):
    """Serve this platform's own product/banner files, caching WP uploads on first request."""
    from independent_media import ensure_cached_media

    found = resolve_media_file(media_path)
    if not found:
        found = await asyncio.to_thread(ensure_cached_media, media_path)
    if not found:
        raise HTTPException(status_code=404, detail="media not found")
    suffix = found.suffix.lower()
    media_type = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }.get(suffix)
    return FileResponse(
        found,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=604800, immutable"},
    )

@app.middleware("http")
async def log_request_timing(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    ms = int((time.perf_counter() - started) * 1000)
    path = request.url.path
    if path.startswith("/api/"):
        logger.info("HTTP %s %s -> %s in %sms", request.method, path, response.status_code, ms)
        response.headers["X-Response-Time-Ms"] = str(ms)
    return response


app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(GZipMiddleware, minimum_size=500)

_cors = cors_origins()
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=_cors,
    # Samphone domains only — no wildcard vercel.app
    allow_origin_regex=r"https://([a-z0-9-]+\.)*(samphone\.eu|samphone\.cloud|samphone\.pt)",
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Voice-Request-Id", "X-Requested-With"],
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


## SEED_VERSION = "v5-brands"
## SEED_VERSION = "v6-categories"
SEED_VERSION = "v8-samphone-full"


@app.on_event("startup")
async def seed():
    # Redis Phase-1 shared cache (fail-open if unavailable).
    try:
        redis_cache.set_namespace(os.environ.get("REDIS_NAMESPACE", "webapi") or "webapi")
        await redis_cache.connect()
    except Exception as exc:
        logger.warning("Redis startup skipped: %s", exc)

    # Phase 4: password-reset OTP pepper must be strong when Redis reset is required.
    # Missing/weak pepper aborts startup (fail closed). Never log the secret.
    try:
        require_redis = (os.environ.get("PASSWORD_RESET_REQUIRE_REDIS") or "1").strip().lower() in {
            "1",
            "true",
            "yes",
        }
        if require_redis:
            from password_reset import validate_otp_pepper_config

            validate_otp_pepper_config()
            logger.info("security_event=password_reset_otp_pepper_ok")
    except Exception as exc:
        logger.critical(
            "security_event=password_reset_otp_pepper_invalid err=%s",
            type(exc).__name__,
        )
        raise RuntimeError(
            "PASSWORD_RESET_OTP_PEPPER missing or weak — refusing to start webapi"
        ) from exc

    port = int(os.environ.get("BACKEND_PORT", os.environ.get("PORT", "8006")))
    if port in EXPO_PORTS:
        logger.error(
            "Backend is on port %s — same as Expo Metro! Use port 8006 for API: "
            "python -m uvicorn server:app --host 0.0.0.0 --port 8006 --reload",
            port,
        )
    if not FRONTEND_ASSETS.is_dir():
        logger.warning("Frontend assets folder missing: %s", FRONTEND_ASSETS)

    if USE_CATALOG_MYSQL or get_woo_db().configured():
        async def _warm_catalog() -> None:
            try:
                woo = get_woo_db()
                if hasattr(woo, "db") and hasattr(woo.db, "ensure_app_tables"):
                    await asyncio.to_thread(woo.db.ensure_app_tables)
                info = await asyncio.to_thread(woo.warm_catalog)
                _mark_catalog_mysql_live(reason="startup_warm")
                logger.info(
                    "Catalog ready (%s): %s products in %sms (hot_lists=%s)",
                    info.get("source") or "catalog",
                    info.get("products"),
                    info.get("load_ms"),
                    info.get("hot_lists_warmed"),
                )
                # Serve the saved homepage at once, then refresh it in the background.
                try:
                    _seed_public_home_rails_from_disk()
                    if "woo:all:18:public" in _home_rails_cache:
                        _schedule_home_rails_refresh("woo:all:18:public", "all", 18, None)
                        logger.info("Home rails served from disk; refresh scheduled")
                    elif hasattr(get_woo_db(), "home_rails"):
                        payload = await asyncio.to_thread(
                            get_woo_db().home_rails, part="all", limit=18, user=None
                        )
                        _remember_home_rails("woo:all:18:public", payload)
                        logger.info(
                            "Home rails cache primed (%s sections)",
                            len(payload.get("sections") or []),
                        )
                except Exception as rail_exc:
                    logger.warning("Home rails warm skipped: %s", rail_exc)
            except Exception as exc:
                logger.warning("Catalog warm failed: %s", exc)
                if _is_catalog_connectivity_error(exc):
                    _enable_memory_catalog_fallback(str(exc))

        # Stagger warm-up across uvicorn workers so restart does not stampede Hostinger MySQL.
        async def _warm_catalog_staggered() -> None:
            await asyncio.sleep((os.getpid() % 3) * 1.5)
            await _warm_catalog()

        asyncio.create_task(_warm_catalog_staggered())
        logger.info("Catalog source: MySQL clone (USE_CATALOG_MYSQL=1, WooCommerce REST disabled)")

        # Optional: push curated /banners to samphone.pt Elementor (off unless SAMPHONE_PUSH_TO_PT=1).
        from platform_sync import push_to_pt_enabled

        if (
            push_to_pt_enabled()
            and os.environ.get("PUBLISH_BANNERS_ON_STARTUP", "0") == "1"
            and _try_acquire_bg_job_lock("banner_publish")
        ):
            async def _publish_banners_once() -> None:
                await asyncio.sleep(8 + (os.getpid() % 3))
                try:
                    from live_mysql import push_home_banners_to_site
                    from seed_data import BANNERS

                    urls = [str(u).strip() for u in BANNERS if str(u).strip()]
                    result = await asyncio.to_thread(push_home_banners_to_site, urls)
                    if result.get("ok") and not result.get("skipped"):
                        logger.info("Published %s home banners to samphone.pt", result.get("slides"))
                    else:
                        logger.info("Banner publish skipped: %s", result.get("error") or result.get("reason"))
                except Exception as exc:
                    logger.warning("Banner publish on startup failed: %s", exc)

            asyncio.create_task(_publish_banners_once())
        else:
            logger.info("Banner publish to samphone.pt disabled (SAMPHONE_PUSH_TO_PT / PUBLISH_BANNERS_ON_STARTUP off)")

    if os.environ.get("SYNC_CATALOG_ON_STARTUP", "0") == "1":
        if _try_acquire_bg_job_lock("catalog_sync"):
            async def _sync_loop() -> None:
                from jobs.sync_catalog import sync_catalog_tick

                await asyncio.sleep(30)
                tick = 0
                # Full public-band remap about once per day (every ~288 ticks at 5 min).
                public_every = max(1, int(os.environ.get("SYNC_PUBLIC_PRICES_EVERY_TICKS", "288")))
                while True:
                    try:
                        # Don't burn Hostinger max_connections_per_hour while paused.
                        cdb = get_woo_db().db if hasattr(get_woo_db(), "db") else None
                        blocked = float(getattr(cdb, "_connect_blocked_until", 0) or 0)
                        if blocked and time.time() < blocked:
                            await asyncio.sleep(max(60, int(blocked - time.time())))
                            continue
                        tick += 1
                        result = await asyncio.to_thread(
                            sync_catalog_tick,
                            refresh_public_prices=(tick % public_every == 0),
                        )
                        logger.info("Catalog sync tick: %s", result)
                    except Exception as exc:
                        logger.warning("Catalog sync tick failed: %s", exc)
                    await asyncio.sleep(int(os.environ.get("SYNC_CATALOG_INTERVAL_SEC", "300")))

            asyncio.create_task(_sync_loop())
        else:
            logger.info("Catalog sync loop skipped on this worker (another worker holds the lock)")

    if os.environ.get("SYNC_WORKER", "0") == "1" and _try_acquire_bg_job_lock("platform_sync_worker"):
        async def _platform_sync_loop() -> None:
            from jobs.sync_worker import run_once

            await asyncio.sleep(12)
            while True:
                try:
                    await asyncio.to_thread(run_once)
                except Exception as exc:
                    logger.warning("Platform sync worker tick failed: %s", exc)
                await asyncio.sleep(int(os.environ.get("SYNC_WORKER_INTERVAL_SEC", "15")))

        asyncio.create_task(_platform_sync_loop())
    else:
        logger.info("Platform sync worker disabled (SYNC_WORKER off — shopping stays local)")

    # Default OFF: do not copy PT titles/descriptions onto EU/app (shared = image/price/stock/banners).
    from platform_sync import sync_titles_loop_enabled

    if sync_titles_loop_enabled():
        if _try_acquire_bg_job_lock("title_sync"):
            async def _title_sync_loop() -> None:
                from jobs.sync_catalog import sync_changed_products, sync_names_and_titles, sync_term_names

                await asyncio.sleep(15)
                try:
                    full = await asyncio.to_thread(sync_names_and_titles)
                    logger.info("Title sync from samphone.pt: %s", full)
                except Exception as exc:
                    logger.warning("Title sync from samphone.pt failed: %s", exc)
                while True:
                    try:
                        changed = await asyncio.to_thread(sync_changed_products, since_minutes=30, limit=500)
                        terms = await asyncio.to_thread(sync_term_names)
                        if int(changed.get("changed_posts") or 0) or int(terms.get("updated") or 0):
                            logger.info(
                                "Title follow-up sync: products=%s terms=%s",
                                changed.get("changed_posts"),
                                terms.get("updated"),
                            )
                    except Exception as exc:
                        logger.warning("Title follow-up sync failed: %s", exc)
                    await asyncio.sleep(int(os.environ.get("SYNC_TITLES_INTERVAL_SEC", "300")))

            asyncio.create_task(_title_sync_loop())
        else:
            logger.info("Title sync loop skipped on this worker (another worker holds the lock)")
    else:
        logger.info(
            "Title sync from samphone.pt disabled (SYNC_TITLES off — shared fields are image, B2B price, stock, banners)"
        )

    if USE_APP_MYSQL and get_app_db().configured():
        ok = await asyncio.to_thread(get_app_db().probe_startup)
        if ok:
            try:
                if ADMIN_PASSWORD:
                    await asyncio.to_thread(get_app_db().seed_admin_user, ADMIN_EMAIL, hash_password(ADMIN_PASSWORD))
                health = await asyncio.to_thread(get_app_db().health)
                logger.info("App MySQL ready: %s users, %s orders", health.get("users"), health.get("orders"))
            except Exception as exc:
                logger.warning("App MySQL post-probe setup deferred: %s", exc)
        else:
            # Auth/orders may be degraded, but do NOT force the product catalog onto
            # seed JSON — that empties Home rails and burns the Hostinger quota further.
            logger.warning(
                "App MySQL probe failed — auth/orders may be limited. "
                "Catalog keeps using MySQL/seed independently. Check Hostinger remote MySQL + IP allowlist."
            )

    async def _retry_catalog_mysql() -> None:
        """Re-enable catalog MySQL after Hostinger hourly quota / blips reset."""
        await asyncio.sleep(90)
        while True:
            try:
                if _CATALOG_MYSQL_LIVE is True:
                    await asyncio.sleep(300)
                    continue
                if not get_woo_db().configured():
                    await asyncio.sleep(300)
                    continue
                if await asyncio.to_thread(_reprobe_catalog_mysql):
                    try:
                        _home_rails_cache.clear()
                    except Exception:
                        pass
                    await asyncio.sleep(600)
                else:
                    await asyncio.sleep(180)
            except Exception as exc:
                logger.warning("Catalog MySQL retry failed: %s", exc)
                await asyncio.sleep(180)

    if USE_CATALOG_MYSQL or get_woo_db().configured():
        asyncio.create_task(_retry_catalog_mysql())

    async def _cart_abandonment_loop() -> None:
        """Periodic abandoned-cart reminders. Skipped in local/dev unless explicitly enabled."""
        from cart_email_jobs import abandoned_cart_emails_enabled, process_abandoned_cart_emails

        if not abandoned_cart_emails_enabled():
            logger.info(
                "Abandoned-cart email job disabled "
                "(set ENABLE_ABANDONED_CART_EMAILS=1 to enable)"
            )
            return

        await asyncio.sleep(120)
        backoff_sec = 3600
        while True:
            try:
                if USE_APP_MYSQL:
                    app = get_app_db()
                    if not app.configured() or not app.is_runtime_ready():
                        logger.info("Abandoned-cart job skipped — App MySQL unavailable")
                        await asyncio.sleep(backoff_sec)
                        continue
                await process_abandoned_cart_emails(None)
                backoff_sec = 3600
            except Exception as exc:
                msg = str(exc)
                # DNS / Hostinger remote MySQL blips — back off and avoid log spam
                if any(
                    s in msg
                    for s in (
                        "getaddrinfo failed",
                        "Can't connect to MySQL",
                        "timed out",
                        "Connection refused",
                        "Name or service not known",
                    )
                ):
                    backoff_sec = min(backoff_sec * 2, 6 * 3600)
                    logger.warning(
                        "Abandoned-cart email job: MySQL unreachable (%s). "
                        "Retrying in %ss. For local/dev set ENABLE_ABANDONED_CART_EMAILS=0.",
                        msg.split("\n")[0][:160],
                        backoff_sec,
                    )
                else:
                    logger.warning("Abandoned-cart email job failed: %s", exc)
                    backoff_sec = 3600
            await asyncio.sleep(backoff_sec)

    asyncio.create_task(_cart_abandonment_loop())

    async def _engagement_email_loop() -> None:
        """Wishlist / recently-viewed reminders for website + app accounts."""
        from engagement_email_jobs import engagement_emails_enabled, process_engagement_emails

        if not engagement_emails_enabled():
            logger.info(
                "Engagement email job disabled "
                "(set ENABLE_ENGAGEMENT_EMAILS=1 or ENABLE_ABANDONED_CART_EMAILS=1)"
            )
            return
        await asyncio.sleep(180)
        while True:
            try:
                await process_engagement_emails(None)
            except Exception as exc:
                logger.warning("Engagement email job failed: %s", exc)
            await asyncio.sleep(3600)

    asyncio.create_task(_engagement_email_loop())

    async def _alert_email_loop() -> None:
        from jobs.alert_emails import process_alert_emails

        await asyncio.sleep(90)
        interval = max(60, int(os.environ.get("ALERT_EMAIL_INTERVAL_SEC", "900")))
        while True:
            try:
                result = await process_alert_emails(None)
                logger.info("Alert email job: %s", result)
            except Exception as exc:
                logger.warning("Alert email job failed: %s", exc)
            await asyncio.sleep(interval)

    asyncio.create_task(_alert_email_loop())

    if USE_MEMORY and not _woo_catalog_enabled():
        if ADMIN_PASSWORD:
            memory_store.seed_admin_user(ADMIN_EMAIL, hash_password(ADMIN_PASSWORD))
            logger.info("Admin user seeded for %s (password from ADMIN_PASSWORD env)", ADMIN_EMAIL)
        else:
            logger.warning("ADMIN_PASSWORD unset — skipping memory admin seed")
        if memory_store.seed_meta(SEED_VERSION):
            logger.info(f"Memory catalog ready: {len(PRODUCTS)} products, {len(MODELS)} models ({SEED_VERSION})")
        return
    elif USE_MEMORY and _woo_catalog_enabled():
        if ADMIN_PASSWORD:
            memory_store.seed_admin_user(ADMIN_EMAIL, hash_password(ADMIN_PASSWORD))
        logger.info("USE_MEMORY=1 set but catalog MySQL is active — using MySQL for products")
        return
    if _app_mysql_enabled():
        return
    if not data_store.uses_mongo() or db is None:
        return
    meta = await db.meta.find_one({"_id": "seed"})
    if not meta or meta.get("version") != SEED_VERSION:
        await db.products.delete_many({})
        await db.products.insert_many([enrich_product_pricing(dict(p)) for p in PRODUCTS])
        await db.meta.update_one({"_id": "seed"}, {"$set": {"version": SEED_VERSION}}, upsert=True)
        logger.info(f"Seeded {len(PRODUCTS)} products ({SEED_VERSION})")


@app.on_event("shutdown")
async def shutdown_db_client():
    try:
        from integrations.dpd.client import close_dpd_client

        await close_dpd_client()
    except Exception:
        pass
    try:
        await redis_cache.close()
    except Exception:
        pass
    if client:
        client.close()
