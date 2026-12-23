"""The bulletin's metrics: one function per metric, each with its definition and caveat.

I compute every metric on the rows prepare.py lets through: the clean months
(every facility has exactly one row; April to November 2024 in the sample),
minus any row a hard check failed. So the doubled January and March rows can't
leak in. The bulletin's quarter is the latest complete one, compared with the
quarter before (in the sample, July to September 2024 against April to June:
the only two quarters with all three months, each once). A partial quarter
only ever appears as monthly averages and rates, never as totals, because a
total over fewer months looks like a fall that never happened.

Why intervals: a facility records a handful of newborn deaths a month, so a
rate moves a lot by chance. Every rate here carries a 95% interval, and the
top-10 table marks places that chance alone could swap.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from . import reference as ref
from .parse import Data
from .prepare import clean_months, clinical_with_tier

# The sample's quarters. A run computes its own with latest_complete_quarter().
QUARTER = "2024 Q3"
PREVIOUS = "2024 Q2"
Z95 = 1.959964  # two-sided 95%: the alert line
Z998 = 3.090232  # two-sided 99.8%: the action line

CAUSES = {
    "death_birth_asphyxia": "Birth asphyxia",
    "death_prematurity": "Prematurity",
    "death_sepsis": "Sepsis",
    "death_congenital": "Congenital conditions",
    "death_other": "Other causes",
}


# ------------------------------------------------------------ the statistics


def byar_interval(count: int, z: float = Z95) -> tuple[float, float]:
    """95% interval for a Poisson count, by Byar's approximation.

    I use Byar rather than the exact (chi-squared) interval so the code needs no
    statistics library. From 5 events up it lands within 1% of the exact interval
    (tests/test_metrics.py tries every count to 400), and the counts in the
    bulletin run in the hundreds. Below 5 it drifts, and for a single event the
    lower limit is about half of what it should be, so I'd change the method
    before printing a rate for one small facility.
    """
    if count < 0:
        raise ValueError("a count can't be negative")
    k = count
    low = 0.0 if k == 0 else k * (1 - 1 / (9 * k) - z / (3 * math.sqrt(k))) ** 3
    k1 = k + 1
    high = k1 * (1 - 1 / (9 * k1) + z / (3 * math.sqrt(k1))) ** 3
    return low, high


@dataclass(frozen=True)
class Rate:
    """Events per `per` units of base, with its 95% interval."""

    events: int
    base: int
    per: int
    value: float
    low: float
    high: float


def rate(events: int, base: int, per: int = 1000) -> Rate:
    """A rate with Byar's interval on the events; the base is treated as fixed."""
    if base <= 0:
        raise ValueError("a rate needs a positive base")
    lo, hi = byar_interval(int(events))
    return Rate(int(events), int(base), per, per * events / base, per * lo / base, per * hi / base)


def within_chance(a: float, b: float, z: float = Z95) -> bool:
    """True when two Poisson counts differ by less than chance alone would allow.

    The difference of two Poisson counts has variance a + b, so I call two
    counts a near-tie when |a - b| < z * sqrt(a + b). For quarterly deliveries
    around 1,500 that's about 107: two facilities that close can swap places
    by chance from one quarter to the next.
    """
    return abs(a - b) < z * math.sqrt(a + b)


# ------------------------------------------------------------ the data slice


def clean_clinical(data: Data) -> pd.DataFrame:
    """Clinical rows for the clean months, with tier, quarter and total newborn deaths."""
    return clinical_with_tier(data, clean_months(data))


def complete_quarters(c: pd.DataFrame) -> list[str]:
    """Quarters for which all three months are in the usable rows, oldest first."""
    months = c.groupby("quarter")["reporting_month"].nunique()
    return sorted(str(q) for q, n in months.items() if n == 3)


