#!/usr/bin/env python3
"""Apply Phase E payment cutover on VPS trees (surgical). Run on the VPS only."""
from __future__ import annotations

import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
BACKUP_ROOT = Path(f"/root/samphone-phase-e-backups/{STAMP}")

MYAPI = Path("/var/www/myapi")
WEB = Path("/var/www/samphone-main/backend")

RESERVE_METHOD = '''
    def reserve_stripe_payment(self, payment_id: str, user_id: str) -> bool:
        """Atomically claim a Stripe payment before any stock is deducted.

        Callers must pass the canonical PaymentIntent id (`pi_`), never a Checkout Session id.
        """
        raw = (payment_id or "").strip()
        owner = (user_id or "").strip()
        if not raw or not owner:
            raise ValueError("payment_id and user_id are required")
        if not raw.startswith("pi_"):
            raise ValueError("Stripe payment claim requires a canonical PaymentIntent id")
        self.ensure_schema()
        try:
            with self._conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO stripe_payment_claims
                            (payment_id, user_id, status)
                        VALUES (%s, %s, 'reserved')
                        """,
                        (raw, owner),
                    )
            return True
        except pymysql.err.IntegrityError as exc:
            if exc.args and exc.args[0] == 1062:
                return False
            raise

    def mark_stripe_payment_claim(
        self, payment_id: str, status: str, order_id: Optional[str] = None
    ) -> None:
        raw = (payment_id or "").strip()
        if not raw:
            raise ValueError("payment_id is required")
        allowed = {"order_created", "inventory_failed", "order_insert_failed"}
        if status not in allowed:
            raise ValueError("invalid Stripe payment claim status")
        self.ensure_schema()
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE stripe_payment_claims
                    SET status = %s, order_id = %s
                    WHERE payment_id = %s
                    """,
                    (status, order_id, raw),
                )
'''

WEB_ORDER_OLD = '''    stripe_claimed = False
    pay_id = ""
    if stripe_service.is_stripe_paid_method(body.payment_method):
        pay_id = (
            (body.stripe_payment_intent_id or "").strip()
            or (body.stripe_checkout_session_id or "").strip()
        )
        if not pay_id:
            raise HTTPException(
                status_code=400,
                detail="Card / MB WAY / Multibanco requires a paid Stripe intent or checkout session",
            )
        current_uid = str(current.get("id") or "")
        if _app_mysql_enabled():
            from app_db import get_app_db

            already = await asyncio.to_thread(get_app_db().find_order_by_stripe_payment_id, pay_id)
            if already and str(already.get("user_id") or "") == current_uid:
                return already
        ok = await asyncio.to_thread(
            stripe_service.verify_stripe_payment,
            pay_id,
            charge,
            current_uid,
        )
        if not ok:
            raise HTTPException(status_code=402, detail="Payment not completed or amount mismatch")
        try:
            stripe_claimed = await data_store.reserve_stripe_payment(pay_id, current_uid)
        except Exception as exc:
            logger.exception("Stripe payment reservation failed")
            raise HTTPException(
                status_code=503,
                detail="Payment protection is temporarily unavailable. Please contact support before retrying.",
            ) from exc'''

WEB_ORDER_NEW = '''    stripe_claimed = False
    pay_id = ""
    checkout_session_id = ""
    if stripe_service.is_stripe_paid_method(body.payment_method):
        import phase_e_stripe_canonical as stripe_canonical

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
            stripe_canonical.resolve_canonical_payment,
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
            ) from exc'''

MYAPI_ORDER_OLD = '''    if stripe_service.is_stripe_paid_method(body.payment_method):
        pay_id = (
            (body.stripe_payment_intent_id or "").strip()
            or (body.stripe_checkout_session_id or "").strip()
        )
        if not pay_id:
            raise HTTPException(
                status_code=400,
                detail="Card / MB WAY / Multibanco requires a paid Stripe intent or checkout session",
            )
        ok = await asyncio.to_thread(
            stripe_service.verify_stripe_payment,
            pay_id,
            server_subtotal,
        )
        if not ok:
            raise HTTPException(status_code=402, detail="Payment not completed or amount mismatch")

    stock_lines = [{"product_id": i["product_id"], "quantity": i["quantity"]} for i in priced_items]'''

MYAPI_ORDER_NEW = '''    stripe_claimed = False
    pay_id = ""
    checkout_session_id = ""
    if stripe_service.is_stripe_paid_method(body.payment_method):
        import phase_e_stripe_canonical as stripe_canonical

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
            stripe_canonical.resolve_canonical_payment,
            submitted,
            server_subtotal,
            owner_email=owner_email,
            owner_user_id=current_uid,
        )
        if not resolved.ok or not (resolved.payment_intent_id or "").startswith("pi_"):
            raise HTTPException(status_code=402, detail="Payment not completed or amount mismatch")
        pay_id = resolved.payment_intent_id
        checkout_session_id = (resolved.checkout_session_id or "").strip()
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
            raise HTTPException(status_code=409, detail="This payment was already used for another order")

    stock_lines = [{"product_id": i["product_id"], "quantity": i["quantity"]} for i in priced_items]'''


def backup(path: Path) -> None:
    BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
    rel = path.as_posix().lstrip("/")
    dest = BACKUP_ROOT / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, dest)
    print(f"BACKUP {path} -> {dest}")


