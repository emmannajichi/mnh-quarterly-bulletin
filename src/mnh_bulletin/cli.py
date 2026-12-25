"""This is the one command that runs everything.

    mnh-bulletin run [--data DIR] [--out DIR] [--months READING] [--db URL]

--data  the folder with the five CSV exports (default: $MNH_DATA_DIR, else ./data)
--out   where the bulletin, the tables and the run's manifest go (default: ./output)
--months  as-filed (the default), or in-order when the month labels have slipped
        and the export's owner has confirmed it (labels.py)
--db    a PostgreSQL URL; without it (and without $MNH_DATABASE_URL) nothing
        is written to a database

With $MNH_DB_READER_PASSWORD set, the load also gives the dashboard's account,
mnh_reader, that password and the right to read the tables, and nothing more.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from . import bulletin, labels, load, pipeline
from .sources import MissingFileError, data_dir


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mnh-bulletin", description="Build the quarterly bulletin.")
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="read, check, compute and write one quarter's bulletin")
    r.add_argument("--data", type=Path, default=None, help="folder with the five CSV exports")
    r.add_argument("--out", type=Path, default=Path("output"), help="folder for the outputs")
    r.add_argument("--months", choices=labels.READINGS, default=labels.AS_FILED, help="how to read the month labels")
    r.add_argument("--db", default=None, help="PostgreSQL URL (or set MNH_DATABASE_URL)")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    raw_dir = data_dir(args.data)
    try:
        result = pipeline.run(raw_dir, args.months)
    except (MissingFileError, ValueError) as err:
        # When a file is missing, a column is renamed or no quarter is complete, I say which and stop.
        print(f"Stopped: {err}", file=sys.stderr)
        return 2
    written = pipeline.write_outputs(result, args.out)
    page = bulletin.write(result, args.out / "bulletin.html")
    written.append(page)
    failed = [f for f in result.findings if not f.passed]
    print(
        f"Read {raw_dir}: {len(result.findings)} checks, {len(failed)} found something "
        f"({sum(f.severity == 'hard' for f in failed)} hard)."
    )
    print(f"Bulletin quarter {result.quarter}, compared with {result.previous}.")
    print(f"Wrote {len(written)} files to {args.out}. The bulletin: {page}")
    url = args.db or os.environ.get(load.DATABASE_URL_ENV)
    if url:
        reader_password = os.environ.get(load.READER_PASSWORD_ENV)
        rows = load.write(pipeline.database_tables(result), url, reader_password)
        print(f"Wrote {len(rows)} tables to PostgreSQL ({sum(rows.values()):,} rows).")
        if reader_password:
            print(f"The dashboard's account, {load.READER}, can read them and change nothing.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