def latest_complete_quarter(c: pd.DataFrame) -> tuple[str, str]:
    """The bulletin's quarter and the one before it, both complete.

    I stop if there aren't two complete quarters in a row: a bulletin with
    nothing to compare against, or compared across a gap, would read as a
    trend it isn't.
    """
    done = complete_quarters(c)
    if not done:
        raise ValueError("No complete quarter in the usable rows: nothing to report.")
    current = done[-1]
    year, q = int(current[:4]), int(current[-1])
    previous = f"{year} Q{q - 1}" if q > 1 else f"{year - 1} Q4"
    if previous not in done:
        raise ValueError(f"{current} is complete but {previous} isn't, so there's nothing to compare it with.")
    return current, previous


def facility_labels(data: Data) -> pd.DataFrame:
    """Name as filed, with the tier beside it.

    Assumption: where a name and a tier disagree, the tier is right. The tier lines up with
    everything else (delivery volume, NICU and CPAP equipment), while the names follow a
    template. The Ministry's facility list would settle it."""
    f = data.typed["facilities"].set_index("facility_id")
    return pd.DataFrame(
        {
            "name": f["facility_name"].astype(str),
            "tier": f["tier_level"].astype(str),
            "district": f["district"].astype(str),
            "province": f["province"].astype(str),
        }
    )


# ------------------------------------------------------------ the metric cards


def deliveries(c: pd.DataFrame, quarter: str = QUARTER, previous: str = PREVIOUS) -> pd.DataFrame:
    """Deliveries by tier and in total, for the quarter and the one before."""
    two = c[c["quarter"].isin([previous, quarter])]
    by_tier = two.pivot_table(
        index="tier_level", columns="quarter", values="total_deliveries", aggfunc="sum", observed=True
    ).reindex(ref.TIER_ORDER)
    # A slice with no facilities of some tier (one province, say) just leaves it out.
    by_tier = by_tier.dropna(how="all")
    by_tier.loc["All tiers"] = by_tier.sum()
    out = by_tier[[previous, quarter]].astype(int)
    out["change"] = out[quarter] - out[previous]
    out["change %"] = (100 * out["change"] / out[previous]).round(1)
    return out.reset_index(names="tier")


def top_ten(
    c: pd.DataFrame, labels: pd.DataFrame, quarter: str = QUARTER, previous: str = PREVIOUS, n: int = 10
) -> pd.DataFrame:
    """The top facilities by deliveries in the quarter, with last quarter's rank
    beside each, and a flag where the next place down is within chance.

    Assumption: deliveries are a fair stand-in for the bulletin's "patient
    volume". No file holds outpatient visits or admissions, and deliveries are
    the core service of the care this bulletin covers."""
    sums = c[c["quarter"].isin([previous, quarter])].pivot_table(
        index="facility_id", columns="quarter", values="total_deliveries", aggfunc="sum"
    )
    sums = sums.reindex(columns=[previous, quarter])
    ranks = sums.rank(ascending=False, method="min")
    top = sums[quarter].dropna().sort_values(ascending=False).head(n)
    ids = top.index
    out = pd.DataFrame(
        {
            "rank": ranks[quarter].reindex(ids).astype(int),
            "name": labels["name"].reindex(ids),
            "tier": labels["tier"].reindex(ids),
            "district": labels["district"].reindex(ids),
            "deliveries": top.astype(int),
            # A facility with no rows last quarter (new, or all held back) gets
            # blanks here instead of stopping the run.
            "previous deliveries": sums[previous].reindex(ids).astype("Int64"),
            "previous rank": ranks[previous].reindex(ids).astype("Int64"),
        },
        index=ids,
    )
    below = top.shift(-1)
    out["near-tie with next"] = [bool(pd.notna(b) and within_chance(a, b)) for a, b in zip(top, below, strict=True)]
    return out.reset_index(names="facility_id")[
        [
            "rank",
            "facility_id",
            "name",
            "tier",
            "district",
            "deliveries",
            "previous deliveries",
            "previous rank",
            "near-tie with next",
        ]
    ]


