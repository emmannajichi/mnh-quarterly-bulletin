"""Were the doubled months filed twice, or did their labels slip?

Every facility in the sample has two rows for January, two for March, and none
for February or December. At first sight those are reports filed twice. But it
still makes twelve rows for each facility, as many as a full year. And counting
forward from 1 January in steps of 30 days gives 1 and 31 January, 1 and 31
March, 30 April, 30 May and so on to 26 November: exactly the months the file
has, for all 117 facilities.

Assumption: something filled the month column by adding 30 days at a time, and
the second "January" is really February. If that's right, nothing was filed
twice and nothing is missing.

I can show that the pattern fits. I can't show from the file that it's what
happened, and a wrong guess here would move every figure into the wrong month.
So by default the bulletin takes the labels as filed and holds the doubled
months back. Once the people who own the export confirm it, one setting reads
the rows in the order they were filed instead.
"""

from __future__ import annotations

import pandas as pd

AS_FILED = "as-filed"
IN_ORDER = "in-order"
READINGS = (AS_FILED, IN_ORDER)

STEP_DAYS = 30

READING_COLUMNS = ["reading", "quarter", "months", "deliveries", "newborn deaths per 1,000 live births"]


def stepped_months(first: pd.Period, n: int) -> list[pd.Period]:
    """Return the months of n dates, 30 days apart, counted from the first day of a month."""
    start = first.start_time
    return [pd.Period(start + pd.Timedelta(days=STEP_DAYS * k), freq="M") for k in range(n)]


def slipped(clinical: pd.DataFrame) -> bool:
    """Say whether every facility's months, in file order, are 30-day steps.

    Over a few months 30-day steps and the calendar can agree. Then there is
    nothing to explain, so that doesn't count as a slip."""
    if clinical.empty or clinical["reporting_month"].isna().any():
        return False
    for _, months in clinical.groupby("facility_id", sort=False, observed=True)["reporting_month"]:
        filed = list(months)
        steps = stepped_months(filed[0], len(filed))
        if filed != steps or steps == [filed[0] + k for k in range(len(filed))]:
            return False
    return True


def in_order(clinical: pd.DataFrame) -> pd.DataFrame:
    """Return the same rows, with each facility's months read as consecutive ones.

    I refuse to do this when the labels don't follow the 30-day pattern: then
    file order says nothing about months, and relabelling would invent them."""
    if not slipped(clinical):
        raise ValueError("the month labels don't follow 30-day steps, so I can't read the rows in order")
    by_facility = clinical.groupby("facility_id", sort=False, observed=True)
    first = by_facility["reporting_month"].transform("first")
    months = [m + int(k) for m, k in zip(first, by_facility.cumcount(), strict=True)]
    return clinical.assign(reporting_month=pd.Series(pd.PeriodIndex(months, freq="M"), index=clinical.index))


def readings(clinical: pd.DataFrame) -> pd.DataFrame:
    """Compute each quarter's main figures under both readings, when the labels look slipped.

    This is how I judge what the question is worth: if both readings told a
    different story about the quarter, I wouldn't publish either."""
    if not slipped(clinical):
        return pd.DataFrame(columns=READING_COLUMNS)
    out = []
    for name, rows in ((AS_FILED, clinical), (IN_ORDER, in_order(clinical))):
        quarter = rows["reporting_month"].map(lambda m: f"{m.year} Q{m.quarter}")
        for q, g in rows.groupby(quarter):
            deaths = g["neonatal_deaths_0_7d"].sum() + g["neonatal_deaths_8_28d"].sum()
            out.append(
                {
                    "reading": name,
                    "quarter": q,
                    "months": ", ".join(sorted(g["reporting_month"].astype(str).unique())),
                    "deliveries": int(g["total_deliveries"].sum()),
                    "newborn deaths per 1,000 live births": round(1000 * deaths / g["live_births"].sum(), 1),
                }
            )
    return pd.DataFrame(out, columns=READING_COLUMNS)
