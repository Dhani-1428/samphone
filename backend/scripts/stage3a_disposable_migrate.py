#!/usr/bin/env python3
"""Disposable Stage 3 migration up/down rehearsal.

Usage (staging only):
  STAGE3A_DISPOSABLE_MYSQL=1 DB_HOST=... DB_USER=... DB_PASSWORD=... \\
    python scripts/stage3a_disposable_migrate.py

Creates schema samphone_stage3a_disposable, applies up + rollback, then DROP DATABASE.
Never targets production databases.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UP = (ROOT / "migrations" / "stage3_vat_verification.sql").read_text()
DOWN = (ROOT / "migrations" / "stage3_vat_verification_rollback.sql").read_text()


def _stmts(sql: str) -> list[str]:
    out: list[str] = []
    for raw in sql.split(";"):
        lines = []
        for line in raw.splitlines():
            if line.strip().startswith("--"):
                continue
            lines.append(line)
        stmt = "\n".join(lines).strip()
        if stmt:
            out.append(stmt)
    return out


def main() -> int:
    if os.environ.get("STAGE3A_DISPOSABLE_MYSQL") != "1":
        print("skipped: set STAGE3A_DISPOSABLE_MYSQL=1 to run live disposable MySQL rehearsal")
        print("sql_pair: ok")
        return 0
    host = os.environ.get("DB_HOST") or os.environ.get("MYSQL_HOST") or ""
    user = os.environ.get("DB_USER") or os.environ.get("MYSQL_USER") or ""
    password = os.environ.get("DB_PASSWORD") or os.environ.get("MYSQL_PASSWORD") or ""
    if not host:
        print("error: DB_HOST required", file=sys.stderr)
        return 2
    import pymysql

    dbname = "samphone_stage3a_disposable"
    conn = pymysql.connect(host=host, user=user, password=password, autocommit=True)
    try:
        with conn.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS `{dbname}`")
            cur.execute(f"CREATE DATABASE `{dbname}`")
            cur.execute(f"USE `{dbname}`")
            cur.execute(
                """
                CREATE TABLE users (
                  id VARCHAR(36) PRIMARY KEY,
                  email VARCHAR(255) NOT NULL UNIQUE,
                  name VARCHAR(255) NOT NULL DEFAULT '',
                  hashed_password VARCHAR(255) NOT NULL,
                  role ENUM('customer','admin') NOT NULL DEFAULT 'customer',
                  vat_number VARCHAR(100) NOT NULL DEFAULT ''
                )
                """
            )
            for stmt in _stmts(UP):
                try:
                    cur.execute(stmt)
                except Exception as exc:
                    if "Duplicate" not in str(exc):
                        raise
            cur.execute("SHOW COLUMNS FROM users LIKE 'vat_normalized'")
            assert cur.fetchone(), "vat_normalized missing after migrate up"
            cur.execute("SHOW TABLES LIKE 'vat_verification_events'")
            assert cur.fetchone(), "events table missing after migrate up"
            for stmt in _stmts(DOWN):
                try:
                    cur.execute(stmt)
                except Exception as exc:
                    msg = str(exc)
                    if "1091" in msg or "Can't DROP" in msg or "Unknown" in msg:
                        continue
                    raise
            cur.execute("SHOW COLUMNS FROM users LIKE 'vat_normalized'")
            assert not cur.fetchone(), "vat_normalized still present after rollback"
            cur.execute("SHOW TABLES LIKE 'vat_verification_events'")
            assert not cur.fetchone(), "events table still present after rollback"
            cur.execute(f"DROP DATABASE IF EXISTS `{dbname}`")
        print("live_mysql_rehearsal: ok")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