def newborn_rates(c: pd.DataFrame, quarter: str = QUARTER) -> pd.DataFrame:
    """Newborn deaths per 1,000 live births and stillbirths per 1,000 births, by
    tier with intervals.

    These are rates as facilities recorded them, not the national newborn
    mortality rate a household survey measures, so they never sit beside the
    survey's figure. Tiers differ by case mix (referral hospitals take the
    newborns who need the most care), so a tier is compared with itself over time, and a
    facility with its own tier."""
    q = c[c["quarter"] == quarter]
    rows = []
    for tier, g in list(q.groupby("tier_level", observed=True)) + [("All tiers", q)]:
        d = rate(g["newborn_deaths"].sum(), g["live_births"].sum())
        s = rate(g["stillbirths"].sum(), g["total_deliveries"].sum())
        rows.append(
            {
                "tier": tier,
                "facilities": g["facility_id"].nunique(),
                "live births": d.base,
                "newborn deaths": d.events,
                "deaths per 1,000": round(d.value, 1),
                "deaths low": round(d.low, 1),
                "deaths high": round(d.high, 1),
                "births": s.base,
                "stillbirths": s.events,
                "stillbirths per 1,000": round(s.value, 1),
                "stillbirths low": round(s.low, 1),
                "stillbirths high": round(s.high, 1),
            }
        )
    order = {t: i for i, t in enumerate(list(ref.TIER_ORDER) + ["All tiers"])}
    return pd.DataFrame(rows).sort_values("tier", key=lambda s: s.map(order)).reset_index(drop=True)


def rate_change(
    c: pd.DataFrame, events: str, base: str, quarter: str = QUARTER, previous: str = PREVIOUS, per: int = 1000
) -> dict:
    """The change in a rate between two quarters, with a 95% interval on the
    difference (normal approximation: fine for counts in the hundreds)."""
    out = {}
    for q in (previous, quarter):
        g = c[c["quarter"] == q]
        out[q] = (g[events].sum(), g[base].sum())
    (e0, b0), (e1, b1) = out[previous], out[quarter]
    r0, r1 = per * e0 / b0, per * e1 / b1
    se = per * math.sqrt(e0 / b0**2 + e1 / b1**2)
    diff = r1 - r0
    return {
        "previous": round(float(r0), 1),
        "current": round(float(r1), 1),
        "change": round(float(diff), 1),
        "low": round(float(diff - Z95 * se), 1),
        "high": round(float(diff + Z95 * se), 1),
        "within chance": bool(abs(diff) < Z95 * se),
    }


def causes(c: pd.DataFrame, quarter: str = QUARTER) -> pd.DataFrame:
    """Each cause's share of newborn deaths in the quarter, all tiers. Counts sit beside the
    shares: "other causes" is the largest group in the sample, so every other share depends on
    what lands there."""
    q = c[c["quarter"] == quarter]
    counts = q[list(CAUSES)].sum()
    total = int(counts.sum())
    return (
        pd.DataFrame(
            {
                "cause": [CAUSES[k] for k in counts.index],
                "deaths": counts.astype(int).to_numpy(),
                "share %": (100 * counts / total).round(1).to_numpy(),
            }
        )
        .sort_values("deaths", ascending=False)
        .reset_index(drop=True)
    )


def at_risk(c: pd.DataFrame, quarter: str = QUARTER) -> pd.DataFrame:
    """Low birth weight, early birth and low Apgar score per 100 live births, by tier. These are newborn
    complications, never to be called maternal complications: no file holds
    maternal complications or maternal deaths."""
    q = c[c["quarter"] == quarter].assign(preterm=lambda d: d["preterm_births_28_32w"] + d["preterm_births_32_37w"])
    rows = []
    for tier, g in list(q.groupby("tier_level", observed=True)) + [("All tiers", q)]:
        live = g["live_births"].sum()
        rows.append(
            {
                "tier": tier,
                "low birth weight per 100": round(100 * g["birth_weight_less_2500g"].sum() / live, 1),
                "preterm per 100": round(100 * g["preterm"].sum() / live, 1),
                "Apgar under 7 per 100": round(100 * g["apgar_less_7_at_5min"].sum() / live, 1),
            }
        )
    order = {t: i for i, t in enumerate(list(ref.TIER_ORDER) + ["All tiers"])}
    return pd.DataFrame(rows).sort_values("tier", key=lambda s: s.map(order)).reset_index(drop=True)


