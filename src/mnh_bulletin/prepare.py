"""This module decides what the bulletin does with records that fail a check.

checks.py finds problems and fixes nothing. This module decides by severity. What it decided for every
row goes to output/tables/annex.csv, and what has to be asked goes to query_list.csv.

1. I hold back a clinical row that breaks a hard rule. It stays out of every
   number, under query with the HMIS team. In the sample, that is every doubled
   January and March row. The file can't say which of two rows is right, so any
   repair would be a guess shown as data. The one place held rows still count is
   the comparison of the two ways to read the month labels (labels.py), which
   needs every row.
2. I repair names and places by a stated rule. Each facility is shown with its
   level beside its name as filed. Assumption: where they disagree, the tier is
   right (62 of the sample's 117 names disagree with their tier). I place
   facilities by district and never by GPS point. In the sample, 57 points of
   117 are outside Rwanda and 46 more are in the wrong province, so a map would
   look finished and mislead.
3. I flag a row that breaks a soft rule. It stays in the numbers, and annex.csv
   lists it.

Nothing here edits the input. The clinical rows the metrics use are the clean
months (every facility has exactly one row) minus any row a hard check failed.
"""

from __future__ import annotations

import pandas as pd

from . import reference as ref
from .checks import Finding
from .parse import Data, months_covered

HOLD = "held back, under query with the HMIS team"
QUERY = "under query with the HMIS team; left blank where unreadable"
REPAIR_NAME = "shown with its level beside its name"
REPAIR_PLACE = "placed by its district; its GPS point isn't used"
FLAG = "kept in the figures, listed here"

LEVEL_ONE = {
    "Health Center": "Health centre",
    "District": "District hospital",
    "Provincial": "Provincial hospital",
    "Referral": "Referral hospital",
    ref.UNKNOWN_LEVEL: ref.UNKNOWN_LEVEL,
}

# The failing rows of these checks get a repair instead of what their severity would bring.
REPAIRED = {"C12": REPAIR_PLACE, "C13": REPAIR_PLACE, "C14": REPAIR_PLACE, "C15": REPAIR_NAME}

# This is the longest list of facility IDs I print in a sentence.
FEW = 3

TREATMENT_COLUMNS = ["check", "severity", "table", "line", "facility_id", "reporting_month", "detail", "treatment"]


def levels_of(data: Data) -> pd.Series:
    """Return each facility's level, by facility ID. A level that can't be read becomes "Level not known"."""
    level = data.typed["facilities"].set_index("facility_id")["tier_level"]
    return level.astype(object).where(level.notna(), ref.UNKNOWN_LEVEL).astype(str)


def clean_months(data: Data) -> list[pd.Period]:
    """List the months in which every listed facility has exactly one row.

    This rule decides whether there is a bulletin at all, because a quarter needs three such months.
    I chose it because in the sample the trouble hits every facility at once, and a month with some
    facilities missing would show a fall in deliveries that never happened. Assumption: every
    facility in facilities.csv should report every month.

    It is the first thing I'd change on real data. One late or doubled report takes its month away
    from the whole country, and then the bulletin is late or repeats an older quarter. The Ministry
    would have to say what share of the reports makes a month usable."""
    c = data.typed["clinical_neonatal"]
    listed = set(data.typed["facilities"]["facility_id"])
    clean = []
    for month, ids in c.groupby("reporting_month", observed=True)["facility_id"]:
        # I compare the IDs themselves. A count alone would pass a month where a blank ID stands in for a
        # facility that didn't report. A row with an ID that isn't in the list is held back (check C03), and it
        # doesn't take the month away from the others.
        own = ids[ids.isin(listed)]
        if len(own) == len(listed) and set(own) == listed:
            clean.append(pd.Period(str(month), freq="M"))
    return sorted(clean)


def clinical_with_tier(data: Data, months: list[pd.Period] | None = None) -> pd.DataFrame:
    """Return the clinical rows with each facility's tier, its quarter, and all newborn deaths."""
    c = data.typed["clinical_neonatal"]
    if months is not None:
        c = c[c["reporting_month"].isin(months)]
    out = c.assign(tier_level=c["facility_id"].map(levels_of(data)))
    out["newborn_deaths"] = out["neonatal_deaths_0_7d"] + out["neonatal_deaths_8_28d"]
    out["quarter"] = out["reporting_month"].map(lambda p: f"{p.year} Q{p.quarter}")
    return out


def held_lines(treated: pd.DataFrame) -> set[int]:
    """Return the clinical file's line numbers that a hard check keeps out of the figures."""
    held = treated[(treated["table"] == "clinical_neonatal") & (treated["treatment"] == HOLD)]
    return set(held["line"].dropna().astype(int))


def treatment(findings: list[Finding]) -> pd.DataFrame:
    """List every failing row of every check, with what the bulletin does about it.

    One row can fail several checks. When a hard one holds it back, every line about that row says
    so, because it can't be out of the figures and in them at once."""
    parts = []
    for f in findings:
        if f.passed or f.rows.empty:
            continue
        rows = f.rows.copy()
        rows.insert(0, "check", f.id)
        rows.insert(1, "severity", f.severity)
        hard = rows["table"].map(lambda t: HOLD if t == "clinical_neonatal" else QUERY)
        rows["treatment"] = REPAIRED.get(f.id, hard if f.severity == "hard" else FLAG)
        parts.append(rows)
    if not parts:
        return pd.DataFrame(columns=TREATMENT_COLUMNS)
    out = pd.concat(parts, ignore_index=True)[TREATMENT_COLUMNS]
    same_row = (out["table"] == "clinical_neonatal") & out["line"].isin(held_lines(out))
    out.loc[same_row, "treatment"] = HOLD
    return out


