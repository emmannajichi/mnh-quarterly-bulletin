"""This module computes the bulletin's metrics. Each metric has one function, which gives its
definition and its caveat.

I compute every metric on the rows prepare.py lets through: the clean months (every facility
has exactly one row; April to November 2024 in the sample), minus any row a hard check held back.
So the doubled January and March rows can't leak in.

The bulletin's quarter is the latest complete one, compared with the quarter before (in the sample,
July to September 2024 against April to June: the only two quarters with all three months, each
once). A quarter with a month missing appears only as rates: one for each month, and one for the
months it has, which the note beside the chart names. It never appears as a total, because a total
over fewer months looks like a fall that never happened. The one exception is
output/tables/month_readings.csv, which gives every quarter's total and names the months in it.

Why intervals: a facility records a handful of newborn deaths a month, so a rate moves a lot by
chance. The death and stillbirth rates carry a 95% interval, and so do their changes. The change
in deliveries is judged against how much facilities usually move, and the top-10 table marks
places that chance alone could swap.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from . import reference as ref
from .parse import Data, months_covered
from .prepare import levels_of, ordered_levels

# These are the standard normal values for two-sided limits of 95% and 99.8%. The funnel charts use the first as
# their alert line and the second as their action line.
Z95 = 1.959964
Z998 = 3.090232

# A distance that is pure chance, squared and divided by its variance, follows a chi-squared curve with one degree of
# freedom. This is the middle value of that curve, and delivery_spread measures the facilities against it.
CHANCE_MIDDLE = 0.4549

# Assumption: a funnel needs at least three facilities to show anything. The sample's two referral hospitals get none.
MIN_FUNNEL = 3

# The bulletin counts the facilities that score below this. Assumption: 70% is my own line, because nobody
# supplied a target.
LOW_SCORE = 70

CAUSES = {
    "death_birth_asphyxia": "Birth asphyxia",
    "death_prematurity": "Prematurity",
    "death_sepsis": "Sepsis",
    "death_congenital": "Congenital conditions",
    "death_other": "Other causes",
}


# These functions compute the rates, their intervals and the margins of chance.


def byar_interval(count: int, z: float = Z95) -> tuple[float, float]:
    """Return the 95% interval for a Poisson count, by Byar's approximation. Assumption: newborn
    deaths and stillbirths vary by chance the way Poisson counts do. Deliveries don't, so I never
    use this for them (delivery_spread). I use Byar rather
    than the exact (chi-squared) interval so the code needs no statistics library. From 5 events up
    it lands within 1% of the exact interval (tests/test_metrics.py tries every count to 400), and
    the counts in the bulletin run in the hundreds. Below 5 its lower limit comes out too low: for a
    single event, about half of what it should be. The interval is then wider than it needs to be,
    which is the safe way to be wrong for the small slices the dashboard can show.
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
    """This is a rate: events per `per` units of base, with its 95% interval."""

    events: int
    base: int
    per: int
    value: float
    low: float
    high: float


def rate(events: int, base: int, per: int = 1000) -> Rate:
    """Compute a rate with Byar's interval on the events. Assumption: only the events vary by chance, so the base,
    such as live births, is treated as fixed."""
    if base <= 0:
        raise ValueError("a rate needs a positive base")
    lo, hi = byar_interval(int(events))
    return Rate(int(events), int(base), per, per * events / base, per * lo / base, per * hi / base)


def within_chance(a: float, b: float, spread: float, z: float = Z95) -> bool:
    """Say whether two counts of deliveries differ by less than chance allows.

    If births came purely by chance, two counts would differ by up to about
    z * sqrt(a + b). Facilities move more than that between quarters, so I
    widen the limit by the spread they show in the same file (see
    delivery_spread). In the sample it is about 6.5, so two facilities
    around 900 deliveries can be 200 apart and still swap places by chance.
    """
    return abs(a - b) < z * math.sqrt(spread * (a + b))


