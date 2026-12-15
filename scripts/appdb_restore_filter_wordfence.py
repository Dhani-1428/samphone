#!/usr/bin/env python3
"""
Filter an AppDB logical dump for clean MariaDB import on scratch hosts.

Problem
-------
`appdb_backup.py` sanitizes row text with UTF-8 ``replace``, which corrupts
Wordfence ``binary``/``varbinary`` IP (and similar) columns. Importing those
INSERT payloads fails with:

  ERROR 1180 (HY000): Got error 1 "Operation not permitted" during COMMIT

on tables such as ``wp_wfblockediplog``.

Safe treatment (this filter)
----------------------------
- Keep DROP/CREATE for every table (including all Wordfence tables).
- Skip INSERT/REPLACE data only for Wordfence tables whose CREATE TABLE
  declares ``binary`` / ``varbinary`` columns (schema-only for those).
- Pass all other statements unchanged (orders, claims, catalog, stock, …).

Does not modify the source dump file. Writes a filtered stream to stdout
or ``--output``. Intended for **scratch** restores only.
"""

from __future__ import annotations

import argparse
import gzip
import re
import sys
from pathlib import Path

CREATE_WF_RE = re.compile(r"^CREATE TABLE `(wp_wf[^`]+)`")
INSERT_RE = re.compile(r"^(INSERT|REPLACE)\s+INTO\s+`(wp_wf[^`]+)`", re.I)


def discover_binary_wf_tables(dump: Path) -> set[str]:
    opener = gzip.open if dump.name.endswith(".gz") else open
    mode = "rt"
    current: str | None = None
    buf: list[str] = []
    binary: set[str] = set()
    with opener(dump, mode, encoding="utf-8", errors="replace") as fh:  # type: ignore[arg-type]
        for line in fh:
            m = CREATE_WF_RE.match(line)
            if m:
                current = m.group(1)
                buf = [line]
                continue
            if current is None:
                continue
            buf.append(line)
            if "ENGINE=" in line and line.rstrip().endswith(";"):
                blob = "".join(buf).lower()
                if "binary(" in blob or "varbinary(" in blob:
                    binary.add(current)
                current = None
                buf = []
    return binary


def filter_stream(dump: Path, binary_tables: set[str], out) -> dict:
    opener = gzip.open if dump.name.endswith(".gz") else open
    skipping = False
    stats = {
        "lines_in": 0,
        "lines_out": 0,
        "inserts_skipped": 0,
        "binary_tables": sorted(binary_tables),
    }
    with opener(dump, "rt", encoding="utf-8", errors="replace") as fh:  # type: ignore[arg-type]
        for line in fh:
            stats["lines_in"] += 1
            if skipping:
                # End of multi-line INSERT when a line ends with ';'
                if line.rstrip().endswith(";"):
                    skipping = False
                    stats["inserts_skipped"] += 1
                continue
            m = INSERT_RE.match(line)
            if m and m.group(2) in binary_tables:
                # Single-line or start of multi-line INSERT
                if line.rstrip().endswith(";"):
                    stats["inserts_skipped"] += 1
                else:
                    skipping = True
                continue
            out.write(line)
            stats["lines_out"] += 1
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dump", required=True, type=Path)
    ap.add_argument("--output", type=Path, help="Filtered SQL path (default: stdout)")
    ap.add_argument(
        "--list-only",
        action="store_true",
        help="Print binary Wordfence tables and exit",
    )
    args = ap.parse_args()
    if not args.dump.is_file():
        print(f"MISSING_DUMP={args.dump}", file=sys.stderr)
        return 2

    binary = discover_binary_wf_tables(args.dump)
    print("WORDFENCE_BINARY_TABLES=" + ",".join(sorted(binary)) or "(none)", file=sys.stderr)
    if args.list_only:
        return 0

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", encoding="utf-8", newline="\n") as out:
            stats = filter_stream(args.dump, binary, out)
    else:
        stats = filter_stream(args.dump, binary, sys.stdout)

    print(
        "FILTER_OK "
        f"lines_in={stats['lines_in']} lines_out={stats['lines_out']} "
        f"inserts_skipped={stats['inserts_skipped']} "
        f"binary_tables={len(stats['binary_tables'])}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