def completeness(data: Data) -> dict:
    """Reporting completeness, two ways: (a) the HMIS score as supplied, though
    nothing says which reports or which period it covers; (b) months received of
    months expected in the clinical file. In the sample, (b) is the same for every
    facility (10 months each), while (a) runs from 50% to 99%."""
    g = data.typed["governance"]["hmis_reporting_completeness"]
    c = data.typed["clinical_neonatal"]
    months = pd.period_range(c["reporting_month"].min(), c["reporting_month"].max(), freq="M")
    received = c.groupby("facility_id")["reporting_month"].nunique()
    return {
        "supplied median %": float(g.median()),
        "supplied lowest %": float(g.min()),
        "supplied highest %": float(g.max()),
        "facilities under 70%": int((g < 70).sum()),
        "facilities": int(g.size),
        "months expected": len(months),
        "months received (every facility)": sorted(received.unique().tolist()),
    }


def monthly_average(c: pd.DataFrame, quarter: str, column: str = "total_deliveries") -> float:
    """Deliveries per month of reports: how a partial quarter can be compared without faking a fall."""
    q = c[c["quarter"] == quarter]
    return float(q[column].sum() / q["reporting_month"].nunique())


def monthly_rates(
    c: pd.DataFrame, events: str = "newborn_deaths", base: str = "live_births", per: int = 1000
) -> pd.DataFrame:
    """The rate month by month over the clean months, with 95% intervals: the trend
    line. Months prepare.py holds back never appear (in the sample, January to March)."""
    rows = []
    for month, g in c.groupby("reporting_month", observed=True):
        r = rate(g[events].sum(), g[base].sum(), per)
        rows.append(
            {
                "month": month,
                "events": r.events,
                "base": r.base,
                "rate": round(r.value, 1),
                "low": round(r.low, 1),
                "high": round(r.high, 1),
            }
        )
    return pd.DataFrame(rows)


def funnel_limits(p0: float, n: Any, z: float) -> tuple[np.ndarray, np.ndarray]:
    """Lower and upper limits around a proportion p0 for a facility with base n.

    I use the normal approximation to the binomial, p0 +/- z * sqrt(p0 (1 - p0) / n). It holds
    when n * p0 is above about 5. In Q3 the smallest n * p0 is about 10 for newborn deaths (a
    health centre with 166 live births, at its level's 6.3%) and about 5 for stillbirths (a health
    centre with 172 deliveries, at 3.2%), so the stillbirth limits are the rougher of the two."""
    se = np.sqrt(p0 * (1 - p0) / np.asarray(n, dtype=float))
    return np.clip(p0 - z * se, 0, None), p0 + z * se


def facility_funnel(
    c: pd.DataFrame,
    labels: pd.DataFrame,
    quarter: str = QUARTER,
    events: str = "newborn_deaths",
    base: str = "live_births",
    per: int = 1000,
) -> pd.DataFrame:
    """The newborn death rate by facility: each facility's rate for the quarter against its own
    level's pooled rate (like with like, since levels see different newborns), and where it
    falls. Inside the alert lines (95%) is what chance alone produces; past the action line
    (99.8%) chance is very unlikely, and the first thing to check is the data, then the care."""
    q = c[c["quarter"] == quarter]
    sums = q.groupby("facility_id")[[events, base]].sum().astype(int)
    out = sums.join(labels[["name", "tier", "district"]])
    pooled = out.groupby("tier")[events].sum() / out.groupby("tier")[base].sum()
    p0 = out["tier"].map(pooled).astype(float)
    p = out[events] / out[base]
    z = (p - p0) / np.sqrt(p0 * (1 - p0) / out[base])
    out["rate"] = (per * p).round(1)
    out["level rate"] = (per * p0).round(1)
    out["z"] = z.round(2)
    out["position"] = np.select(
        [z > Z998, z > Z95, z < -Z998, z < -Z95],
        ["above the action line", "above the alert line", "below the action line", "below the alert line"],
        default="inside the lines",
    )
    return out.reset_index()


