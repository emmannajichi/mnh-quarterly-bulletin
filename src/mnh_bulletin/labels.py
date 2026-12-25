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
# Assumption: when nine facilities in ten follow the pattern, the export made it, and the others lost a report.
NEARLY_ALL = 0.9

READING_COLUMNS = ["reading", "quarter", "months", "deliveries", "newborn deaths per 1,000 live births"]


def stepped_months(first: pd.Period, n: int) -> list[pd.Period]:
    """Return the months of n dates, 30 days apart, counted from the first day of a month."""
    start = first.start_time
    return [pd.Period(start + pd.Timedelta(days=STEP_DAYS * k), freq="M") for k in range(n)]


def follows(months: pd.Series) -> bool:
    """Say whether one facility's months are 30-day steps from its first, whatever order they come in.

    Over a few months 30-day steps and the calendar can agree. Then there is nothing to explain, so
    that doesn't count as a slip."""
    filed = sorted(months)
    steps = stepped_months(filed[0], len(filed))
    return filed == steps and steps != [filed[0] + k for k in range(len(filed))]


def followers(clinical: pd.DataFrame) -> list[str]:
    """List the facilities whose months follow the 30-day pattern."""
    readable = clinical[clinical["reporting_month"].notna()]
    by_facility = readable.groupby("facility_id", sort=False, observed=True)["reporting_month"]
    return [str(fid) for fid, months in by_facility if follows(months)]


def slipped(clinical: pd.DataFrame) -> bool:
    """Say whether the month labels look slipped, because nearly every facility follows the pattern.

    I don't ask for every facility. One lost report would break its facility's pattern, and the
    warning would vanish just when the file needs it most."""
    facilities = clinical["facility_id"].nunique()
    return facilities > 0 and len(followers(clinical)) >= NEARLY_ALL * facilities


def in_order(clinical: pd.DataFrame) -> pd.DataFrame:
    """Return the same rows, with each facility's months read as consecutive ones.

    Assumption: the rows of each facility come in the order they were filed, oldest or newest first.
    No column holds a filing date, so the order of the file is all there is to go on. I refuse when
    a facility doesn't follow the 30-day pattern, or when its rows are in neither order: then the
    file's order says nothing about months, and relabelling would invent them."""
    out = []
    refused = []
    for fid, rows in clinical.groupby("facility_id", sort=False, observed=True):
        labels = list(rows["reporting_month"])
        if rows["reporting_month"].isna().any() or not follows(rows["reporting_month"]):
            refused.append(str(fid))
            continue
        if labels == sorted(labels):
            ordered = rows
        elif labels == sorted(labels, reverse=True):
            ordered = rows.iloc[::-1]
        else:
            refused.append(str(fid))
            continue
        first = min(labels)
        months = pd.PeriodIndex([first + k for k in range(len(ordered))], freq="M")
        out.append(ordered.assign(reporting_month=pd.Series(months, index=ordered.index)))
    if refused:
        some = ", ".join(refused[:3]) + (f" and {len(refused) - 3} more" if len(refused) > 3 else "")
        raise ValueError(
            f"I can't read the months in order, because these facilities don't follow 30-day steps: {some}."
        )
    return pd.concat(out).sort_index()


def readings(clinical: pd.DataFrame) -> pd.DataFrame:
    """Compute each quarter's main figures under both readings, when the labels look slipped.

    This is how I judge what the question is worth. If the two readings told a
    different story about the quarter, nobody should publish either until it is
    settled. Nothing in the code decides that: a person has to read both, which
    is why the bulletin's notes print them side by side. In the sample
    both show a small fall in deliveries that is within chance, and death rates
    that barely move. I compare them on the facilities that follow the pattern."""
    if not slipped(clinical):
        return pd.DataFrame(columns=READING_COLUMNS)
    clinical = clinical[clinical["facility_id"].isin(followers(clinical))]
    try:
        ordered = in_order(clinical)
    except ValueError:
        # The labels look slipped but the rows are in no clear order, so I can warn and not compare.
        return pd.DataFrame(columns=READING_COLUMNS)
    out = []
    for name, rows in ((AS_FILED, clinical), (IN_ORDER, ordered)):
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
