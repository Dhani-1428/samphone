#!/usr/bin/env python3
"""
Samphone Stripe PaymentIntent claim migration orchestrator.

DEFAULT: dry-run / preflight only. Never touches production unless BOTH
approvals are present:

  --i-approve-production-payment-migration
  APPROVE_PRODUCTION_PAYMENT_MIGRATION=YES

Scratch rehearsals use --dest-db starting with scratch_ / samphone_scratch_.

Does not print full Stripe ids (cs_/pi_) — tags/fingerprints only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

BLOCKED_DB = {
    "u552904336_samappdb",
    "u552904336_NbzPn",
    "mysql",
    "information_schema",
    "performance_schema",
    "sys",
}


def tag(value: str, n: int = 10) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:n]


def eprint(*a: object) -> None:
    print(*a, file=sys.stderr)


def load_map(path: Path) -> list[dict]:
    data = json.loads(path.read_text())
    if not isinstance(data, list) or len(data) != 5:
        raise SystemExit(f"MAP_INVALID expected 5 rows, got {type(data)} len={getattr(data, '__len__', lambda: '?')()}")
    for row in data:
        for k in ("cs", "pi", "order_id"):
            if not str(row.get(k) or "").strip():
                raise SystemExit(f"MAP_ROW_MISSING {k}")
        if not str(row["cs"]).startswith("cs_"):
            raise SystemExit("MAP_CS_PREFIX")
        if not str(row["pi"]).startswith("pi_"):
            raise SystemExit("MAP_PI_PREFIX")
    return data


def connect(args):
    import pymysql

    password = os.environ.get(args.password_env, "")
    kwargs = dict(
        user=args.user,
        password=password,
        database=args.dest_db,
        charset="utf8mb4",
        autocommit=False,
        connect_timeout=20,
        read_timeout=120,
        write_timeout=120,
    )
    # Homebrew MariaDB root often uses unix_socket auth (empty password over TCP fails).
    if args.unix_socket:
        kwargs["unix_socket"] = args.unix_socket
    else:
        kwargs["host"] = args.host
        kwargs["port"] = args.port
    return pymysql.connect(**kwargs)


def refuse_if_production(args, *, allow_prod: bool) -> None:
    db = args.dest_db
    if db in BLOCKED_DB or "samappdb" in db or db.endswith("_NbzPn"):
        if not allow_prod:
            raise SystemExit(f"REFUSE_PRODUCTION_TARGET db={db}")
        if db != "u552904336_samappdb":
            raise SystemExit(f"REFUSE_UNEXPECTED_PROD db={db}")
    if allow_prod:
        if args.dest_db != "u552904336_samappdb":
            raise SystemExit("PROD_APPROVAL_REQUIRES_EXACT_APPDB")
        if os.environ.get("APPROVE_PRODUCTION_PAYMENT_MIGRATION") != "YES":
            raise SystemExit("MISSING_ENV_APPROVE_PRODUCTION_PAYMENT_MIGRATION")
        if not args.i_approve_production_payment_migration:
            raise SystemExit("MISSING_CLI_APPROVE_FLAG")
    else:
        if not (db.startswith("scratch_") or db.startswith("samphone_scratch_")):
            raise SystemExit(f"SCRATCH_PREFIX_REQUIRED got={db}")


def preflight(conn, mapping: list[dict]) -> dict:
    cur = conn.cursor()
    cur.execute("SELECT DATABASE()")
    db = cur.fetchone()[0]
    cur.execute(
        "SELECT COUNT(*) FROM information_schema.columns "
        "WHERE table_schema=%s AND table_name='stripe_payment_claims' "
        "AND column_name='canonical_payment_intent_id'",
        (db,),
    )
    has_canonical = cur.fetchone()[0] > 0
    cur.execute("SELECT COUNT(*) FROM stripe_payment_claims")
    claims = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM stripe_payment_claims WHERE payment_id LIKE 'cs_%'")
    cs = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM stripe_payment_claims WHERE payment_id LIKE 'pi_%'")
    pi = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM orders")
    orders = cur.fetchone()[0]

    cur.execute("SELECT payment_id, order_id, status FROM stripe_payment_claims")
    rows = {r[0]: {"order_id": r[1], "status": r[2]} for r in cur.fetchall()}

    missing = []
    for row in mapping:
        if row["cs"] not in rows:
            missing.append(row.get("cs_tag") or tag(row["cs"]))
    report = {
        "database": db,
        "claims": claims,
        "cs": cs,
        "pi": pi,
        "orders": orders,
        "has_canonical_column": has_canonical,
        "map_cs_present": len(mapping) - len(missing),
        "map_cs_missing_tags": missing,
        "ok": claims == 6 and cs == 5 and pi == 1 and not missing,
    }
    return report


def phase_a(conn) -> None:
    cur = conn.cursor()
    cur.execute(
        """
        ALTER TABLE stripe_payment_claims
          ADD COLUMN canonical_payment_intent_id VARCHAR(128) NULL,
          ADD COLUMN checkout_session_id VARCHAR(128) NULL,
          ADD COLUMN submitted_payment_id VARCHAR(128) NULL
        """
    )
    cur.execute(
        """
        ALTER TABLE orders
          ADD COLUMN stripe_checkout_session_id VARCHAR(128) NULL
            AFTER stripe_payment_intent_id
        """
    )
    conn.commit()


def phase_a_backfill(conn, mapping: list[dict]) -> None:
    cur = conn.cursor()
    for row in mapping:
        cur.execute(
            """
            UPDATE stripe_payment_claims
               SET canonical_payment_intent_id=%s,
                   checkout_session_id=%s,
                   submitted_payment_id=payment_id
             WHERE payment_id=%s
            """,
            (row["pi"], row["cs"], row["cs"]),
        )
        if cur.rowcount != 1:
            conn.rollback()
            raise SystemExit(f"BACKFILL_CS_MISS tag={row.get('cs_tag')}")
    cur.execute(
        """
        UPDATE stripe_payment_claims
           SET canonical_payment_intent_id=payment_id,
               submitted_payment_id=payment_id
         WHERE payment_id LIKE 'pi_%'
           AND (canonical_payment_intent_id IS NULL OR canonical_payment_intent_id='')
        """
    )
    conn.commit()


def phase_b_rewrite(conn, mapping: list[dict]) -> None:
    """Per-row: INSERT pi_ claim → UPDATE order → DELETE cs_ claim. Count stays 6."""
    cur = conn.cursor()
    for row in mapping:
        cs, pi, order_id = row["cs"], row["pi"], row["order_id"]
        try:
            cur.execute("SELECT user_id, status, order_id FROM stripe_payment_claims WHERE payment_id=%s FOR UPDATE", (cs,))
            claim = cur.fetchone()
            if not claim:
                raise RuntimeError("cs_claim_missing")
            user_id, status, claim_order = claim
            if claim_order != order_id:
                raise RuntimeError("order_id_mismatch")
            cur.execute(
                """
                INSERT INTO stripe_payment_claims
                  (payment_id, user_id, status, order_id, canonical_payment_intent_id,
                   checkout_session_id, submitted_payment_id)
                VALUES (%s,%s,%s,%s,%s,%s,%s)
                """,
                (pi, user_id, status, order_id, pi, cs, cs),
            )
            cur.execute(
                """
                UPDATE orders
                   SET stripe_payment_intent_id=%s,
                       stripe_checkout_session_id=%s
                 WHERE id=%s
                """,
                (pi, cs, order_id),
            )
            if cur.rowcount != 1:
                raise RuntimeError("order_update_miss")
            cur.execute("DELETE FROM stripe_payment_claims WHERE payment_id=%s", (cs,))
            if cur.rowcount != 1:
                raise RuntimeError("cs_delete_miss")
            conn.commit()
            eprint(f"PHASE_B_OK n={row.get('n')} cs_tag={row.get('cs_tag')} pi_tag={row.get('pi_tag')}")
        except Exception as exc:
            conn.rollback()
            raise SystemExit(f"PHASE_B_FAIL n={row.get('n')} tag={row.get('cs_tag')} err={type(exc).__name__}:{exc}") from exc


def add_unique_indexes(conn) -> None:
    cur = conn.cursor()
    cur.execute(
        "CREATE UNIQUE INDEX uq_stripe_claims_canonical_pi ON stripe_payment_claims (canonical_payment_intent_id)"
    )
    cur.execute("CREATE UNIQUE INDEX uq_orders_canonical_pi ON orders (stripe_payment_intent_id)")
    cur.execute("CREATE UNIQUE INDEX uq_orders_checkout_session ON orders (stripe_checkout_session_id)")
    conn.commit()


def verify(conn) -> dict:
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM stripe_payment_claims")
    claims = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM stripe_payment_claims WHERE payment_id LIKE 'cs_%'")
    cs = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM stripe_payment_claims WHERE payment_id LIKE 'pi_%'")
    pi = cur.fetchone()[0]
    cur.execute(
        "SELECT COUNT(*) FROM stripe_payment_claims WHERE canonical_payment_intent_id IS NOT NULL AND canonical_payment_intent_id<>''"
    )
    canon = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM orders")
    orders = cur.fetchone()[0]
    ok = claims == 6 and cs == 0 and pi == 6 and canon == 6
    return {"claims": claims, "cs_pk": cs, "pi_pk": pi, "canonical": canon, "orders": orders, "ok": ok}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=("preflight", "scratch-rehearse", "production"), required=True)
    ap.add_argument("--map", type=Path, required=True, help="phase1j_stripe_map.json (gitignored)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=3306)
    ap.add_argument("--unix-socket", default="", help="Prefer socket auth on local MariaDB")
    ap.add_argument("--user", default="root")
    ap.add_argument("--password-env", default="SCRATCH_DB_PASSWORD")
    ap.add_argument("--dest-db", required=True)
    ap.add_argument("--i-approve-production-payment-migration", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="Preflight only even in rehearse mode")
    args = ap.parse_args()

    mapping = load_map(args.map)
    eprint("MAP_LOADED n=5 tags=" + ",".join(str(r.get("cs_tag")) for r in mapping))

    allow_prod = args.mode == "production"
    refuse_if_production(args, allow_prod=allow_prod)

    if args.mode == "production":
        eprint("PRODUCTION_MODE_ARMED — still requires DB connectivity; abort with Ctrl-C if unintended")

    conn = connect(args)
    try:
        report = preflight(conn, mapping)
        print(json.dumps({"preflight": report}, indent=2))
        if not report["ok"]:
            return 2
        if args.mode == "preflight" or args.dry_run:
            eprint("STOP_PREFLIGHT_ONLY")
            return 0
        if report["has_canonical_column"]:
            eprint("COLUMNS_ALREADY_PRESENT — refusing blind re-run")
            return 3

        phase_a(conn)
        eprint("PHASE_A_DDL_OK")
        phase_a_backfill(conn, mapping)
        eprint("PHASE_A_BACKFILL_OK")
        phase_b_rewrite(conn, mapping)
        eprint("PHASE_B_OK")
        add_unique_indexes(conn)
        eprint("UNIQUE_INDEXES_OK")
        final = verify(conn)
        print(json.dumps({"verify": final}, indent=2))
        return 0 if final["ok"] else 4
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