# These functions choose the quarter that the bulletin reports.


def complete_quarters(c: pd.DataFrame) -> list[str]:
    """List the quarters whose three months are all in the usable rows, oldest first. Assumption: quarters follow
    the calendar, as DHIS2's do, so Q3 is July to September even though Rwanda's budget year starts in July."""
    months = c.groupby("quarter")["reporting_month"].nunique()
    return sorted(str(q) for q, n in months.items() if n == 3)


def latest_complete_quarter(c: pd.DataFrame) -> tuple[str, str]:
    """Return the bulletin's quarter and the one before it, both complete.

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
    """Write each facility's name as filed, with the tier beside it.

    Assumption: where a name and a tier disagree, the tier is right. The tier lines up with
    everything else (delivery volume, NICU and CPAP equipment), while the names follow a
    template. The Ministry's facility list would settle it."""
    f = data.typed["facilities"].set_index("facility_id")
    return pd.DataFrame(
        {
            "name": f["facility_name"].astype(str),
            "tier": levels_of(data),
            "district": f["district"].astype(str),
            "province": f["province"].astype(str),
        }
    )


# Each function from here on computes one of the bulletin's figures from the usable rows.


def by_facility(c: pd.DataFrame, quarter: str, previous: str, column: str = "total_deliveries") -> pd.DataFrame:
    """Add up one column for each facility, in the quarter and the one before."""
    two = c[c["quarter"].isin([previous, quarter])]
    sums = two.pivot_table(index="facility_id", columns="quarter", values=column, aggfunc="sum")
    return sums.reindex(columns=[previous, quarter])


def delivery_spread(c: pd.DataFrame, quarter: str, previous: str) -> float:
    """Measure how much more facilities' deliveries move between the two quarters than pure chance.

    I start from the typical facility: the share of its two quarters' births that came in the later
    one. If births came purely by chance, every facility would sit near that share, and I know how
    near. So I square each facility's distance from it and divide by the variance that chance gives.
    Chance alone would put the middle one of these values at 0.455, and the spread says how many
    times larger it is. In the sample it is about 6.5. My first version left the spread out, and it
    called a fall of 1,367 deliveries clear when facilities' usual ups and downs could produce one
    of 1,666.

    Two choices keep the answer honest. I measure from the typical facility, so a rise that every
    facility shares counts as a rise and not as noise. And I take the middle value and not the mean,
    because a mean lets one facility hide itself: if the second-busiest hospital in the sample
    recorded nothing for a quarter, the mean would treble the spread, and the page would call a
    national fall of 4.6% normal.

    I never let it fall below 1, because births do come partly by chance. Assumption: how far
    facilities moved between these two quarters is how far they usually move. Two years of data
    would show it better, and would show the seasons."""
    both = by_facility(c, quarter, previous).dropna()
    births = both.sum(axis=1)
    both, births = both[births > 0], births[births > 0]
    if both.empty:
        return 1.0
    typical = min(max(float((both[quarter] / births).median()), 0.01), 0.99)
    by_chance = births * typical * (1 - typical)
    distance = (both[quarter] - births * typical) ** 2 / by_chance
    return max(1.0, float(distance.median()) / CHANCE_MIDDLE)


def deliveries_change(c: pd.DataFrame, quarter: str, previous: str) -> dict:
    """Compare all deliveries in the two quarters, and say whether the change is within chance."""
    now, before = (int(c.loc[c["quarter"] == q, "total_deliveries"].sum()) for q in (quarter, previous))
    spread = delivery_spread(c, quarter, previous)
    return {
        "previous": before,
        "current": now,
        "change": now - before,
        "spread": round(spread, 2),
        "limit": round(Z95 * math.sqrt(spread * (now + before))),
        "within chance": now == before or within_chance(now, before, spread),
    }


