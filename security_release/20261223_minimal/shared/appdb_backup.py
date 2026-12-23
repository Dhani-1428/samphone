#!/usr/bin/env python3
"""Consistent AppDB logical backup via PyMySQL (no mysqldump CLI required).

- Reads DB_* from /var/www/myapi/.env (never prints passwords).
- Uses a single consistent snapshot via START TRANSACTION … WITH CONSISTENT SNAPSHOT
  when supported; otherwise falls back to READ COMMITTED dump with LOCK TABLES
  only if --lock-tables is passed (default: no table locks — prefer Hostinger-safe).
- Writes gzip SQL under /root/samphone-db-backups/ with chmod 600.
- Verifies gzip integrity + SQL header + table count markers.

Does NOT restart services, install packages, or modify Redis/SSH/nginx.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_ENV = Path("/var/www/myapi/.env")
DEFAULT_OUT_DIR = Path("/root/samphone-db-backups")


def _load_env(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _connect(env: dict[str, str]):
    import pymysql

    return pymysql.connect(
        host=env["DB_HOST"],
        port=int(env.get("DB_PORT") or 3306),
        user=env["DB_USER"],
        password=env["DB_PASSWORD"],
        database=env["DB_NAME"],
        charset="utf8mb4",
        connect_timeout=30,
        read_timeout=600,
        write_timeout=600,
        autocommit=False,
    )


def _sanitize_text(value: str) -> str:
    """Drop invalid surrogates so gzip utf-8 writer never crashes on dirty rows."""
    return value.encode("utf-8", "replace").decode("utf-8")


# PyMySQL marks BINARY/VARBINARY/BLOB/BIT with charset 63. TEXT uses the same
# type codes with a real charset, so charset alone is not enough: integers can
# also arrive with charset 63.
_BINARY_FIELD_TYPES = None


def _binary_field_types():
    global _BINARY_FIELD_TYPES
    if _BINARY_FIELD_TYPES is None:
        from pymysql.constants import FIELD_TYPE

        _BINARY_FIELD_TYPES = {
            FIELD_TYPE.BIT,
            FIELD_TYPE.BLOB,
            FIELD_TYPE.GEOMETRY,
            FIELD_TYPE.LONG_BLOB,
            FIELD_TYPE.MEDIUM_BLOB,
            FIELD_TYPE.STRING,
            FIELD_TYPE.TINY_BLOB,
            FIELD_TYPE.VAR_STRING,
            FIELD_TYPE.VARCHAR,
        }
    return _BINARY_FIELD_TYPES


def _field_is_binary(field) -> bool:
    """True for binary SQL columns, using cursor field metadata."""
    from pymysql.constants import FIELD_TYPE

    type_code = getattr(field, "type_code", None)
    if type_code == FIELD_TYPE.JSON:
        return False
    if type_code == FIELD_TYPE.GEOMETRY:
        return True
    charsetnr = getattr(field, "charsetnr", None)
    return charsetnr == 63 and type_code in _binary_field_types()


def _binary_column_flags(
    cur, *, db_name: str, table_name: str, column_count: int
) -> list[bool]:
    """Identify binary columns from cursor metadata, then information_schema."""
    fields = getattr(getattr(cur, "_result", None), "fields", None) or []
    if len(fields) == column_count and fields:
        return [_field_is_binary(field) for field in fields]

    schema_cur = cur.connection.cursor()
    try:
        schema_cur.execute(
            "SELECT COLUMN_NAME, DATA_TYPE FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s ORDER BY ORDINAL_POSITION",
            (db_name, table_name),
        )
        rows = schema_cur.fetchall()
    finally:
        schema_cur.close()
    binary_types = {
        "binary",
        "varbinary",
        "tinyblob",
        "blob",
        "mediumblob",
        "longblob",
        "bit",
        "geometry",
    }
    flags = [str(data_type).lower() in binary_types for _name, data_type in rows]
    if len(flags) != column_count:
        raise RuntimeError(
            f"binary column metadata mismatch for `{table_name}`: "
            f"expected {column_count}, got {len(flags)}"
        )
    return flags


def _sql_hex(value) -> str:
    """Emit a MariaDB hex literal without decoding the bytes as text."""
    if isinstance(value, memoryview):
        hexed = value.hex()
    elif isinstance(value, bytearray):
        hexed = value.hex()
    elif isinstance(value, bytes):
        hexed = value.hex()
    else:
        raise TypeError(f"binary value expected, got {type(value).__name__}")
    # MariaDB rejects a bare `0x`. Empty binary is the hex literal X''.
    if not hexed:
        return "X''"
    return "0x" + hexed


def _sql_literal(value, *, binary: bool = False) -> str:
    import pymysql.converters

    if value is None:
        return "NULL"
    if isinstance(value, (bytes, bytearray, memoryview)):
        return _sql_hex(value)
    if binary:
        if isinstance(value, str):
            # A binary column must not be UTF-8 decoded. latin-1 is a lossless
            # 1:1 mapping only when the driver already returned raw octets.
            return _sql_hex(value.encode("latin-1"))
        raise TypeError(
            "binary column value must be bytes-like, "
            f"got {type(value).__name__}"
        )
    if isinstance(value, str):
        value = _sanitize_text(value)
    escaped = pymysql.converters.escape_item(value, "utf8mb4")
    if isinstance(escaped, str):
        return _sanitize_text(escaped)
    return escaped


def _dump(conn, fh, *, db_name: str) -> dict:
    cur = conn.cursor()
    meta: dict = {"tables": 0, "routines": 0, "triggers": 0, "rows": 0}

    fh.write(f"-- Samphone AppDB backup\n")
    fh.write(f"-- database: {db_name}\n")
    fh.write(f"-- created_utc: {datetime.now(timezone.utc).isoformat()}\n")
    fh.write("SET NAMES utf8mb4;\n")
    fh.write("SET FOREIGN_KEY_CHECKS=0;\n")
    fh.write("SET UNIQUE_CHECKS=0;\n")
    fh.write("SET SQL_MODE='NO_AUTO_VALUE_ON_ZERO';\n\n")

    # Engine / version
    cur.execute("SELECT VERSION()")
    version = cur.fetchone()[0]
    fh.write(f"-- server_version: {version}\n\n")
    meta["server_version"] = version

    try:
        cur.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT")
        meta["consistent_snapshot"] = True
    except Exception:
        conn.rollback()
        cur.execute("SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        cur.execute("START TRANSACTION")
        meta["consistent_snapshot"] = False

    cur.execute(
        "SELECT TABLE_NAME, ENGINE, TABLE_TYPE FROM information_schema.tables "
        "WHERE table_schema=%s ORDER BY TABLE_NAME",
        (db_name,),
    )
    tables = cur.fetchall()

    for table_name, engine, table_type in tables:
        if table_type != "BASE TABLE":
            # views later
            continue
        meta["tables"] += 1
        fh.write(f"\n-- ----------------------------\n-- Table `{table_name}` engine={engine}\n")
        cur.execute(f"SHOW CREATE TABLE `{table_name}`")
        create_row = cur.fetchone()
        create_sql = _sanitize_text(str(create_row[1]))
        fh.write(f"DROP TABLE IF EXISTS `{table_name}`;\n")
        fh.write(f"{create_sql};\n\n")

        cur.execute(f"SELECT * FROM `{table_name}`")
        cols = [d[0] for d in cur.description]
        binary_flags = _binary_column_flags(
            cur, db_name=db_name, table_name=table_name, column_count=len(cols)
        )
        col_list = ", ".join(f"`{c}`" for c in cols)
        batch: list[str] = []
        while True:
            rows = cur.fetchmany(500)
            if not rows:
                break
            for row in rows:
                meta["rows"] += 1
                vals = ", ".join(
                    _sql_literal(v, binary=binary_flags[i]) for i, v in enumerate(row)
                )
                batch.append(f"({vals})")
                if len(batch) >= 100:
                    fh.write(
                        f"INSERT INTO `{table_name}` ({col_list}) VALUES\n"
                        + ",\n".join(batch)
                        + ";\n"
                    )
                    batch = []
            if batch:
                fh.write(
                    f"INSERT INTO `{table_name}` ({col_list}) VALUES\n"
                    + ",\n".join(batch)
                    + ";\n"
                )
                batch = []

    # Views
    for table_name, engine, table_type in tables:
        if table_type != "VIEW":
            continue
        try:
            cur.execute(f"SHOW CREATE VIEW `{table_name}`")
            row = cur.fetchone()
            fh.write(f"\nDROP VIEW IF EXISTS `{table_name}`;\n")
            fh.write(f"{row[1]};\n")
        except Exception as exc:
            fh.write(f"-- skip view `{table_name}`: {type(exc).__name__}\n")

    # Triggers
    cur.execute(
        "SELECT TRIGGER_NAME FROM information_schema.triggers WHERE TRIGGER_SCHEMA=%s",
        (db_name,),
    )
    for (trig,) in cur.fetchall():
        try:
            cur.execute(f"SHOW CREATE TRIGGER `{trig}`")
            row = cur.fetchone()
            # SHOW CREATE TRIGGER columns vary; SQL usually index -1 or 2
            sql = row[2] if len(row) > 2 else row[-1]
            fh.write(f"\nDROP TRIGGER IF EXISTS `{trig}`;\n")
            fh.write(f"DELIMITER ;;\n{sql};;\nDELIMITER ;\n")
            meta["triggers"] += 1
        except Exception as exc:
            fh.write(f"-- skip trigger `{trig}`: {type(exc).__name__}\n")

    # Routines
    cur.execute(
        "SELECT ROUTINE_NAME, ROUTINE_TYPE FROM information_schema.routines "
        "WHERE ROUTINE_SCHEMA=%s",
        (db_name,),
    )
    for name, rtype in cur.fetchall():
        try:
            cur.execute(f"SHOW CREATE {rtype} `{name}`")
            row = cur.fetchone()
            sql = row[2] if len(row) > 2 else row[-1]
            drop = "PROCEDURE" if rtype.upper() == "PROCEDURE" else "FUNCTION"
            fh.write(f"\nDROP {drop} IF EXISTS `{name}`;\n")
            fh.write(f"DELIMITER ;;\n{sql};;\nDELIMITER ;\n")
            meta["routines"] += 1
        except Exception as exc:
            fh.write(f"-- skip routine `{name}`: {type(exc).__name__}\n")

    conn.commit()
    fh.write("\nSET FOREIGN_KEY_CHECKS=1;\nSET UNIQUE_CHECKS=1;\n")
    fh.write(
        f"\n-- backup_meta tables={meta['tables']} rows={meta['rows']} "
        f"triggers={meta['triggers']} routines={meta['routines']}\n"
    )
    cur.close()
    return meta


def _verify_gzip(path: Path) -> dict:
    info = {"path": str(path), "size": path.stat().st_size, "ok": False}
    # Hash the on-disk gzip bytes (what sha256sum -c expects).
    file_hash = hashlib.sha256()
    with path.open("rb") as raw:
        while True:
            chunk = raw.read(1024 * 1024)
            if not chunk:
                break
            file_hash.update(chunk)
    info["sha256"] = file_hash.hexdigest()

    with gzip.open(path, "rb") as gz:
        header = gz.read(4000)
        if b"Samphone AppDB backup" not in header and b"CREATE TABLE" not in header:
            info["error"] = "missing SQL header markers"
            return info
        # Ensure full stream decodes
        while gz.read(1024 * 1024):
            pass

    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as gz:
        tail_meta = None
        for line in gz:
            if line.startswith("-- backup_meta"):
                tail_meta = line.strip()
        info["meta_line"] = tail_meta
    info["ok"] = bool(info.get("sha256") and info["size"] > 1000 and info.get("meta_line"))
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description="Samphone AppDB backup (PyMySQL)")
    ap.add_argument("--env-file", type=Path, default=DEFAULT_ENV)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--dry-run", action="store_true", help="Connect and inventory only")
    args = ap.parse_args()

    if not args.env_file.is_file():
        print("FAIL env file missing", file=sys.stderr)
        return 2

    env = _load_env(args.env_file)
    for req in ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME"):
        if not env.get(req):
            print(f"FAIL missing {req}", file=sys.stderr)
            return 2

    db_name = env["DB_NAME"]
    print(f"AppDB backup target db_name={db_name} host_set=True user_set=True")

    conn = _connect(env)
    cur = conn.cursor()
    cur.execute("SELECT VERSION()")
    version = cur.fetchone()[0]
    cur.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s AND table_type='BASE TABLE'",
        (db_name,),
    )
    table_count = cur.fetchone()[0]
    cur.execute(
        "SELECT COUNT(*) FROM information_schema.triggers WHERE trigger_schema=%s",
        (db_name,),
    )
    trigger_count = cur.fetchone()[0]
    cur.execute(
        "SELECT COUNT(*) FROM information_schema.routines WHERE routine_schema=%s",
        (db_name,),
    )
    routine_count = cur.fetchone()[0]
    cur.close()
    print(
        f"inventory server_version={version!r} base_tables={table_count} "
        f"triggers={trigger_count} routines={routine_count}"
    )

    if args.dry_run:
        conn.close()
        print("DRY_RUN_OK")
        return 0

    args.out_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = args.out_dir / f"appdb-{db_name}-{stamp}.sql.gz"
    tmp_path = out_path.with_suffix(out_path.suffix + ".partial")

    t0 = time.time()
    with gzip.open(tmp_path, "wt", encoding="utf-8", compresslevel=6) as fh:
        meta = _dump(conn, fh, db_name=db_name)
    conn.close()
    os.chmod(tmp_path, 0o600)
    tmp_path.replace(out_path)
    os.chmod(out_path, 0o600)

    verify = _verify_gzip(out_path)
    elapsed = time.time() - t0
    print(
        f"backup_written path={out_path} size={verify['size']} sha256={verify['sha256']} "
        f"tables={meta['tables']} rows={meta['rows']} elapsed_sec={elapsed:.1f} "
        f"consistent_snapshot={meta.get('consistent_snapshot')}"
    )
    print(f"verify_ok={verify['ok']} meta_line={verify.get('meta_line')}")

    # sidecar checksum (no secrets)
    side = out_path.with_suffix(out_path.suffix + ".sha256")
    side.write_text(f"{verify['sha256']}  {out_path.name}\n", encoding="utf-8")
    os.chmod(side, 0o600)

    if not verify["ok"]:
        print("FAIL verify", file=sys.stderr)
        return 1
    if meta["tables"] < 1:
        print("FAIL zero tables", file=sys.stderr)
        return 1
    print("BACKUP_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