def dispersion(funnel: pd.DataFrame, levels: list[str] | None = None) -> dict:
    """How widely facilities spread around their level's rate, against what chance alone gives.

    I use Spiegelhalter's dispersion ratio: the mean of the facilities' squared z-scores. Near 1,
    chance explains the spread. Real routine data usually sits above 1, because facilities also
    differ for real reasons, and then the funnel's lines must be widened before anyone is flagged.
    Well below 1, facilities differ less than chance allows, which recorded counts rarely do. In
    this sample it's one more sign that the files were made for this exercise, not exported
    from real records. Outside the alert lines, chance alone puts about 1 facility in 20."""
    f = funnel if levels is None else funnel[funnel["tier"].isin(levels)]
    z = f["z"].astype(float)
    return {
        "facilities": len(f),
        "dispersion": round(float((z**2).mean()), 2),
        "outside the alert lines": int((f["position"] != "inside the lines").sum()),
        "expected by chance": round(len(f) * 0.05, 1),
    }


def facility_change(
    c: pd.DataFrame,
    labels: pd.DataFrame,
    column: str = "total_deliveries",
    quarter: str = QUARTER,
    previous: str = PREVIOUS,
) -> pd.DataFrame:
    """Each facility's change between the two quarters, largest fall first: it tells the
    bulletin whether a level's change is broad or comes from one facility."""
    sums = c[c["quarter"].isin([previous, quarter])].pivot_table(
        index="facility_id", columns="quarter", values=column, aggfunc="sum"
    )
    sums = sums.reindex(columns=[previous, quarter])
    # A facility missing from one quarter has no change to show: it sorts last, with blanks.
    out = pd.DataFrame({"previous": sums[previous].astype("Int64"), "current": sums[quarter].astype("Int64")})
    out["change"] = out["current"] - out["previous"]
    return out.join(labels[["name", "tier"]]).sort_values("change").reset_index()


# ------------------------------------------------------------ the dashboard's rows

# The counts the dashboard adds up. Rates aren't here on purpose: see facility_months.
MONTH_COUNTS = [
    "total_deliveries",
    "live_births",
    "newborn_deaths",
    "stillbirths",
    *CAUSES,
    "preterm_births_28_32w",
    "preterm_births_32_37w",
    "apgar_less_7_at_5min",
    "birth_weight_less_2500g",
]


def facility_months(c: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    """The usable rows, one per facility and month, with where each facility sits.

    The Superset dashboard filters and adds up these rows, so its numbers are the
    bulletin's numbers: the same rows, after the same rules, never a second copy of
    the logic. I keep counts and not rates, because the rate for a slice (one
    district, say) has to come from that slice's own counts. Averaging the
    facilities' rates would weigh a clinic with 20 births the same as a hospital
    with 2,000.

    The name is the one filed, with the tier beside it, as in the bulletin."""
    rows = c.reset_index(drop=True)
    place = labels.reindex(rows["facility_id"]).reset_index(drop=True)
    out = pd.DataFrame(
        {
            "facility_id": rows["facility_id"].astype(str),
            "name": place["name"],
            "tier": place["tier"],
            "district": place["district"],
            "province": place["province"],
            # A real date, so Superset can draw the months as a time axis.
            "month": pd.PeriodIndex(rows["reporting_month"], freq="M").to_timestamp(),
            "quarter": rows["quarter"].astype(str),
            # The bulletin reports only a quarter with all three months usable, and
            # the dashboard offers only those quarters too: a quarter with a month
            # held back would show as a fall in deliveries that never happened.
            "full_quarter": rows["quarter"].astype(str).isin(complete_quarters(c)),
        }
    )
    for column in MONTH_COUNTS:
        out[column] = rows[column].astype("Int64")
    return out.sort_values(["month", "facility_id"], ignore_index=True)