def deliveries(c: pd.DataFrame, quarter: str, previous: str) -> pd.DataFrame:
    """Count deliveries by tier and in total, for the quarter and the one before.

    Assumption: births have no strong season in one year's data. The next bulletin with a second
    year behind it should also show the same quarter a year before."""
    two = c[c["quarter"].isin([previous, quarter])]
    by_tier = two.pivot_table(
        index="tier_level", columns="quarter", values="total_deliveries", aggfunc="sum", observed=True
    )
    # I list only the levels that have facilities. One with no readable level gets a line of its own at the end,
    # so the lines always add up to the total.
    present = [t for t in (*ref.TIER_ORDER, ref.UNKNOWN_LEVEL) if t in by_tier.index]
    by_tier = by_tier.reindex(present).fillna(0)
    by_tier.loc["All tiers"] = by_tier.sum()
    out = by_tier[[previous, quarter]].astype(int)
    out["change"] = out[quarter] - out[previous]
    out["change %"] = (100 * out["change"] / out[previous]).round(1)
    return out.reset_index(names="tier")


def top_ten(
    c: pd.DataFrame, labels: pd.DataFrame, quarter: str, previous: str, spread: float, n: int = 10
) -> pd.DataFrame:
    """Rank the top facilities by deliveries in the quarter, with last quarter's rank beside each.

    Places too close to call are marked. I go down the list and keep adding the next place to a
    group while it is within chance of the group's first, so the first and last of a group really
    are close, and not only each neighbour. A group can run past the end of the list, and then it is
    luck which of its facilities made it in (just_below).

    Assumption: deliveries are a fair stand-in for the bulletin's "patient volume". No file holds
    outpatient visits or admissions, and deliveries are the core service of the care this bulletin
    covers."""
    sums = by_facility(c, quarter, previous)
    ranks = sums.rank(ascending=False, method="min")
    ordered = sums[quarter].dropna().sort_values(ascending=False)
    top = ordered.head(n)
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
    counts = [float(v) for v in ordered.head(n + 1)]
    ties, first = [], 0
    for i in range(len(top)):
        tied = i + 1 < len(counts) and within_chance(counts[first], counts[i + 1], spread)
        ties.append(tied)
        first = first if tied else i + 1
    out["near-tie with next"] = ties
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


def just_below(c: pd.DataFrame, labels: pd.DataFrame, quarter: str, spread: float, top: pd.DataFrame) -> dict | None:
    """Name the first facility below the top ten when chance alone could swap it into the list, and count how many
    more could. They have to be within chance of the first place in the list's last group, as in top_ten."""
    if top.empty or not top["near-tie with next"].iloc[-1]:
        return None
    first = len(top) - 1
    while first > 0 and top["near-tie with next"].iloc[first - 1]:
        first -= 1
    leader = float(top["deliveries"].iloc[first])
    below = c[c["quarter"] == quarter].groupby("facility_id")["total_deliveries"].sum().drop(top["facility_id"])
    below = below.sort_values(ascending=False)
    close = below[[within_chance(leader, float(v), spread) for v in below]]
    fid = str(close.index[0])
    return {
        "facility_id": fid,
        "name": str(labels.loc[fid, "name"]),
        "deliveries": int(close.iloc[0]),
        "how many": len(close),
    }


def newborn_rates(c: pd.DataFrame, quarter: str) -> pd.DataFrame:
    """Compute newborn deaths per 1,000 live births and stillbirths per 1,000 births, by tier, with
    intervals.

    These are rates as facilities recorded them, not the national newborn
    mortality rate a household survey measures, so they never sit beside the
    survey's figure. Tiers differ by case mix (referral hospitals take the
    newborns who need the most care), so a tier is compared with itself over time, and a
    facility with its own tier. Assumption: a quarter's newborn deaths belong to that quarter's
    births in the same facility. The files can't show a newborn who was moved, or who was born in
    one quarter and died in the next."""
    q = c[c["quarter"] == quarter]
    rows = []
    for tier, g in list(q.groupby("tier_level", observed=True)) + [("All tiers", q)]:
        if g["live_births"].sum() == 0:
            # Without births there is no rate to give, so the level is left out of this table.
            continue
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
    return pd.DataFrame(rows).sort_values("tier", key=ordered_levels).reset_index(drop=True)


