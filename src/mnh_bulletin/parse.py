"""Turn the raw text into typed columns: one deliberate rule per kind.

Why text first: sources.read_raw reads every cell as text, so nothing gets
converted by accident. Each kind of column (schema.py) then gets exactly one
rule here, and a cell that breaks its rule is recorded as a problem. I never
guess what it meant. The cost comes later: a clinical row with such a cell is
held back from every figure (prepare.py). In the sample's five files every cell
passes. The rules still earn their place, because the next export may not be so
tidy, and a pipeline that guesses is one nobody can audit.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd

from .schema import FIGURES_USE, SCHEMA, Column

COUNT = r"\d+"
DECIMAL = r"-?\d+(?:\.\d+)?"
PERCENT = r"(\d+(?:\.\d+)?)%"
MONTH = r"\d{4}-(?:0[1-9]|1[0-2])"
# DHIS2 writes its own months without the dash, as 202401.
DHIS2_MONTH = r"^(\d{4})(0[1-9]|1[0-2])$"
NEVER = "Never"

PROBLEM_COLUMNS = ["table", "line", "column", "value", "problem"]

# Assumption: when at least half of a column can't be read, and at least five cells, the file's format has changed.
# If the bulletin's figures use that column (schema.FIGURES_USE), I stop and show a cell, because the figures would
# come from what little is left. Blank cells don't count, since a blank is a gap in the reports and not a format.
FORMAT_SHARE, FORMAT_CELLS = 0.5, 5


@dataclass
class Parsed:
    """This is one table after parsing: its typed values, and the cells that couldn't be typed."""

    # The typed values keep each row's line number in the raw file as their index, so a problem can be traced back.
    data: pd.DataFrame
    # The problems have one row for each cell that broke its column's rule.
    problems: pd.DataFrame


@dataclass
class Data:
    """This holds everything the checks need: the raw text, the typed values and the problems."""

    raw: dict[str, pd.DataFrame]
    typed: dict[str, pd.DataFrame]
    problems: pd.DataFrame


def months_covered(data: Data) -> pd.PeriodIndex:
    """List the months the clinical file covers, from the first to the last that enough facilities report.

    One date typed as 2042-10 would otherwise stretch the file by eighteen years, and the bulletin
    would call every one of those months missing. Assumption: a month that fewer than one facility in
    ten reports is a typing error, or a month that has hardly begun to come in."""
    c = data.typed["clinical_neonatal"]
    reporting = c.groupby("reporting_month", observed=True)["facility_id"].nunique()
    enough = max(2, math.ceil(0.1 * data.typed["facilities"]["facility_id"].nunique()))
    real = reporting.index[reporting >= min(enough, reporting.max())]
    return pd.period_range(real.min(), real.max(), freq="M")


def to_month(text: pd.Series) -> pd.Series:
    """Turn YYYY-MM text into a monthly period. Anything else becomes NaT, which is pandas' missing date."""
    return pd.Series(pd.PeriodIndex(text, freq="M"), index=text.index)