def query_list(treated: pd.DataFrame) -> pd.DataFrame:
    """List the clinical facility-months held back, one row each, with the hard checks that held them. This
    is the list to send the HMIS team, and the first thing to go through with them."""
    held = treated[(treated["table"] == "clinical_neonatal") & (treated["severity"] == "hard")]
    if held.empty:
        return pd.DataFrame(columns=["facility_id", "reporting_month", "checks", "lines", "problems"])
    lines = held["line"].map(lambda v: "" if pd.isna(v) else str(int(v)))
    grouped = held.assign(lines=lines).groupby(["facility_id", "reporting_month"], sort=True)
    return grouped.agg(
        checks=("check", lambda s: ", ".join(sorted(set(s)))),
        lines=("lines", lambda s: ", ".join(v for v in sorted(set(s)) if v)),
        problems=("detail", lambda s: "; ".join(sorted(set(s)))),
    ).reset_index()


def usable_clinical(data: Data, treated: pd.DataFrame) -> pd.DataFrame:
    """Return the clinical rows the metrics may use: the clean months, minus the rows held back."""
    c = clinical_with_tier(data, clean_months(data))
    return c[~c.index.isin(held_lines(treated))]


def like_for_like(c: pd.DataFrame, listed: set[str], quarter: str, previous: str) -> tuple[pd.DataFrame, list[str]]:
    """Leave a facility out of both quarters when it lacks a month in either, and say which facilities those are.

    A facility with one report held back has a smaller total than it should, and the whole country would
    seem to have had fewer births. So I compare the same facilities over the same months. The front page
    says how many are left out. Their other months stay in the chart of months."""
    two = c["quarter"].isin([quarter, previous])
    months = c[two].groupby("facility_id")["reporting_month"].nunique()
    left_out = sorted(listed - set(months.index[months == 6]))
    return c[~(two & c["facility_id"].isin(left_out))], left_out


def held_in_clean_months(data: Data, treated: pd.DataFrame) -> pd.DataFrame:
    """List the rows that usable_clinical takes out of the clean months. I work it out from the rows
    themselves, so no row can leave the figures without the front page counting it, whatever broke it."""
    c = clinical_with_tier(data, clean_months(data))
    out = c.loc[c.index.isin(held_lines(treated)), ["facility_id", "reporting_month", "quarter"]]
    return out.assign(reporting_month=out["reporting_month"].astype(str)).reset_index()


def withheld_months(data: Data) -> pd.DataFrame:
    """List each month in the file's span that the bulletin can't use, and why."""
    c = data.typed["clinical_neonatal"]
    listed = set(data.typed["facilities"]["facility_id"])
    facilities = len(listed)
    ids = {pd.Period(str(m), freq="M"): set(g) for m, g in c.groupby("reporting_month", observed=True)["facility_id"]}
    span = months_covered(data)
    rows = c.groupby("reporting_month", observed=True)["facility_id"].agg(["size", "nunique"])
    counts = {pd.Period(str(m), freq="M"): (int(r["size"]), int(r["nunique"])) for m, r in rows.iterrows()}
    per_facility = c.groupby(["reporting_month", "facility_id"], observed=True).size()
    by_month = per_facility.groupby(level=0)
    most = {pd.Period(str(m), freq="M"): int(k) for m, k in by_month.max().items()}
    repeats = {pd.Period(str(m), freq="M"): int(k) for m, k in by_month.apply(lambda s: (s > 1).sum()).items()}
    clean = set(clean_months(data))
    out = []
    for month in span:
        if month in clean:
            continue
        size, unique = counts.get(month, (0, 0))
        reasons = []
        if size == 0:
            reasons.append(f"no report from any of the {facilities} facilities")
        else:
            if size > unique:
                how_often = "twice" if most[month] == 2 else "more than once"
                n = repeats[month]
                reasons.append(f"{n} {'facility' if n == 1 else 'facilities'} reported {how_often}")
            absent = sorted(listed - ids.get(month, set()))
            if absent:
                # A few names are worth printing, because somebody can ring them. A long list isn't.
                who = f" ({', '.join(absent)})" if len(absent) <= FEW else ""
                reasons.append(f"{len(absent)} {'facility' if len(absent) == 1 else 'facilities'} didn't report{who}")
            strangers = sorted(ids.get(month, set()) - listed)
            if strangers:
                named = ", ".join(f"'{s}'" for s in strangers[:FEW])
                reasons.append(f"{len(strangers)} ID not in facilities.csv reported ({named})")
        out.append(
            {"month": str(month), "rows": int(size), "facilities reporting": int(unique), "why": "; ".join(reasons)}
        )
    return pd.DataFrame(out, columns=["month", "rows", "facilities reporting", "why"])


def name_repairs(data: Data, treated: pd.DataFrame) -> pd.DataFrame:
    """List the facilities whose name contradicts their tier, and how the bulletin shows them."""
    ids = treated.loc[treated["check"] == "C15", "facility_id"].unique()
    f = data.typed["facilities"].set_index("facility_id").loc[ids]
    level = f["tier_level"].astype(str).map(LEVEL_ONE)
    return pd.DataFrame(
        {
            "facility_id": f.index,
            "name as filed": f["facility_name"].to_numpy(),
            "tier": f["tier_level"].astype(str).to_numpy(),
            "shown as": (f["facility_name"] + " (" + level + ", " + f["district"] + ")").to_numpy(),
        }
    )


def ordered_levels(values: pd.Series) -> pd.Series:
    """Order the tiers from the lowest level up, then any unknown level, with "All tiers" last."""
    order = {t: i for i, t in enumerate([*ref.TIER_ORDER, ref.UNKNOWN_LEVEL, "All tiers"])}
    return values.map(order)