def rate_change(c: pd.DataFrame, events: str, base: str, quarter: str, previous: str, per: int = 1000) -> dict:
    """Compute the change in a rate between two quarters, with a 95% interval on the difference.
    Assumption: the counts are in the hundreds, as they are here, where the normal approximation is
    fine."""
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


def causes(c: pd.DataFrame, quarter: str) -> pd.DataFrame:
    """Compute each cause's share of newborn deaths in the quarter, for all tiers together. Counts
    sit beside the shares: "other causes" is the largest group in the sample, so every other share
    depends on what lands there."""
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


def at_risk(c: pd.DataFrame, quarter: str) -> pd.DataFrame:
    """Compute low birth weight, early birth and low Apgar score per 100 live births, by tier. These are
    newborn complications, never to be called maternal complications: no file holds maternal
    complications or maternal deaths. I give no interval for these, and the page makes no claim about
    how the levels differ on them. Assumption: the babies counted as born early were born alive, which the
    file doesn't say."""
    q = c[c["quarter"] == quarter].assign(preterm=lambda d: d["preterm_births_28_32w"] + d["preterm_births_32_37w"])
    rows = []
    for tier, g in list(q.groupby("tier_level", observed=True)) + [("All tiers", q)]:
        live = g["live_births"].sum()
        if live == 0:
            continue
        rows.append(
            {
                "tier": tier,
                "low birth weight per 100": round(100 * g["birth_weight_less_2500g"].sum() / live, 1),
                "preterm per 100": round(100 * g["preterm"].sum() / live, 1),
                "Apgar under 7 per 100": round(100 * g["apgar_less_7_at_5min"].sum() / live, 1),
            }
        )
    return pd.DataFrame(rows).sort_values("tier", key=ordered_levels).reset_index(drop=True)


def completeness(data: Data) -> dict:
    """Measure reporting completeness in two ways: (a) the HMIS score as supplied, though nothing
    says which reports or which period it covers; (b) months received of months expected in the
    clinical file. In the sample, (b) is the same for every facility (10 months each), while (a)
    runs from 50% to 99%. A facility with a blank score is left out of (a), and out of the number
    of facilities it is given for."""
    g = data.typed["governance"]["hmis_reporting_completeness"].dropna()
    if g.empty:
        raise ValueError("governance.csv has no completeness score that can be read, and the bulletin shows them.")
    c = data.typed["clinical_neonatal"]
    months = months_covered(data)
    # Nothing says what period the scores cover, but their file holds other dates. One that is later than the monthly
    # reports shows that the file is newer than they are, and a reader should know that.
    dates = data.typed["governance"]["protocol_last_updated"].dropna()
    latest = str(dates.max()) if len(dates) and dates.max() > months[-1] else ""
    received = c.groupby("facility_id")["reporting_month"].nunique()
    return {
        "supplied median %": float(g.median()),
        "supplied lowest %": float(g.min()),
        "supplied highest %": float(g.max()),
        "facilities with a low score": int((g < LOW_SCORE).sum()),
        "facilities": int(g.size),
        "latest date in their file": latest,
        "months expected": len(months),
        "months received (every facility)": sorted(received.unique().tolist()),
    }


