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

import pandas as pd

from . import bulletin, labels, load, pipeline
from .sources import MissingFileError, data_dir


def parser() -> argparse.ArgumentParser:
    """Describe the command and its options, which is also what --help prints."""
    p = argparse.ArgumentParser(prog="mnh-bulletin", description="Build the quarterly bulletin.")
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="read, check, compute and write one quarter's bulletin")
    r.add_argument("--data", type=Path, default=None, help="folder with the five CSV exports")
    r.add_argument("--out", type=Path, default=Path("output"), help="folder for the outputs")
    r.add_argument("--months", choices=labels.READINGS, default=labels.AS_FILED, help="how to read the month labels")
    r.add_argument("--db", default=None, help="PostgreSQL URL (or set MNH_DATABASE_URL)")
    return p


def later_gaps(r: pipeline.Run) -> list[dict[str, str]]:
    """List the months after the bulletin's quarter that couldn't be used. When a late report keeps the newest
    quarter out, the run repeats an older one, and whoever runs it has to know."""
    end = pd.Period(r.quarter.replace(" ", ""), freq="Q").end_time.strftime("%Y-%m")
    t = r.tables["withheld_months"]
    return [{"month": str(a), "why": str(b)} for a, b in zip(t["month"], t["why"], strict=True) if str(a) > end]


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command and return its exit code: 0 when there is a bulletin, and 2 when the run stopped and said
    why."""
    args = parser().parse_args(argv)
    raw_dir = data_dir(args.data)
    try:
        result = pipeline.run(raw_dir, args.months)
        # I make the page before I write anything. If it fails, the last issue's page and tables stay together.
        html = bulletin.render(result)
        # The dashboard shows the same warnings as the bulletin's first page, so they travel with the facts.
        result.facts["before you use these figures"] = bulletin.Bulletin(result).caveats()
    except pipeline.NoBulletinError as err:
        # The files were checked but can't make a bulletin. I write what the checks found into a folder of its own,
        # leave the last issue as it was, and stop.
        pipeline.write_checks(err, args.out)
        print(f"Stopped: {err}\nWhat the checks found is in {args.out / pipeline.STOPPED}.", file=sys.stderr)
        return 2
    except (MissingFileError, ValueError) as err:
        # A file is missing or can't be read, or a column has changed, so I say which and stop.
        print(f"Stopped: {err}", file=sys.stderr)
        return 2
    written = pipeline.write_outputs(result, args.out)
    page = args.out / "bulletin.html"
    page.write_text(html, encoding="utf-8", newline="\n")
    written.append(page)
    failed = [f for f in result.findings if not f.passed]
    print(
        f"Read {raw_dir}: {len(result.findings)} checks, {len(failed)} found something "
        f"({sum(f.severity == 'hard' for f in failed)} hard)."
    )
    print(f"Bulletin quarter {result.quarter}, compared with {result.previous}.")
    for row in later_gaps(result):
        print(f"Left out, though it's newer: {row['month']} ({row['why']}).")
    print(f"Wrote {len(written)} files to {args.out}. The bulletin: {page}")
    url = args.db or os.environ.get(load.DATABASE_URL_ENV)
    if url:
        reader_password = os.environ.get(load.READER_PASSWORD_ENV)
        rows = load.write(pipeline.database_tables(result), url, reader_password)
        print(f"Wrote {len(rows)} tables to PostgreSQL ({sum(rows.values()):,} rows).")
        if reader_password:
            print(f"The dashboard's account, {load.READER}, can read them and change nothing.")
        print("If the dashboard is already running, restart it to see this quarter: docker compose restart superset")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