def patch_web_reserve(app_db: Path) -> None:
    text = app_db.read_text()
    if 'startswith("pi_")' in text and "def reserve_stripe_payment" in text:
        print(f"SKIP_PI_GUARD_ALREADY {app_db}")
        return
    old = '''    def reserve_stripe_payment(self, payment_id: str, user_id: str) -> bool:
        """Atomically claim a Stripe payment before any stock is deducted."""
        raw = (payment_id or "").strip()
        owner = (user_id or "").strip()
        if not raw or not owner:
            raise ValueError("payment_id and user_id are required")
        self.ensure_schema()'''
    new = '''    def reserve_stripe_payment(self, payment_id: str, user_id: str) -> bool:
        """Atomically claim a Stripe payment before any stock is deducted.

        Callers must pass the canonical PaymentIntent id (`pi_`), never a Checkout Session id.
        """
        raw = (payment_id or "").strip()
        owner = (user_id or "").strip()
        if not raw or not owner:
            raise ValueError("payment_id and user_id are required")
        if not raw.startswith("pi_"):
            raise ValueError("Stripe payment claim requires a canonical PaymentIntent id")
        self.ensure_schema()'''
    if old not in text:
        raise SystemExit(f"WEB_RESERVE_PATTERN_MISS {app_db}")
    app_db.write_text(text.replace(old, new, 1))
    print(f"PATCHED_WEB_RESERVE {app_db}")


def ensure_myapi_reserve(app_db: Path) -> None:
    text = app_db.read_text()
    if "def reserve_stripe_payment" in text and 'startswith("pi_")' in text:
        print(f"SKIP_MYAPI_RESERVE_ALREADY {app_db}")
        return
    if "def reserve_stripe_payment" in text:
        raise SystemExit("MYAPI_RESERVE_EXISTS_WITHOUT_PI_GUARD")
    if "Optional[" not in text.split("from typing import", 1)[-1][:200] and "Optional" not in text[:800]:
        # ensure Optional imported
        if "from typing import" in text:
            text = re.sub(
                r"from typing import ([^\n]+)",
                lambda m: m.group(0) if "Optional" in m.group(1) else m.group(0).rstrip() + ", Optional",
                text,
                count=1,
            )
    # Insert before find_order_by_stripe or at end of class-ish region near orders helpers
    anchor = "def find_order_by_stripe_payment_id"
    if anchor not in text:
        raise SystemExit("MYAPI_FIND_ORDER_ANCHOR_MISS")
    # insert methods just before find_order_by_stripe_payment_id
    idx = text.index(f"    {anchor}" if f"    {anchor}" in text else anchor)
    # find line start
    line_start = text.rfind("\n", 0, idx) + 1
    insert = RESERVE_METHOD.strip("\n") + "\n\n"
    app_db.write_text(text[:line_start] + insert + text[line_start:])
    print(f"ADDED_MYAPI_RESERVE {app_db}")


def patch_file(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text()
    if "phase_e_stripe_canonical" in text and "resolve_canonical_payment" in text:
        print(f"SKIP_ALREADY_{label} {path}")
        return
    if old not in text:
        raise SystemExit(f"PATTERN_MISS_{label}")
    path.write_text(text.replace(old, new, 1))
    print(f"PATCHED_{label} {path}")


def patch_myapi_order_payload(server: Path) -> None:
    """Store canonical pi_ on the order row when present."""
    text = server.read_text()
    old = '''            "stripe_payment_intent_id": body.stripe_payment_intent_id
            or body.stripe_checkout_session_id,'''
    new = '''            "stripe_payment_intent_id": pay_id
            or body.stripe_payment_intent_id
            or body.stripe_checkout_session_id,
            "stripe_checkout_session_id": checkout_session_id or getattr(body, "stripe_checkout_session_id", None),'''
    if old in text and "pay_id\n            or body.stripe_payment_intent_id" not in text:
        server.write_text(text.replace(old, new, 1))
        print(f"PATCHED_MYAPI_ORDER_PAYLOAD {server}")
    else:
        print(f"SKIP_MYAPI_ORDER_PAYLOAD {server}")


def main() -> int:
    canonical_src = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/samphone-payment-mig/phase_e_stripe_canonical.py")
    if not canonical_src.is_file():
        raise SystemExit(f"MISSING_CANONICAL {canonical_src}")

    targets = [
        MYAPI / "server.py",
        MYAPI / "app_db.py",
        MYAPI / "data_store.py",
        WEB / "server.py",
        WEB / "app_db.py",
        WEB / "data_store.py",
    ]
    for t in targets:
        if not t.is_file():
            raise SystemExit(f"MISSING {t}")
        backup(t)

    for dest_dir in (MYAPI, WEB):
        dest = dest_dir / "phase_e_stripe_canonical.py"
        backup(dest) if dest.exists() else None
        shutil.copy2(canonical_src, dest)
        print(f"DEPLOY_CANONICAL {dest}")

    patch_web_reserve(WEB / "app_db.py")
    ensure_myapi_reserve(MYAPI / "app_db.py")
    patch_file(WEB / "server.py", WEB_ORDER_OLD, WEB_ORDER_NEW, "WEB_ORDER")
    patch_file(MYAPI / "server.py", MYAPI_ORDER_OLD, MYAPI_ORDER_NEW, "MYAPI_ORDER")
    patch_myapi_order_payload(MYAPI / "server.py")

    # Compile check
    import py_compile

    for p in [
        MYAPI / "phase_e_stripe_canonical.py",
        WEB / "phase_e_stripe_canonical.py",
        MYAPI / "server.py",
        WEB / "server.py",
        MYAPI / "app_db.py",
        WEB / "app_db.py",
    ]:
        py_compile.compile(str(p), doraise=True)
        print(f"COMPILE_OK {p}")

    print(f"PHASE_E_APPLY_OK backup={BACKUP_ROOT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