def monthly_rates(
    c: pd.DataFrame, events: str = "newborn_deaths", base: str = "live_births", per: int = 1000
) -> pd.DataFrame:
    """Compute the rate month by month over the clean months, with 95% intervals. This is the trend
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
    """Return the lower and upper limits around a proportion p0 for a facility with base n.

    I use the normal approximation to the binomial, p0 +/- z * sqrt(p0 (1 - p0) / n). It holds
    when a facility would expect about 5 events or more, which is n * p0. The sample's smallest
    facility expects about 10 newborn deaths and about 5 stillbirths, so its stillbirth limits are
    the rougher of the two (tests/test_sample.py checks both)."""
    se = np.sqrt(p0 * (1 - p0) / np.asarray(n, dtype=float))
    return np.clip(p0 - z * se, 0, None), p0 + z * se


def facility_funnel(
    c: pd.DataFrame,
    labels: pd.DataFrame,
    quarter: str,
    events: str = "newborn_deaths",
    base: str = "live_births",
    per: int = 1000,
) -> pd.DataFrame:
    """Compare each facility's newborn death rate for the quarter with its own level's pooled rate,
    and say where it falls. I compare like with like, since the levels see different newborns.
    Inside the alert lines (95%) is what chance alone produces; past the action line (99.8%) chance
    is very unlikely, and the first thing to check is the data, then the care. A facility with no
    births has no rate, so it is on neither side of a line."""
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
        [out[base] == 0, z > Z998, z > Z95, z < -Z998, z < -Z95],
        [
            "no births to compare",
            "above the action line",
            "above the alert line",
            "below the action line",
            "below the alert line",
        ],
        default="inside the lines",
    )
    return out.reset_index()


def funnel_levels(funnel: pd.DataFrame) -> list[str]:
    """List the levels with enough facilities for a funnel, lowest level first."""
    sizes = funnel[funnel["position"] != "no births to compare"].groupby("tier").size()
    return [t for t in ref.TIER_ORDER if int(sizes.get(t, 0)) >= MIN_FUNNEL]


def dispersion(funnel: pd.DataFrame, levels: list[str] | None = None) -> dict:
    """Measure how widely facilities spread around their level's rate, against what chance alone gives.

    I use Spiegelhalter's dispersion ratio: the mean of the facilities' squared z-scores. Near 1,
    chance explains the spread. Real routine data usually sits above 1, because facilities also
    differ for real reasons. Then the funnel's lines are too narrow, and this prototype doesn't
    widen them yet. It says so on the page instead of naming anybody (bulletin.finding_funnel). I
    call the lines too narrow when the ratio is further above 1 than chance would put it with this
    many facilities, which is two standard errors, or 2 * sqrt(2 / n). Well below 1, facilities
    differ less than chance allows, which recorded counts rarely do. In this sample it's one more
    sign that the files were made for this exercise. Outside the alert lines, chance alone puts
    about 1 facility in 20."""
    f = funnel if levels is None else funnel[funnel["tier"].isin(levels)]
    f = f[f["position"] != "no births to compare"]
    z = f["z"].astype(float)
    return {
        "facilities": len(f),
        "dispersion": round(float((z**2).mean()), 2),
        "lines too narrow": bool(len(f) and (z**2).mean() > 1 + 2 * math.sqrt(2 / len(f))),
        "outside the alert lines": int((f["position"] != "inside the lines").sum()),
        "expected by chance": round(len(f) * 0.05, 1),
    }


def facility_change(
    c: pd.DataFrame,
    labels: pd.DataFrame,
    quarter: str,
    previous: str,
    column: str = "total_deliveries",
) -> pd.DataFrame:
    """Compute each facility's change between the two quarters, largest fall first. It tells the
    bulletin whether a level's change is broad or comes from one facility."""
    sums = by_facility(c, quarter, previous, column)
    # A facility missing from one quarter has no change to show: it sorts last, with blanks.
    out = pd.DataFrame({"previous": sums[previous].astype("Int64"), "current": sums[quarter].astype("Int64")})
    out["change"] = out["current"] - out["previous"]
    return out.join(labels[["name", "tier"]]).sort_values("change").reset_index()


# These functions prepare the rows that the Superset dashboard adds up.

# These are the counts the dashboard adds up. I leave rates out on purpose, for the reason given in facility_months.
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
    """Return the usable rows, one per facility and month, with where each facility sits.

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
            # I store a real date, so Superset can draw the months as a time axis.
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
