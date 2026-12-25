"""This module decides what the bulletin does with records that fail a check.

checks.py finds problems and fixes nothing. This module decides by severity, and says what it
decided for every row, so the bulletin's annex can list each record it treats differently:

1. I hold back a clinical row that breaks a hard rule. It stays out of every
   number, under query with the HMIS team. That covers the doubled January and
   March rows and the missing February. The file can't say which of two rows is
   right, so any repair would be a guess shown as data.
2. I repair names and places by a stated rule. Each facility is shown with its
   level beside its name as filed. Assumption: where they disagree, the tier is
   right (62 of the sample's 117 names disagree with their tier). I place
   facilities by district and never by GPS point. In the sample, 57 points of
   117 are outside Rwanda and 46 more are in the wrong province, so a map would
   look finished and mislead.
3. I flag a row that breaks a soft rule. It stays in the numbers, and the annex
   lists it.

Nothing here edits the input. The clinical rows the metrics use are the clean
months (every facility has exactly one row) minus any row a hard check failed.
"""

from __future__ import annotations

import pandas as pd

from . import reference as ref
from .checks import Finding
from .parse import Data

HOLD = "held back, under query with the HMIS team"
REPAIR_NAME = "shown with its level beside its name"
REPAIR_PLACE = "placed by its district; its GPS point isn't used"
FLAG = "kept in the figures, listed here"

LEVEL_ONE = {
    "Health Center": "Health centre",
    "District": "District hospital",
    "Provincial": "Provincial hospital",
    "Referral": "Referral hospital",
}

# The failing rows of these checks get a repair instead of what their severity would bring.
REPAIRED = {"C12": REPAIR_PLACE, "C13": REPAIR_PLACE, "C14": REPAIR_PLACE, "C15": REPAIR_NAME}

TREATMENT_COLUMNS = ["check", "severity", "table", "line", "facility_id", "reporting_month", "detail", "treatment"]


def clean_months(data: Data) -> list[pd.Period]:
    """List the months in which every facility has exactly one row."""
    c = data.typed["clinical_neonatal"]
    rows = c.groupby("reporting_month", observed=True)["facility_id"].agg(["size", "nunique"])
    n = data.typed["facilities"]["facility_id"].nunique()
    clean = rows[(rows["size"] == n) & (rows["nunique"] == n)]
    return sorted(pd.Period(m, freq="M") for m in clean.index)


def clinical_with_tier(data: Data, months: list[pd.Period] | None = None) -> pd.DataFrame:
    """Return the clinical rows with each facility's tier, its quarter, and all newborn deaths."""
    c = data.typed["clinical_neonatal"]
    if months is not None:
        c = c[c["reporting_month"].isin(months)]
    tiers = data.typed["facilities"].set_index("facility_id")["tier_level"].astype(str)
    out = c.assign(tier_level=c["facility_id"].map(tiers))
    out["newborn_deaths"] = out["neonatal_deaths_0_7d"] + out["neonatal_deaths_8_28d"]
    out["quarter"] = out["reporting_month"].map(lambda p: f"{p.year} Q{p.quarter}")
    return out


def treatment(findings: list[Finding]) -> pd.DataFrame:
    """List every failing row of every check, with what the bulletin does about it."""
    parts = []
    for f in findings:
        if f.passed or f.rows.empty:
            continue
        rows = f.rows.copy()
        default = HOLD if f.severity == "hard" else FLAG
        rows.insert(0, "check", f.id)
        rows.insert(1, "severity", f.severity)
        rows["treatment"] = REPAIRED.get(f.id, default)
        parts.append(rows)
    if not parts:
        return pd.DataFrame(columns=TREATMENT_COLUMNS)
    return pd.concat(parts, ignore_index=True)[TREATMENT_COLUMNS]


def query_list(treated: pd.DataFrame) -> pd.DataFrame:
    """List the clinical facility-months held back, one row each. This is the list to send the HMIS
    team, and the first thing to go through with them."""
    held = treated[(treated["table"] == "clinical_neonatal") & (treated["treatment"] == HOLD)]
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
    held = treated[(treated["table"] == "clinical_neonatal") & (treated["treatment"] == HOLD)]
    held_lines = set(held["line"].dropna().astype(int))
    return c[~c.index.isin(held_lines)]


def withheld_months(data: Data) -> pd.DataFrame:
    """List each month in the file's span that the bulletin can't use, and why."""
    c = data.typed["clinical_neonatal"]
    facilities = data.typed["facilities"]["facility_id"].nunique()
    span = pd.period_range(c["reporting_month"].min(), c["reporting_month"].max(), freq="M")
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
                reasons.append(f"{repeats[month]} facilities reported {how_often}")
            if unique < facilities:
                reasons.append(f"{facilities - unique} facilities didn't report")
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
    """Order the tiers from the lowest level up, with "All tiers" last."""
    order = {t: i for i, t in enumerate([*ref.TIER_ORDER, "All tiers"])}
    return values.map(order)