def parse_column(raw: pd.Series, col: Column) -> tuple[dict[str, pd.Series], pd.Series, str]:
    """Return the typed series (one, or two for month_or_never), a mask of the
    cells that broke the rule, and the rule they broke, in words."""
    text = raw.str.strip()
    kind = col.kind

    if kind == "count":
        ok = text.str.fullmatch(COUNT)
        whole = pd.to_numeric(text.where(ok), errors="coerce").astype("Int64")
        return {col.name: whole}, ~ok, "not a whole number of 0 or more"

    if kind == "decimal":
        ok = text.str.fullmatch(DECIMAL)
        decimal = pd.to_numeric(text.where(ok), errors="coerce").astype("float64")
        return {col.name: decimal}, ~ok, "not a number"

    if kind == "percent":
        # Seven columns store a percentage as text, like "63%". I keep the number on a 0 to 100
        # scale, not 0 to 1, because that's how every reader of the bulletin will say it out loud.
        number = pd.to_numeric(text.str.extract(rf"^{PERCENT}$", expand=False), errors="coerce")
        ok = number.between(0, 100)
        return {col.name: number.where(ok)}, ~ok, "not a percentage from 0% to 100%"

    if kind in ("month", "month_or_never"):
        text = text.str.replace(DHIS2_MONTH, r"\1-\2", regex=True)

    if kind == "month":
        ok = text.str.fullmatch(MONTH)
        return {col.name: to_month(text.where(ok))}, ~ok, "not a YYYY-MM month"

    if kind == "month_or_never":
        # "Never" is an answer, not a blank: "the protocol was never
        # updated" may be exactly what a reader needs to know. So I keep it as
        # its own True/False column beside the date instead of folding it into
        # "missing", where it would look like nobody answered.
        never = text.eq(NEVER)
        is_month = text.str.fullmatch(MONTH)
        both = {col.name: to_month(text.where(is_month)), f"{col.name}_never": never}
        return both, ~(never | is_month), "neither a YYYY-MM month nor 'Never'"

    if kind == "category":
        ok = text.isin(col.allowed)
        answers = pd.Series(
            pd.Categorical(text.where(ok), categories=list(col.allowed), ordered=col.ordinal),
            index=raw.index,
        )
        return {col.name: answers}, ~ok, "not one of: " + ", ".join(col.allowed)

    # IDs, places and free text stay as they are, and the only rule here is that they can't be blank. The real
    # tests, such as the ID's format and the official district names, are in checks.py.
    ok = text.ne("")
    return {col.name: text}, ~ok, "blank"


def parse_table(table: str, raw: pd.DataFrame) -> Parsed:
    """Type every column of one table, collecting the cells that break a rule."""
    expected = [col.name for col in SCHEMA[table]]
    if set(raw.columns) != set(expected) or len(raw.columns) != len(expected):
        # If a future export renames, drops or adds a column, I want the run to stop here and name it. Their
        # order doesn't matter, because I read every column by its name.
        missing = [c for c in expected if c not in raw.columns]
        extra = [c for c in raw.columns if c not in expected]
        parts = [f"it lacks {', '.join(missing)}"] if missing else []
        parts += [f"it has {', '.join(extra)}, which I don't expect"] if extra else []
        raise ValueError(f"{table}.csv has the wrong columns: {' and '.join(parts) or 'one appears twice'}.")
    typed: dict[str, pd.Series] = {}
    problems: list[pd.DataFrame] = []
    for col in SCHEMA[table]:
        values, bad, why = parse_column(raw[col.name], col)
        typed.update(values)
        if bad.any():
            hits = raw.loc[bad, col.name]
            odd = hits[hits.str.strip().ne("")]
            used = col.name in FIGURES_USE.get(table, ())
            if used and len(odd) >= FORMAT_CELLS and len(odd) >= FORMAT_SHARE * len(raw):
                raise ValueError(
                    f"{table}.csv: {len(odd):,} of {len(raw):,} cells in {col.name} are {why}. "
                    f'The first is "{odd.iloc[0]}" on line {odd.index[0]}.'
                )
            problems.append(
                pd.DataFrame(
                    {
                        "table": table,
                        "line": hits.index,
                        "column": col.name,
                        "value": hits.to_numpy(),
                        "problem": why,
                    }
                )
            )
    found = pd.concat(problems, ignore_index=True) if problems else pd.DataFrame(columns=PROBLEM_COLUMNS)
    return Parsed(pd.DataFrame(typed, index=raw.index), found)


def build(raw: dict[str, pd.DataFrame]) -> Data:
    """Parse every table and gather all problems in one place."""
    parsed = {table: parse_table(table, frame) for table, frame in raw.items()}
    problems = [p.problems for p in parsed.values() if len(p.problems)]
    return Data(
        raw=raw,
        typed={table: p.data for table, p in parsed.items()},
        problems=pd.concat(problems, ignore_index=True) if problems else pd.DataFrame(columns=PROBLEM_COLUMNS),
    )
