"""Write a run's tables to PostgreSQL in three layers: raw, checked and bulletin.

- The raw layer holds the five files as text, one row per line of the file, and
  their hashes.
- The checked layer holds the typed tables, every check's result, and every
  flagged row with what the bulletin does about it.
- The bulletin layer holds the tables the HTML bulletin was made from. The
  dashboard reads these, so it agrees with the bulletin of the last run loaded.

Each run replaces every table whole, in one transaction: a quarter's tables are
rebuilt from its files, never patched. If anything fails halfway, the database
keeps the last complete run instead of half of this one.
"""

from __future__ import annotations

import re
from typing import Any

import pandas as pd
from psycopg import sql
from sqlalchemy import Connection, create_engine, text

DATABASE_URL_ENV = "MNH_DATABASE_URL"

# This is the dashboard's own account. It reads the tables and can change nothing, so a mistake or a
# break-in in Superset can't touch a health figure.
READER = "mnh_reader"
READER_PASSWORD_ENV = "MNH_DB_READER_PASSWORD"


def sql_name(name: str) -> str:
    """Turn a heading into a column name that people can type in SQL: "deaths per 1,000" becomes
    "deaths_per_1000"."""
    words = re.sub(r"[^0-9a-z]+", "_", name.lower().replace(",", "").replace("%", "pct")).strip("_")
    return words or "value"


def db_ready(frame: pd.DataFrame) -> pd.DataFrame:
    """Make a copy that PostgreSQL can take, with the line number as a column, months and categories
    as text, and plain lowercase column names."""
    out = frame.reset_index() if frame.index.name == "line" else frame.reset_index(drop=True)
    for col in out.columns:
        s = out[col]
        if isinstance(s.dtype, pd.PeriodDtype | pd.CategoricalDtype):
            # A missing month or category stays missing, and to_sql writes it as NULL.
            out[col] = s.astype(str).where(s.notna())
    out.columns = [sql_name(str(c)) for c in out.columns]
    return out


def grant_reader(conn: Connection, password: str) -> None:
    """Give the dashboard's account its password and its right to read.

    I do this on every load, in the same transaction, because replacing a table
    drops the rights people had on it. The account reads the checked and
    bulletin layers. The raw layer stays shut, since those are the files before
    any check, except for its list of files: the dashboard needs that to say
    whether its figures come from the sample.

    Assumption: the account this load runs as may create accounts, as the
    database's owner can in the compose file. On a managed server the
    administrator would create this one, once, with a standing right to read
    new tables (ALTER DEFAULT PRIVILEGES), and leave the password here unset.
    """
    driver: Any = conn.connection.driver_connection
    reader = sql.Identifier(READER)
    with driver.cursor() as cur:
        known = cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [READER]).fetchone()
        # CREATE ROLE takes no parameters, so psycopg quotes the password for me.
        account = "ALTER ROLE {} LOGIN PASSWORD {}" if known else "CREATE ROLE {} LOGIN PASSWORD {}"
        cur.execute(sql.SQL(account).format(reader, sql.Literal(password)))
        for layer in map(sql.Identifier, ("checked", "bulletin")):
            cur.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(layer, reader))
            cur.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {}").format(layer, reader))
        cur.execute(sql.SQL("GRANT USAGE ON SCHEMA raw TO {}").format(reader))
        cur.execute(sql.SQL("GRANT SELECT ON raw.inputs TO {}").format(reader))


def write(layers: dict[str, dict[str, pd.DataFrame]], url: str, reader_password: str | None = None) -> dict[str, int]:
    """Replace every table, layer by layer, in one transaction. With a
    reader_password, the dashboard's account gets its rights in it too.
    Returns the rows written, keyed "layer.table"."""
    engine = create_engine(url)
    written: dict[str, int] = {}
    try:
        with engine.begin() as conn:
            for layer, frames in layers.items():
                conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{sql_name(layer)}"'))
                for name, frame in frames.items():
                    db_ready(frame).to_sql(
                        sql_name(name), conn, schema=sql_name(layer), if_exists="replace", index=False
                    )
                    written[f"{sql_name(layer)}.{sql_name(name)}"] = len(frame)
            if reader_password:
                grant_reader(conn, reader_password)
    finally:
        engine.dispose()
    return written
