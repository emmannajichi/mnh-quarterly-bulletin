"""This module writes the bulletin: one HTML page from one run.

A cover opens it, as agency reports open: a photo and the title, with no data on it. Then I put the
story first, on one printed page unless a file has a great deal wrong with it: the quarter in two
sentences, a short table of its figures beside the quarter before, the main points, who should
follow up what, and "Before you use these figures". The detail follows, a page or two for each
section, with reporting and the data we don't have last. Every section opens with a sentence that
says what it shows, because a busy reader may read nothing else. A contents box lists the seven
items I was asked to cover and where each one is, including the ones the files can't fill.

What goes in: those items as far as the data goes, plus newborn outcomes, because the clinical file
is about newborns. Only deliveries are ranked. Death rates are shown by level with intervals, and
each facility is placed on a funnel plot against its own level, because ranking facilities by a rate
built on a handful of deaths mostly ranks chance. The bulletin's quarter is the latest complete one,
compared with the quarter before. Later months appear only in the chart of months, as rates.

What stays out: staffing, equipment, oxygen and stock-outs. None of the seven items asks for them,
and most of their columns don't say what period they cover. checks.py still reads them, so their
problems are on the dashboard's second page.

Every number, month and count on the page comes from the run. I typed no data fact into the text,
and each sentence's wording follows its number ("fewer" or "more", "fell" or "no clear change").
tests/test_bulletin.py changes the data and checks that the words change with it. Every value read
from the files is escaped before it goes into the page.

The page is one HTML file with its CSS, charts (SVG), fonts and cover photo inside: no scripts and
nothing to fetch, so it opens on a phone over a weak connection and prints on A4. The fonts and the
photo are most of its weight: about 260 KB of the 340 KB page the sample data makes. Each chart
comes in two sizes, one for phones and one for wider screens and print, and carries a text
description for screen readers. Figures and tables are numbered by section, and each names its
source.
"""

from __future__ import annotations

import html
import math
import re
from collections.abc import Callable, Hashable, Iterable, Sequence
from datetime import datetime
from itertools import count
from typing import Any, NamedTuple

import numpy as np
import pandas as pd

from . import labels
from . import metrics as m
from . import reference as ref
from .parse import months_covered
from .pipeline import Run
from .prepare import FEW, LEVEL_ONE
from .sources import origin
from .style import CSS, FONT_FACE, around, photo

MINUS = "\u2212"
MONTH = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
LEVELS = {
    "Health Center": "Health centres",
    "District": "District hospitals",
    "Provincial": "Provincial hospitals",
    "Referral": "Referral hospitals",
    ref.UNKNOWN_LEVEL: ref.UNKNOWN_LEVEL,
    "All tiers": "All levels",
}
NUMBER_WORDS = ("No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine")
ORDINALS = ("first", "second", "third", "fourth")
# These are the reasons a month can't be used, as month_coverage names them.
WITHHELD = ("doubled", "missing", "partial", "held")

# These are the things the exports can't give. I name each gap on the page, with what it needs and
# who holds it, rather than leave it out quietly: a reader who expects it will look for
# it.
GAPS = (
    (
        "gap-anc",
        "Antenatal care visits",
        "They need visits by facility and month, from DHIS2's antenatal care data.",
        "Ask the Ministry's HMIS unit.",
    ),
    (
        "gap-complications",
        "Maternal complications",
        "They need the maternal section of each facility's monthly report.",
        "Ask the HMIS unit or the maternal health programme.",
    ),
    (
        "gap-timeliness",
        "Report timeliness",
        "It needs the date each monthly report reached DHIS2, which DHIS2 may already record.",
        "Ask the HMIS unit.",
    ),
)

# Charts are drawn at the width of the column they print in, in CSS pixels (96 to the inch), so
# on paper their labels come out at the size they were drawn: 438 is the 116 mm main column and
# 658 both columns, 174 mm. Phones get a second drawing, 340 pixels wide. A funnel panel is a
# third of both columns, less the gaps between panels.
MAIN_W, PHONE_W, PANEL_W = 438, 340, 206

# These name the cover photo and the outline of the woman in it, and hold the credit. The licence (CC
# BY-SA 3.0) requires the credit, and says to mark changes, so the credit lists mine. The <wbr> tags
# let the long addresses break in a narrow column.
COVER_PHOTO, COVER_OUTLINE = "cover-karongi.jpg", "cover-outline.json"
# The photographer's title is "Woman with Baby", so the description says what the photo shows and
# no more: I don't know that she is the mother.
COVER_ALT = "A woman carries a baby on her back in Karongi, Western Rwanda."
PHOTO_CREDIT = (
    '"Woman with Baby - Karongi-Kibuye - Western Rwanda" by Adam Jones, Ph.D., from Wikimedia '
    "Commons (commons.wikimedia.org/<wbr>wiki/<wbr>File:Woman_with_Baby_-_<wbr>Karongi-Kibuye_-_<wbr>"
    "Western_Rwanda.jpg), cropped, toned blue and with the street darkened. Licence: CC BY-SA 3.0 "
    "(creativecommons.org/<wbr>licenses/<wbr>by-sa/<wbr>3.0). "
    "The people in it have no connection with these figures."
)

# These are the seven items I was asked to cover, in the order this issue prints them, with the section each is in.
CONTENTS = (
    ("top10", "Top 10 facilities by patient volume", "ranked by deliveries", 2),
    ("deliveries-by-level", "Deliveries", "", 2),
    ("trend", "Trend against previous quarters", "", 3),
    ("at-risk", "Complications", "newborns only", 3),
    ("completeness", "Reporting completeness", "", 4),
    ("gap-timeliness", "Timeliness", "not in this data", 4),
    ("gap-anc", "Antenatal care visits", "not in this data", 4),
)

# This is the one finding that asks for a check instead of a conclusion, so it also becomes something to follow up.
GAP_TITLE = "The gap between levels needs checking"


# These helpers turn a figure into the words and the format a reader sees.


# I turn tables into plain rows before I write them, because a sentence reads one row at a time.
Row = dict[Hashable, Any]


def as_float(x: Any) -> float:
    """Read a cell as a number. pandas can't promise what type a cell has, so mypy needs telling."""
    return float(x)


def esc(s: object) -> str:
    """Make any value safe to put in the page, so a name with a < or an & in it can't break the HTML."""
    return html.escape(str(s), quote=True)


def curly(page: str) -> str:
    """Put printed quotation marks and apostrophes in the words of a page, and leave its tags alone.

    The code keeps the straight ones, because they are easier to type and to test."""

    def words(text: str) -> str:
        text = re.sub(r"(^|[\s(])(?:&quot;|\")", "\\1\u201c", text)
        return re.sub(r"&quot;|\"", "\u201d", re.sub(r"&#x27;|'", "\u2019", text))

    return "".join(part if part.startswith("<") else words(part) for part in re.split(r"(<[^>]*>)", page))


def num(x: Any) -> str:
    """Write a whole number with commas for thousands and a real minus sign."""
    return f"{round(float(x)):,}".replace("-", MINUS)


def signed(x: Any) -> str:
    """Write a change with its sign, so nobody has to guess the direction."""
    n = round(float(x))
    return f"{n:+,}".replace("-", MINUS) if n else "0"


def dec(x: Any, d: int = 1) -> str:
    """Write a number with one decimal. I show one decimal everywhere, so two figures that match look the same."""
    return f"{float(x):.{d}f}".replace("-", MINUS)


def pct_change(change: Any, before: Any) -> float:
    """Return a change as a percentage of what it changed from, worked out from the counts.

    The sentences and the tables both call this and both show one decimal, so a reader who
    checks a sentence against its table finds the same number. Rounding a percentage that was
    already rounded can move it a point."""
    return 100 * float(change) / float(before) if float(before) else 0.0


def signed_pct(p: float) -> str:
    """Write a change in percent with its sign, as '+2.4' or '−2.4'. One too small to show is '0.0', never '−0.0'."""
    r = round(p, 1)
    return "0.0" if r == 0 else ("+" if r > 0 else "") + dec(r)


def as_supplied(x: Any) -> str:
    """Quote a score as the data supplied it. The completeness scores come as whole percentages, so
    a ".0" after them would claim a precision the source doesn't have; only a median that falls
    between two scores gets its decimal."""
    v = float(x)
    return dec(v, 0) if v.is_integer() else dec(v)


def words_list(items: Sequence[str]) -> str:
    """Join the items as a sentence would: 'a, b and c'."""
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def clauses(parts: Sequence[str]) -> str:
    """Join the clauses into one sentence: 'a, and b'."""
    parts = list(parts)
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + ", and " + parts[-1]


def sentence(text: str) -> str:
    """Start with a capital letter and end with a full stop."""
    return text[:1].upper() + text[1:] + "." if text else ""


def times(a: float, b: float) -> str:
    """Say how many times b fits in a, in words a reader would use."""
    ratio = a / b
    words = {2: "twice", 3: "three times", 4: "four times", 5: "five times"}
    k = round(ratio)
    if k in words and abs(ratio - k) <= 0.25:
        return f"about {words[k]}"
    return f"{ratio:.1f} times"


def times_spread(phi: float) -> str:
    """The dispersion ratio compares variances; readers think in spread, so I take its square root."""
    r = phi**0.5
    return "half" if 0.4 <= r < 0.6 else "a third" if 0.28 <= r < 0.4 else f"{r:.1f} times"


def nice_step(top: float, ticks: int = 4) -> int:
    """Choose a round axis step (1, 2 or 5 times a power of ten) that gives about `ticks` steps up to `top`."""
    raw = max(float(top), 1.0) / ticks
    mag = 10 ** math.floor(math.log10(raw))
    for f in (1, 2, 5, 10):
        if raw <= f * mag:
            return max(1, int(f * mag))
    return max(1, int(10 * mag))  # pragma: no cover - the loop always returns


def ceil_to(v: float, step: int) -> int:
    """Round up to the next step, so an axis ends on one of its own ticks."""
    return max(step, int(math.ceil(float(v) / step) * step))


# These helpers work with quarters and months: their parts, their names, and what the file holds for each.


def quarter_parts(q: str) -> tuple[int, int]:
    """Split '2024 Q3' into the year and the quarter."""
    return int(q[:4]), int(q[-1])


def quarter_periods(q: str) -> list[pd.Period]:
    """List the three months of a quarter."""
    year, k = quarter_parts(q)
    return [pd.Period(year=year, month=n, freq="M") for n in (3 * k - 2, 3 * k - 1, 3 * k)]


def span(q: str, year: bool = True) -> str:
    """Name a quarter by its months: 'July to September 2024' for '2024 Q3'."""
    y, k = quarter_parts(q)
    text = f"{MONTH[3 * k - 3]} to {MONTH[3 * k - 1]}"
    return f"{text} {y}" if year else text


def short(q: str) -> str:
    """Write a quarter the short way, for the browser's tab: 'Q3 2024'."""
    y, k = quarter_parts(q)
    return f"Q{k} {y}"


def month_name(p: pd.Period, year: bool = False) -> str:
    """Name a month, with its year when the reader needs it."""
    return f"{MONTH[p.month - 1]} {p.year}" if year else MONTH[p.month - 1]


def month_list(periods: Sequence[pd.Period]) -> str:
    """Name the months in a sentence, such as 'January and March', with years only when they span more than one."""
    years = len({p.year for p in periods}) > 1
    return words_list([month_name(p, years) for p in sorted(periods)])


def month_runs(periods: Sequence[pd.Period]) -> str:
    """Name the months as runs, such as 'April to November 2024', and join the runs with 'and' where there are
    gaps."""
    ps = sorted(periods)
    runs: list[list[pd.Period]] = []
    for p in ps:
        if runs and p.ordinal == runs[-1][-1].ordinal + 1:
            runs[-1].append(p)
        else:
            runs.append([p])
    one_year = len({p.year for p in ps}) == 1
    parts = []
    for run in runs:
        a, b = (month_name(run[0], not one_year), month_name(run[-1], not one_year))
        parts.append(a if len(run) == 1 else f"{a} and {b}" if len(run) == 2 else f"{a} to {b}")
    text = words_list(parts)
    return f"{text} {ps[0].year}" if one_year and ps else text


def made_on(started: str) -> str:
    """Write the date of the run in words, for the page's last lines."""
    if not started:
        return "date not recorded"
    t = datetime.fromisoformat(started)
    return f"{t.day} {MONTH[t.month - 1]} {t.year}"


def month_coverage(r: Run) -> pd.DataFrame:
    """List every month of the clinical file's span, and say what the bulletin could use of it.

    A month is "used" when its rows are among the usable ones (see prepare.usable_clinical). It is "doubled" when
    some facility has more than one row for it, "missing" when it has no rows at all, and "partial" when some
    facilities have no row. It is "held" when every facility has one row and another hard check kept the month out.
    """
    c = r.data.typed["clinical_neonatal"]
    total = int(r.facts["facilities"])
    usable = set(r.facts["usable months"])
    by_month = c.groupby("reporting_month", observed=True)
    rows = {str(k): int(v) for k, v in by_month.size().items()}
    # An ID that isn't in the facility list doesn't count as a facility that reported.
    listed = set(r.data.typed["facilities"]["facility_id"])
    reporting = {str(k): len(listed & set(ids)) for k, ids in by_month["facility_id"]}
    per = c.groupby(["reporting_month", "facility_id"], observed=True).size().groupby(level=0)
    repeated = {str(k): int(v) for k, v in per.apply(lambda s: (s > 1).sum()).items()}
    most = {str(k): int(v) for k, v in per.max().items()}
    out = []
    for month in months_covered(r.data):
        key = str(month)
        n, facilities, twice = rows.get(key, 0), reporting.get(key, 0), repeated.get(key, 0)
        if key in usable:
            state = "used"
        elif n == 0:
            state = "missing"
        elif twice:
            state = "doubled"
        elif facilities < total:
            state = "partial"
        else:
            state = "held"
        out.append(
            {
                "month": month,
                "rows": n,
                "facilities": facilities,
                "repeated": twice,
                "most": most.get(key, 0),
                "state": state,
            }
        )
    return pd.DataFrame(out, columns=["month", "rows", "facilities", "repeated", "most", "state"])


def left_out(cov: pd.DataFrame, total: int) -> str:
    """Say why the months the bulletin can't use are left out, as clauses. The answer is '' when there are none."""
    parts = []
    doubled = cov[cov["state"] == "doubled"]
    if len(doubled):
        whose = "every facility's" if (doubled["repeated"] == total).all() else "some facilities'"
        how = "twice" if int(doubled["most"].max()) == 2 else "more than once"
        parts.append(f"{whose} {month_list(list(doubled['month']))} reports appear {how}")
    missing = cov[cov["state"] == "missing"]
    if len(missing):
        parts.append(f"{month_list(list(missing['month']))} {'is' if len(missing) == 1 else 'are'} missing")
    partial = cov[cov["state"] == "partial"]
    if len(partial):
        parts.append(f"not every facility reported in {month_list(list(partial['month']))}")
    held = cov[cov["state"] == "held"]
    if len(held):
        parts.append(f"{month_list(list(held['month']))} failed other checks")
    return clauses(parts)


def rates_apart(e1: float, b1: float, e2: float, b2: float) -> bool:
    """Say whether two rates differ by more than chance alone would explain, at 95%. Assumption: the counts are
    large enough for the normal approximation, as they are for whole levels over a quarter."""
    se = math.sqrt(e1 / b1**2 + e2 / b2**2)
    return se > 0 and abs(e1 / b1 - e2 / b2) > m.Z95 * se


# These helpers draw the pieces that every chart is made of. I write the charts as SVG myself, so the page needs
# no scripts and no chart library.


def lin(d0: float, d1: float, r0: float, r1: float) -> Callable[[float], float]:
    """Return a function that turns a value between d0 and d1 into a place on the drawing between r0 and r1."""
    k = (r1 - r0) / (d1 - d0)
    return lambda v: r0 + (v - d0) * k


def ln(x1: float, y1: float, x2: float, y2: float, cls: str) -> str:
    """Draw a line. The class says what it means, and style.py says how it looks."""
    return f'<line class="{cls}" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/>'


def tx(x: float, y: float, s: object, cls: str, anchor: str = "start") -> str:
    """Write a word or a number on a chart."""
    return f'<text class="{cls}" x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}">{esc(s)}</text>'


def points(xs: Iterable[float], ys: Iterable[float]) -> str:
    """Join two lists of coordinates into the points of an SVG line."""
    return " ".join(f"{a:.1f},{b:.1f}" for a, b in zip(xs, ys, strict=True))


def key(kind: str) -> str:
    """Draw a small legend sample with the same classes as the chart."""
    shapes = {
        "dot": '<circle class="dot" cx="9" cy="7" r="5"/>',
        "prev": '<circle class="prev" cx="9" cy="7" r="4.5"/>',
        "interval": '<line class="whisker" x1="1" y1="7" x2="25" y2="7"/>'
        '<line class="whisker" x1="1" y1="2" x2="1" y2="12"/>'
        '<line class="whisker" x1="25" y1="2" x2="25" y2="12"/><circle class="dot" cx="13" cy="7" r="5"/>',
        "centre": '<line class="centre" x1="0" y1="7" x2="26" y2="7"/>',
        "alert": '<line class="alert" x1="0" y1="7" x2="26" y2="7"/>',
        "action": '<line class="action" x1="0" y1="7" x2="26" y2="7"/>',
        "band": '<rect class="band" x="0" y="1" width="26" height="12"/>'
        '<line class="line" x1="0" y1="7" x2="26" y2="7"/>',
    }
    w = 18 if kind in ("dot", "prev") else 26
    return (
        f'<svg class="chart key" width="{w}" height="14" viewBox="0 0 {w} 14" aria-hidden="true">{shapes[kind]}</svg>'
    )


def legend(items: Sequence[tuple[str, str]]) -> str:
    """Write the key above a chart: a small drawing of each mark, and what it means."""
    return '<ul class="legend">' + "".join(f"<li>{key(k)}{esc(t)}</li>" for k, t in items) + "</ul>"


def gap_box(anchor: str, title: str, needs: str, who: str) -> str:
    """Write one box for an item the files can't fill: what it needs, and who has it."""
    return f'<div class="gap" id="{anchor}"><p class="gap-title">{esc(title)}</p><p>{esc(needs)} {esc(who)}</p></div>'


def caption(label: str, title: str) -> str:
    """Write a table's number and title, as every figure and table carries them."""
    return f'<caption><span class="fn">{esc(label)}</span> <span class="t">{esc(title)}</span></caption>'


def bar_table(label: str, title: str, head: tuple[str, str, str], rows: Sequence[tuple[str, str, float, str]]) -> str:
    """Write a table whose middle column draws each count as a bar, so the reader sees the sizes and can still
    read the numbers."""
    top = max((v for _, _, v, _ in rows), default=0.0) or 1.0
    body = "".join(
        f'<tr><th scope="row">{esc(a)}</th><td class="num">{esc(b)}</td>'
        f'<td class="barcell keep"><span class="bar" style="width:{100 * v / top:.1f}%"></span></td>'
        f'<td class="num">{esc(s)}</td></tr>'
        for a, b, v, s in rows
    )
    return (
        f'<div class="table-wrap"><table class="bars">{caption(label, title)}<thead><tr>'
        f'<th scope="col">{esc(head[0])}</th><th class="num" scope="col">{esc(head[1])}</th>'
        '<th class="barcell keep" scope="col"><span class="visually-hidden">As a bar</span></th>'
        f'<th class="num" scope="col">{esc(head[2])}</th></tr></thead><tbody>{body}</tbody></table></div>'
    )


# From here on the code writes the page. One class holds the run's results, and each method writes one part.


class MainPoint(NamedTuple):
    """This holds one main point: what happened, what to make of it, and a short title over both."""

    head: str
    sure: str
    title: str


class Bulletin:
    """This class turns one run into one HTML page."""

    def __init__(self, r: Run) -> None:
        self.r = r
        self.q, self.prev = r.quarter, r.previous
        self.q_span = span(self.q)
        # The quarter before needs its year only when it's in another year.
        self.prev_span = span(self.prev, quarter_parts(self.prev)[0] != quarter_parts(self.q)[0])
        self.total = int(r.facts["facilities"])
        # A facility with a report held back is out of both quarters, so the figures cover the others.
        self.left_out = list(r.facts["facilities left out of both quarters"])
        self.counted = self.total - len(self.left_out)
        self.origin = origin(r.hashes)
        self.sample = self.origin == "sample"
        self.made = made_on(r.started)
        self.d = r.tables["deliveries"].set_index("tier")
        self.rates = r.tables["newborn_rates"]
        self.rates_prev = r.tables["newborn_rates_previous"]
        self.monthly = r.tables["monthly_deaths"]
        funnel = r.tables["funnel_deaths"]
        self.levels = m.funnel_levels(funnel)
        self.too_few = [t for t in ref.TIER_ORDER if t in set(funnel["tier"]) and t not in self.levels]
        self.funnel = funnel[funnel["tier"].isin(self.levels) & (funnel["position"] != "no births to compare")]
        self.spread = m.dispersion(self.funnel, self.levels) if self.levels else None
        self.repaired = set(r.tables["name_repairs"]["facility_id"].astype(str))
        self.coverage = month_coverage(r)
        self._ids = count(1)

    def facilities_counted(self) -> str:
        """Say how many facilities the figures cover, and out of how many when some are left out."""
        return (
            f"{num(self.total)} facilities"
            if not self.left_out
            else f"{num(self.counted)} of {num(self.total)} facilities"
        )

    def uid(self, prefix: str) -> str:
        """Give each chart part an ID of its own, because screen readers need them and no two may be the same."""
        return f"{prefix}{next(self._ids)}"

    def svg(self, width: int, height: float, title: str, desc: str, parts: Iterable[str], cls: str = "") -> str:
        """Wrap a chart's parts in one drawing, with a title and a description in words for screen readers."""
        # A chart fills its column, but grows to at most 1.4 times the width it was drawn at, so
        # on a wide screen its labels stay a little smaller than the text around it.
        t, d = self.uid("t"), self.uid("d")
        return (
            f'<svg class="chart {cls}" viewBox="0 0 {width} {height:.0f}" width="{width}" height="{height:.0f}" '
            f'style="max-width:{round(width * 1.4)}px" role="img" aria-labelledby="{t} {d}">'
            f'<title id="{t}">{esc(title)}</title><desc id="{d}">{esc(desc)}</desc>{"".join(parts)}</svg>'
        )

    def source(self, what: str) -> str:
        """Write the source line under a figure or table. It says what the figure was computed from,
        and whether that was the sample data."""
        kind = {"sample": " (sample data)", "example": " (made-up example data)"}.get(self.origin, "")
        return f'<p class="src">Source: {esc(what)}{kind}.</p>'

    def proto_line(self) -> str:
        """Write the line that says this is a prototype and what data it was built from. It is on the cover and
        on every printed page, so no single page can be taken for a Ministry publication."""
        built = {"sample": "sample data", "example": "made-up example data"}.get(self.origin, "HMIS exports")
        return f"Prototype built from {built} for a technical exercise. Not a Ministry of Health publication."

    def who(self, fid: object, name: object, tier: object) -> str:
        """Name a facility as a sentence would, and add its level when its name suggests another. This is plain
        text: whoever puts it on the page escapes it, once."""
        if str(fid) in self.repaired:
            return f"{name}, filed as a {LEVEL_ONE.get(str(tier), str(tier)).lower()} ({fid})"
        return f"{name} ({fid})"

    # These methods draw the charts, each in two widths, so the labels stay readable on paper and on a phone.

    def chart_levels(self, width: int, cls: str) -> str:
        """Draw newborn deaths per 1,000 by level: this quarter with its 95% interval, and the one before
        as a ring just under it. On one line the two would hide each other, because most rates barely
        moved."""
        narrow = width < 500
        left, right = (128, 40) if narrow else (170, 56)
        top, row_h, gap, bottom = 4, 38 if width < 400 else 40, 12, 26
        rows = self.rates.to_dict("records")
        prev = {
            str(t): float(v) for t, v in zip(self.rates_prev["tier"], self.rates_prev["deaths per 1,000"], strict=True)
        }
        reach = max([float(r["deaths high"]) for r in rows] + list(prev.values()) + [1.0])
        major = nice_step(reach, 4 if narrow else 8)
        xmax = ceil_to(reach * 1.02, major)
        step = major // 2 if major % 2 == 0 else major
        plot_bottom = top + row_h * len(rows) + gap
        h = plot_bottom + bottom
        x = lin(0, xmax, left, width - right)
        p = []
        for v in range(0, xmax + 1, step):
            p.append(ln(x(v), top, x(v), plot_bottom, "g-major" if v % major == 0 else "g-minor"))
            if v % major == 0:
                p.append(tx(x(v), h - 8, v, "tick", "middle"))
        for i, r in enumerate(rows):
            tier = str(r["tier"])
            last = tier == "All tiers"
            y0 = top + row_h * i + (gap if last else 0)
            cy = y0 + row_h / 2
            p.append(ln(x(0), y0 + row_h, x(xmax), y0 + row_h, "g-minor"))
            if last:
                p.append(ln(0, y0 - gap / 2, width, y0 - gap / 2, "rule-strong"))
            p.append(tx(left - 10, cy + 4.5, LEVELS.get(tier, tier), "lab strong" if last else "lab", "end"))
            lo, hi = x(float(r["deaths low"])), x(float(r["deaths high"]))
            now_y, before_y = cy - 5, cy + 10
            p += [
                ln(lo, now_y, hi, now_y, "whisker"),
                ln(lo, now_y - 5, lo, now_y + 5, "whisker"),
                ln(hi, now_y - 5, hi, now_y + 5, "whisker"),
            ]
            if tier in prev:
                p.append(f'<circle class="prev" cx="{x(prev[tier]):.1f}" cy="{before_y:.1f}" r="4"/>')
            p.append(f'<circle class="dot" cx="{x(float(r["deaths per 1,000"])):.1f}" cy="{now_y:.1f}" r="6"/>')
            p.append(tx(width - 2, cy + 4.5, dec(r["deaths per 1,000"]), "val", "end"))
        desc = "; ".join(
            f"{LEVELS.get(str(r['tier']), str(r['tier']))} {dec(r['deaths per 1,000'])} (95% interval "
            f"{dec(r['deaths low'])} to {dec(r['deaths high'])})"
            + (f", {self.prev_span} {dec(prev[str(r['tier'])])}" if str(r["tier"]) in prev else "")
            for r in rows
        )
        return self.svg(width, h, f"Newborn deaths per 1,000 live births by level, {self.q_span}", desc, p, cls)

    def month_states(self, year: int) -> dict[int, str]:
        """List the state of each month of the bulletin's year: used, one of WITHHELD, 'not yet' when the file ends
        before it, or 'not in the file' when the file begins after it."""
        cov = {(p.year, p.month): str(s) for p, s in zip(self.coverage["month"], self.coverage["state"], strict=True)}
        last = self.coverage["month"].max()
        out = {}
        for n in range(1, 13):
            p = pd.Period(year=year, month=n, freq="M")
            out[n] = cov.get((year, n), "not yet" if p > last else "not in the file")
        return out

    def quarter_rate(self, year: int, k: int) -> tuple[float | None, int]:
        """Return a quarter's newborn death rate from its usable months, and how many months that is."""
        rows = [
            r
            for r in self.monthly.to_dict("records")
            if pd.Period(str(r["month"]), freq="M").year == year
            and (pd.Period(str(r["month"]), freq="M").month - 1) // 3 + 1 == k
        ]
        base = sum(int(r["base"]) for r in rows)
        if not rows or base == 0:
            return None, 0
        return 1000 * sum(int(r["events"]) for r in rows) / base, len(rows)

    def chart_trend(self, width: int, cls: str) -> str:
        """Draw newborn deaths per 1,000, month by month across the bulletin's year. Months the
        bulletin can't use are hatched; months the file doesn't reach yet are dashed boxes.

        The chart shows one calendar year. For a first-quarter bulletin that
        hides the quarter it is compared with, which sits in the year before; I'd move to the
        twelve months ending with the file's last month before the first such bulletin."""
        # The print drawing (438 pixels) still has room for three-letter months; the phone one doesn't.
        narrow = width < 400
        left, right, top, bottom = (30, 6, 22, 42) if narrow else (36, 10, 24, 44)
        h = 216 if narrow else 280
        pb = h - bottom
        slot = (width - left - right) / 12
        year, k = quarter_parts(self.q)
        states = self.month_states(year)

        def xc(i: int) -> float:
            return left + slot * (i + 0.5)

        rows = [r for r in self.monthly.to_dict("records") if pd.Period(str(r["month"]), freq="M").year == year]
        reach = max([float(r["high"]) for r in rows] + [1.0])
        major = nice_step(reach, 3)
        ymax = ceil_to(reach * 1.02, major)
        step = major // 2 if major % 2 == 0 else major
        y = lin(0, ymax, pb, top)
        hatch, clip = self.uid("h"), self.uid("c")
        p = [
            f'<defs><pattern id="{hatch}" width="6" height="6" patternUnits="userSpaceOnUse" '
            f'patternTransform="rotate(45)"><line class="hatch-line" x1="0" y1="0" x2="0" y2="6"/></pattern>'
            f'<clipPath id="{clip}"><rect x="{left}" y="{top}" width="{width - left - right}" '
            f'height="{pb - top}"/></clipPath></defs>',
            f'<rect class="this-q" x="{left + slot * (3 * k - 3):.1f}" y="{top}" width="{slot * 3:.1f}" '
            f'height="{pb - top}"/>',
        ]
        for v in range(0, ymax + 1, step):
            p.append(ln(left, y(v), width - right, y(v), "g-major" if v % major == 0 else "g-minor"))
            if v % major == 0:
                p.append(tx(left - 6, y(v) + 4, v, "tick", "end"))
        for i in range(13):
            p.append(ln(left + slot * i, top, left + slot * i, pb, "g-major" if i % 3 == 0 else "g-minor"))
        for n in range(1, 13):
            x0 = left + slot * (n - 1)
            if states[n] in WITHHELD:
                p.append(f'<rect x="{x0:.1f}" y="{top}" width="{slot:.1f}" height="{pb - top}" fill="url(#{hatch})"/>')
            elif states[n] != "used":
                p.append(
                    f'<rect class="missing" x="{x0 + 3:.1f}" y="{top + 3}" width="{slot - 6:.1f}" '
                    f'height="{pb - top - 6}"/>'
                )
        # A run of months this wide has room for its own label, so it needs no key. The label sits on a patch of
        # paper colour to stay readable.
        label_y = top + (pb - top) * 0.4
        kinds = {s for s in states.values() if s in WITHHELD}
        why = (
            "doubled or missing" if kinds >= {"doubled", "missing"} else "reported twice" if "doubled" in kinds else ""
        )
        for first, length, state in self.runs(states):
            centre = left + slot * (first - 1 + length / 2)
            if state in WITHHELD and length >= (3 if narrow else 2):
                two = bool(why) and not narrow and length >= 3
                p.append(
                    f'<rect class="label-bg" x="{left + slot * (first - 1) + 5:.1f}" y="{label_y - 13:.1f}" '
                    f'width="{slot * length - 10:.1f}" height="{34 if two else 18}"/>'
                )
                p.append(tx(centre, label_y, "Not counted", "lab-small", "middle"))
                if two:
                    p.append(tx(centre, label_y + 15, why, "lab-small", "middle"))
            elif state == "not yet" and not narrow:
                # One month is too narrow for "Not yet" on a line, so it takes two.
                if slot * length >= 44:
                    p.append(tx(centre, label_y, "Not yet", "lab-small", "middle"))
                else:
                    p.append(tx(centre, label_y, "Not", "lab-small", "middle"))
                    p.append(tx(centre, label_y + 14, "yet", "lab-small", "middle"))
        p.append(tx(left + slot * (3 * k - 1.5), top - 8, "This bulletin", "lab-small strong", "middle"))
        segments: list[list[Row]] = []
        for r in rows:
            month = pd.Period(str(r["month"]), freq="M")
            if segments and month.ordinal == pd.Period(str(segments[-1][-1]["month"]), freq="M").ordinal + 1:
                segments[-1].append(r)
            else:
                segments.append([r])
        for seg in segments:
            xs = [xc(pd.Period(str(r["month"]), freq="M").month - 1) for r in seg]
            mid = [y(float(r["rate"])) for r in seg]
            band = points(xs + xs[::-1], [y(float(r["high"])) for r in seg] + [y(float(r["low"])) for r in seg][::-1])
            p.append(
                f'<g clip-path="url(#{clip})"><polygon class="band" points="{band}"/>'
                f'<polyline class="line" points="{points(xs, mid)}"/></g>'
            )
            p += [f'<circle class="dot" cx="{a:.1f}" cy="{b:.1f}" r="3.5"/>' for a, b in zip(xs, mid, strict=True)]
        for i, name in enumerate(MONTH):
            p.append(tx(xc(i), pb + 15, name[0] if narrow else name[:3], "tick", "middle"))
        for kk in range(1, 5):
            rate, _ = self.quarter_rate(year, kk)
            label = f"Q{kk}" if rate is None else f"Q{kk} {dec(rate)}"
            p.append(tx(left + slot * (3 * kk - 1.5), pb + 33, label, "lab-q", "middle"))
        desc = (
            f"Newborn deaths per 1,000 live births by month, {year}. "
            + self.trend_caption(year)
            + " "
            + "; ".join(f"{month_name(pd.Period(str(r['month']), freq='M'))} {dec(r['rate'])}" for r in rows)
            + "."
        )
        return self.svg(width, h, f"Newborn deaths per 1,000 live births by month, {year}", desc, p, cls)

    @staticmethod
    def runs(states: dict[int, str]) -> list[tuple[int, int, str]]:
        """Group the months into runs with the same kind of state. Each run is (first month, length,
        state). WITHHELD states count as one kind, so a doubled month next to a missing one makes
        one run."""

        def kind(s: str) -> str:
            return "withheld" if s in WITHHELD else s

        out: list[tuple[int, int, str]] = []
        for n in range(1, 13):
            if out and kind(out[-1][2]) == kind(states[n]) and out[-1][0] + out[-1][1] == n:
                first, length, state = out[-1]
                out[-1] = (first, length + 1, state)
            else:
                out.append((n, 1, states[n]))
        return out

    def trend_caption(self, year: int) -> str:
        """Say what the trend chart leaves out and why, from the run."""
        states = self.month_states(year)
        parts = []
        withheld = [pd.Period(year=year, month=n, freq="M") for n in range(1, 13) if states[n] in WITHHELD]
        if withheld:
            in_year = self.coverage[self.coverage["month"].map(lambda p: p.year == year)]
            parts.append(
                f"{month_runs(withheld).removesuffix(f' {year}')} can't be counted: {left_out(in_year, self.total)}."
            )
        later = [pd.Period(year=year, month=n, freq="M") for n in range(1, 13) if states[n] == "not yet"]
        if later:
            parts.append(f"{month_list(later)} {'isn' if len(later) == 1 else 'aren'}'t in the data yet.")
        parts.append("The figures under the months are each quarter's rate.")
        for kk in range(1, 5):
            rate, months = self.quarter_rate(year, kk)
            if rate is not None and months < 3:
                have = [
                    pd.Period(year=year, month=n, freq="M")
                    for n in range(3 * kk - 2, 3 * kk + 1)
                    if states[n] == "used"
                ]
                verb = "stands" if len(have) == 1 else "stand"
                unfinished = any(states[n] == "not yet" for n in range(3 * kk - 2, 3 * kk + 1))
                alone = "" if unfinished or len(have) > 1 else " alone"
                tail = " so far" if unfinished else ""
                parts.append(f"{month_list(have)}{alone} {verb} in for the {ORDINALS[kk - 1]} quarter{tail}.")
        return " ".join(sentence(s.removesuffix(".")) if s[:1].islower() else s for s in parts)

    def funnel_x(self, d: pd.DataFrame) -> tuple[int, int, int, int]:
        """Choose where a panel's live-births axis starts and ends, and how far apart its ticks are."""
        n_lo, n_hi = float(d["live_births"].min()), float(d["live_births"].max())
        major = nice_step(max(n_hi - n_lo, 1.0), 3)
        minor = major // 2 if major % 2 == 0 else major
        x0 = int(math.floor(n_lo * 0.95 / minor) * minor)
        x1 = max(x0 + minor, int(math.ceil(n_hi * 1.03 / minor) * minor))
        return x0, x1, minor, major

    @staticmethod
    def pooled(d: pd.DataFrame) -> float:
        """Return the level's own rate, worked out from its counts, because the table's 'level rate' is already
        rounded."""
        return float(d["newborn_deaths"].sum()) / float(d["live_births"].sum())

    def funnel_ymax(self) -> int:
        """Find one top for all the panels, so the reader can compare the levels by eye."""
        reach = 1.0
        for t in self.levels:
            d = self.funnel[self.funnel["tier"] == t]
            x0 = max(self.funnel_x(d)[0], 1)
            _, hi = m.funnel_limits(self.pooled(d), x0, m.Z998)
            reach = max(reach, float(hi) * 1000, float(d["rate"].max()))
        return ceil_to(reach, nice_step(reach, 4))

    def chart_funnel(self, tier: str, ymax: int, width: int = PANEL_W, h: int = 236) -> str:
        """Draw each facility of one level: its rate against its live births, with the level's alert
        (95%) and action (99.8%) lines. A panel is a little taller than it is wide, so the lines'
        fan stays easy to see."""
        d = self.funnel[self.funnel["tier"] == tier]
        x0, x1, minor, major = self.funnel_x(d)
        left, right, top, bottom = 34, 8, 8, 30
        pb = h - bottom
        x = lin(x0, x1, left, width - right)
        y = lin(0, ymax, pb, top)
        ymajor = nice_step(ymax, 4)
        ystep = ymajor // 2 if ymajor % 2 == 0 else ymajor
        clip = self.uid("c")
        p = [
            f'<defs><clipPath id="{clip}"><rect x="{left}" y="{top}" width="{width - left - right}" '
            f'height="{pb - top}"/></clipPath></defs>'
        ]
        for v in range(0, ymax + 1, ystep):
            p.append(ln(left, y(v), width - right, y(v), "g-major" if v % ymajor == 0 else "g-minor"))
            if v % ymajor == 0:
                p.append(tx(left - 5, y(v) + 4, v, "tick", "end"))
        for v in range(x0, x1 + 1, minor):
            p.append(ln(x(v), top, x(v), pb, "g-major" if v % major == 0 else "g-minor"))
            if v % major == 0:
                # A label on the right edge would be cut in half, so it ends at its tick instead.
                p.append(tx(x(v), h - 12, num(v), "tick", "end" if x(v) > width - 24 else "middle"))
        p0 = self.pooled(d)
        ns = np.linspace(max(x0, 1), x1, 60)
        curves = []
        for z, cls in [(m.Z95, "alert"), (m.Z998, "action")]:
            for arr in m.funnel_limits(p0, ns, z):
                curves.append(f'<polyline class="{cls}" points="{points(map(x, ns), (y(b * 1000) for b in arr))}"/>')
        p.append(f'<g clip-path="url(#{clip})">{"".join(curves)}</g>')
        p.append(ln(left, y(p0 * 1000), width - right, y(p0 * 1000), "centre"))
        for r in d.sort_values("live_births").to_dict("records"):
            p.append(
                f'<circle class="dot" cx="{x(float(r["live_births"])):.1f}" cy="{y(float(r["rate"])):.1f}" r="4"/>'
            )
        inside = int((d["position"] == "inside the lines").sum())
        desc = (
            f"{len(d)} facilities. Level average {dec(p0 * 1000)} newborn deaths per 1,000 live births. "
            f"{inside} of {len(d)} sit inside the alert lines."
        )
        return self.svg(width, h, f"{LEVELS.get(tier, tier)}: each facility against its level, {self.q_span}", desc, p)

    # These methods write the findings. A rule picks every sentence from the run's own numbers, so nobody has to
    # rewrite the words each quarter.

    def deliveries_change(self) -> tuple[int, int, float]:
        """Return this quarter's deliveries, the quarter before's, and the change in percent.

        Percentages show one decimal in the text and the tables alike, so "2.4% fewer" in a
        sentence matches the table's 2.4% instead of reading as 2%."""
        ch = self.r.facts["deliveries change"]
        return ch["current"], ch["previous"], pct_change(ch["change"], ch["previous"])

    def biggest_mover(self) -> tuple[str, int, float]:
        """Find the level whose deliveries moved most, in percent, in the same direction as the total."""
        now, before, _ = self.deliveries_change()
        levels = self.d.drop(index="All tiers")
        tier = str(levels["change %"].idxmax() if now > before else levels["change %"].idxmin())
        change = round(as_float(levels.loc[tier, "change"]))
        return tier, change, pct_change(change, as_float(levels.loc[tier, self.prev]))

    def finding_deliveries(self) -> MainPoint:
        """Say how many deliveries there were, how that compares, and which level moved most. The title claims a
        rise or a fall only when the change is more than facilities' usual ups and downs."""
        now, before, pct = self.deliveries_change()
        level = "Deliveries held level"
        if now == before:
            return MainPoint(
                f"Facilities recorded <b>{num(now)}</b> deliveries, the same number as in {self.prev_span}.", "", level
            )
        # A change the table would show as 0.0% reads as "about as many", with the counts beside it.
        if round(abs(pct), 1) == 0:
            return MainPoint(
                f"Facilities recorded <b>{num(now)}</b> deliveries, about as many as in {self.prev_span} "
                f"({num(before)}; {signed(now - before)}).",
                "",
                level,
            )
        more = now > before
        head = (
            f"Facilities recorded <b>{num(now)}</b> deliveries, {dec(abs(pct))}% {'more' if more else 'fewer'} "
            f"than in {self.prev_span} ({num(before)})."
        )
        verb = "rose" if more else "fell"
        clear = not self.r.facts["deliveries change"]["within chance"]
        tier, _, level_pct = self.biggest_mover()
        sure = "" if clear else "That is within their usual ups and downs. "
        sure += f"{LEVELS.get(tier, tier)} {verb} most, by {dec(abs(level_pct))}%"
        # A percentage from a handful of facilities swings easily, and the reader should know it's a handful.
        few = int((self.r.tables["facility_change"]["tier"] == tier).sum())
        if few == 1:
            sure += ", but there is only one."
        elif few <= 5:
            sure += f", but there are only {NUMBER_WORDS[few].lower()}."
        else:
            sure += "."
        return MainPoint(
            head, sure, f"Deliveries {verb} by {dec(abs(pct))}%" if clear else "Deliveries: no clear change"
        )

    def main_mover(self, tier: str, level_change: int) -> tuple[Any, float] | None:
        """Find the facility that moved most in the level's own direction, and its share of the level's change."""
        fc = self.r.tables["facility_change"]
        fc = fc[(fc["tier"] == tier) & fc["change"].notna()]
        if fc.empty or level_change == 0:
            return None
        change = fc["change"].astype(float).to_numpy()
        row = fc.iloc[int(change.argmax() if level_change > 0 else change.argmin())]
        return row, float(row["change"]) / level_change

    def one_facility(self, tier: str, level_change: int) -> str:
        """Say whether one facility makes most of a level's change in deliveries."""
        found = self.main_mover(tier, level_change)
        if found is None:
            return ""
        row, share = found
        who = self.who(row["facility_id"], row["name"], row["tier"])
        moved = f"{signed(row['change'])} deliveries"
        if share > 1.1:
            return f" One facility, {who}, moved by more than the whole level: {moved}."
        if share >= 0.9:
            return f" Almost all of that is one facility, {who}: {moved}."
        if share >= 0.5:
            return f" Most of that is one facility, {who}: {moved}."
        return ""

    def rates_moved(self) -> dict[str, str]:
        """List the rates that changed by more than chance alone produces, and which way each one went."""
        both = {"newborn death": self.r.facts["deaths change"], "stillbirth": self.r.facts["stillbirths change"]}
        return {name: "rose" if ch["change"] > 0 else "fell" for name, ch in both.items() if not ch["within chance"]}

    def rates_title(self) -> str:
        """Write the title over the finding about deaths and stillbirths. It says a rate moved only when the
        change is more than chance makes."""
        moved = self.rates_moved()
        if not moved:
            return "Newborn deaths and stillbirths: no clear change"
        if len(set(moved.values())) == 1 and len(moved) == 2:
            return f"The newborn death and stillbirth rates {moved['stillbirth']}"
        return "The " + " and the ".join(f"{name} rate {verb}" for name, verb in moved.items())

    def finding_rates(self) -> MainPoint:
        """Say what the newborn death and stillbirth rates are, and whether either differs from the quarter
        before by more than chance makes."""
        dc, sc = self.r.facts["deaths change"], self.r.facts["stillbirths change"]
        head = (
            f"Facilities recorded <b>{dec(dc['current'])}</b> newborn deaths per 1,000 live births and "
            f"{dec(sc['current'])} stillbirths per 1,000 births."
        )
        if dc["within chance"] and sc["within chance"]:
            return MainPoint(
                head,
                f"Neither differs from {self.prev_span} ({dec(dc['previous'])} and {dec(sc['previous'])}) "
                "by more than chance alone could produce.",
                self.rates_title(),
            )
        parts = []
        for label, ch in (("The newborn death rate", dc), ("The stillbirth rate", sc)):
            if ch["within chance"]:
                parts.append(f"{label} hasn't clearly changed since {self.prev_span} ({dec(ch['previous'])}).")
            else:
                verb = "rose" if ch["change"] > 0 else "fell"
                parts.append(
                    f"{label} {verb} from {dec(ch['previous'])} in {self.prev_span}, "
                    "by more than chance alone produces."
                )
        return MainPoint(head, " ".join(parts), self.rates_title())

    def finding_levels(self) -> MainPoint:
        """Compare the levels with the highest newborn death rates with the rest. The top group is
        the highest level plus every level whose rate is within chance of it, so two levels that
        chance alone could swap are never set against each other."""
        known = self.rates["tier"].isin(ref.TIER_ORDER)
        lv = self.rates[known].sort_values("deaths per 1,000", ascending=False)
        rows: list[Row] = lv.to_dict("records")
        if len(rows) < 2:
            return MainPoint("", "", "")

        def apart(a: Row, b: Row) -> bool:
            return rates_apart(
                float(a["newborn deaths"]), float(a["live births"]), float(b["newborn deaths"]), float(b["live births"])
            )

        top = [rows[0]]
        for r in rows[1:]:
            if apart(rows[0], r):
                break
            top.append(r)
        # The group is set only against levels clearly apart from its lowest member too; any other
        # level is in Figure 3.1.
        rest = [r for r in rows[len(top) :] if apart(top[-1], r)]

        def name(r: Row) -> str:
            return LEVELS.get(str(r["tier"]), str(r["tier"])).lower()

        def rate_of(r: Row) -> float:
            return float(r["deaths per 1,000"])

        if not rest:
            low = rows[-1]
            span_of = (
                f"Newborn death rates by level run from {dec(rate_of(low))} ({name(low)}) to {dec(rate_of(rows[0]))} "
                f"({name(rows[0])})"
            )
            if len(top) == len(rows):
                return MainPoint(
                    f"{span_of}, {'a gap' if len(rows) == 2 else 'gaps'} within what chance alone produces.",
                    "Levels see different mothers and newborns, so compare each facility with its own level.",
                    "Death rates are alike across levels",
                )
            return MainPoint(
                f"{span_of}.",
                "Some levels have too few births to tell their rates apart, so compare each facility with its "
                "own level.",
                "Death rates differ by level",
            )
        floor = min(rate_of(r) for r in top)
        group = words_list([f"{name(r)} ({dec(rate_of(r))})" for r in top])
        # A level with no deaths can't be divided into; it gets a sentence of its own.
        nonzero = [r for r in rest if rate_of(r) > 0]
        parts = [
            f"{times(floor, rate_of(r))} {'the newborn death rate' if i == 0 else 'that'} of "
            f"{name(r)} ({dec(rate_of(r))})"
            for i, r in enumerate(nonzero)
        ]
        # Level names are plural ("District hospitals"), so the verb is too.
        if parts:
            head = sentence(f"{group} record {clauses(parts) if len(parts) > 2 else ', and '.join(parts)}")
        else:
            head = sentence(f"{group} record the highest newborn death {'rate' if len(top) == 1 else 'rates'}")
        zero = [name(r) for r in rest if rate_of(r) == 0]
        if zero:
            head += " " + sentence(f"{words_list(zero)} record none")
        order = list(ref.TIER_ORDER)
        care = [order.index(str(r["tier"])) for r in rows if str(r["tier"]) in order]
        top_care = [order.index(str(r["tier"])) for r in top if str(r["tier"]) in order]
        rest_care = [order.index(str(r["tier"])) for r in rest if str(r["tier"]) in order]
        if top_care and rest_care and max(top_care) < min(rest_care):
            most_care = LEVELS.get(order[max(care)], order[max(care)])
            title = GAP_TITLE
            sure = (
                f"{most_care} receive the newborns who need the most care, so their rate would be expected to be "
                "higher than at other levels, and here it's lower."
            )
        elif top_care and rest_care and min(top_care) > max(rest_care):
            title = "Higher levels record more deaths, as expected"
            sure = (
                "Higher levels receive newborns who need more care, so a gap like this is expected: compare each "
                "facility with its own level."
            )
        else:
            title = "Death rates differ by level"
            sure = "Levels see different mothers and newborns, so compare each facility with its own level."
        return MainPoint(head, sure, title)

    def finding_funnel(self) -> MainPoint:
        """Say how many facilities sit outside the lines for their level. The lines assume that facilities of one
        level differ only by chance. When they clearly differ for other reasons too, the lines are too narrow, and
        this prototype doesn't widen them. Then the page says so, and names nobody (metrics.dispersion)."""
        if not self.levels:
            return MainPoint("", "", "")
        n = len(self.funnel)
        inside = int((self.funnel["position"] == "inside the lines").sum())
        names = words_list([LEVELS.get(t, t).lower() for t in self.levels])
        if inside == n:
            return MainPoint(
                f"All {n} {names} sit inside the alert lines for their level (Figure 3.3).",
                "",
                f"The {n} facilities compared are within the expected range",
            )
        out = n - inside
        if self.spread is not None and self.spread["lines too narrow"]:
            times_more = dec(float(self.spread["dispersion"]))
            return MainPoint(
                f"{out} of {n} facilities {'sits' if out == 1 else 'sit'} outside the alert lines for their level. But "
                f"facilities differ from each other {times_more} times as much as chance makes them differ, so the "
                "lines are too narrow to judge anyone by.",
                "They have to be widened before a facility is asked to explain its rate.",
                "The facility charts can't single anyone out yet",
            )
        above = int(self.funnel["position"].str.startswith("above").sum())
        return MainPoint(
            f"{out} of {n} facilities {'sits' if out == 1 else 'sit'} outside the alert lines for their level: "
            f"{above} above, {out - above} below.",
            "Check a facility's data first, then ask what it has seen: the facility charts are in section 3.",
            f"{out} {'facility needs' if out == 1 else 'facilities need'} a closer look",
        )

    def findings(self) -> str:
        """Write the main points, in the order a reader is likely to ask about them. One with nothing to say is
        left out."""
        items = [self.finding_deliveries(), self.finding_rates(), self.finding_levels(), self.finding_funnel()]
        return (
            '<ul class="findings">'
            + "".join(f"<li><h3>{esc(f.title)}</h3><p>{f.head} {f.sure}</p></li>" for f in items if f.head)
            + "</ul>"
        )

    def follow_up(self) -> str:
        """Write who should do what about this issue, to go under the main points on the first page.

        A bulletin earns its hours only when somebody acts on it, so each request names an office
        and one thing to do. Every request comes from a rule, and one that doesn't apply this
        quarter isn't printed."""
        asks, unit = [], []
        out = [p for p, s in zip(self.coverage["month"], self.coverage["state"], strict=True) if s != "used"]
        if out:
            ask = f"Confirm or supply the months this issue can't count: {month_list(out)}."
            if self.slip() is not None:
                ask = f"Say whether the month labels slipped. If they didn't, confirm or supply {month_list(out)}."
            unit.append(ask)
        held = self.held_in_quarters()
        if held:
            unit.append(f"Check the {'report' if held == 1 else f'{held} reports'} held back (see query_list.csv).")
        if unit:
            asks.append(("HMIS unit", " ".join(unit)))
        if self.finding_levels().title == GAP_TITLE:
            asks.append(
                (
                    "Maternal health programme",
                    "Check how each level records newborn deaths before anyone reads the gap as a difference in care.",
                )
            )
        outside = int((self.funnel["position"] != "inside the lines").sum()) if self.levels else 0
        if outside and not (self.spread is not None and self.spread["lines too narrow"]):
            asks.append(
                (
                    "Maternal health programme",
                    f"Talk with the {'facility' if outside == 1 else f'{outside} facilities'} outside the alert lines, "
                    "starting with the data.",
                )
            )
        _, _, pct = self.deliveries_change()
        tier, level_change, _ = self.biggest_mover()
        found = self.main_mover(tier, level_change)
        if round(abs(pct), 1) != 0 and found is not None and found[1] >= 0.5:
            row = found[0]
            places = self.r.data.typed["facilities"].set_index("facility_id")["district"]
            moved = round(float(row["change"]))
            asks.append(
                (
                    f"{places[row['facility_id']]} district",
                    f"Ask {self.who(row['facility_id'], row['name'], row['tier'])} why it recorded {num(abs(moved))} "
                    f"{'more' if moved > 0 else 'fewer'} deliveries than in {self.prev_span}.",
                )
            )
        if not asks:
            return ""
        items = "".join(f"<li><b>{esc(who)}</b> <span>{esc(what)}</span></li>" for who, what in asks)
        return f'<div class="follow"><h3 id="follow-up">What to follow up</h3><ul class="asks">{items}</ul></div>'

    def verdict(self) -> str:
        """Sum up the quarter in two sentences, for a reader who stops there. When every change is within chance,
        that comes first, because this is the line that gets repeated."""
        now, before, pct = self.deliveries_change()
        moved = self.rates_moved()
        within = bool(self.r.facts["deliveries change"]["within chance"])
        verb = "rose" if pct > 0 else "fell"
        if round(abs(pct), 1) == 0:
            same = "the same number of deliveries" if now == before else "about as many deliveries"
            first = f"Facilities recorded {same} as in {self.prev_span}."
        elif within and not moved:
            return (
                f"Nothing clearly changed this quarter. Deliveries {verb} by {dec(abs(pct))}%, within their usual ups "
                "and downs."
            )
        else:
            usual = ", within their usual ups and downs" if within else ""
            first = f"Deliveries {verb} by {dec(abs(pct))}% from {self.prev_span}{usual}."
        if not moved:
            return f"{first} The newborn death and stillbirth rates show no clear change."
        if len(moved) == 1:
            still = "stillbirth" if "newborn death" in moved else "newborn death"
            return f"{first} {self.rates_title()}; the {still} rate shows no clear change."
        return f"{first} {self.rates_title()}, by more than chance alone produces."

    def table_quarter(self, label: str) -> str:
        """Write the table of the quarter's figures, each beside the quarter before, with whether the
        change is more than chance alone makes.

        They used to be four big numbers in a panel. A big number on its own is the one that gets
        copied into a speech, so here nobody can read a figure without reading its comparison."""
        now, before, pct = self.deliveries_change()
        rows = [
            (
                "Deliveries",
                num(before),
                num(now),
                f'{signed(now - before)} <span class="pct">({signed_pct(pct)}%)</span>',
                bool(self.r.facts["deliveries change"]["within chance"]),
            )
        ]
        for name, fact in (
            ("Newborn deaths per 1,000 live births", "deaths change"),
            ("Stillbirths per 1,000 births", "stillbirths change"),
        ):
            ch = self.r.facts[fact]
            # The change is worked out from the rounded rates, so a reader who subtracts one
            # column from the other gets the third.
            old, new = round(float(ch["previous"]), 1), round(float(ch["current"]), 1)
            rows.append((name, dec(old), dec(new), signed_pct(new - old), bool(ch["within chance"])))
        body = "".join(
            f'<tr><th scope="row">{esc(name)} <span class="fmeta">{old} in {esc(self.prev_span)}</span></th>'
            f'<td class="num col">{old}</td><td class="num now">{new}</td><td class="num">{change}</td>'
            f'<td class="num">{"No" if chance else "Yes"}</td></tr>'
            for name, old, new, change, chance in rows
        )
        return (
            f'<div class="table-wrap"><table class="quarter">{caption(label, "The quarter in figures")}'
            f'<thead><tr><th scope="col">Indicator</th><th class="num col" scope="col">{esc(self.prev_span)}</th>'
            f'<th class="num" scope="col">{esc(self.q_span)}</th><th class="num" scope="col">Change</th>'
            '<th class="num" scope="col">More than chance?</th></tr></thead><tbody>'
            + body
            + "</tbody></table></div>"
            + self.source(f"monthly facility reports, {self.prev_span} and {self.q_span}")
        )

    def lead_deliveries(self) -> str:
        """Open section 2 with a sentence or two: which levels handle most deliveries, and how concentrated they
        are."""
        every = as_float(self.d.loc["All tiers", self.q])
        if every <= 0:
            return ""
        levels = self.d.drop(index="All tiers")[self.q].astype(float).sort_values(ascending=False)
        text = []
        if len(levels) > 2:
            a, b = (LEVELS.get(str(t), str(t)).lower() for t in levels.index[:2])
            if a.endswith(" hospitals") and b.endswith(" hospitals"):
                # Both levels end in the same word, so I drop the first: "provincial and district hospitals".
                a = a.removesuffix(" hospitals")
            text.append(
                sentence(f"{a} and {b} recorded {dec(100 * float(levels.iloc[:2].sum()) / every)}% of deliveries")
            )
        top = self.r.tables["top_ten"]
        if self.counted > len(top):
            share = 100 * float(top["deliveries"].sum()) / every
            text.append(f"The {len(top)} busiest of the {num(self.counted)} facilities recorded {dec(share)}%.")
        return f'<p class="lead">{esc(" ".join(text))}</p>' if text else ""

    def lead_outcomes(self) -> str:
        """Open section 3 with two sentences: the counts behind the rates, and how far the rate has moved."""
        every = self.rates[self.rates["tier"] == "All tiers"]
        if every.empty:
            return ""
        a = every.iloc[0]
        deaths, stillbirths = num(a["newborn deaths"]), num(a["stillbirths"])
        text = f"Facilities recorded {deaths} newborn deaths and {stillbirths} stillbirths this quarter."
        rates = self.monthly["rate"].astype(float).dropna()
        if len(rates) > 2:
            text += (
                f" Over the {len(rates)} months counted, the newborn death rate ran from {dec(rates.min())} to "
                f"{dec(rates.max())} per 1,000 live births."
            )
        return f'<p class="lead">{esc(text)}</p>'

    # These methods write the tables, and the captions that number the tables and figures.

    @staticmethod
    def figcaption(label: str, title: str) -> str:
        """Write a figure's number and title. The title names the measure, and the text says what it shows."""
        return f'<figcaption><span class="fn">{esc(label)}</span> <span class="t">{esc(title)}</span></figcaption>'

    def fig_levels(self, label: str) -> str:
        """Write the chart of newborn death rates by level, with its key and its source."""
        return (
            '<figure class="fig">'
            + self.figcaption(label, "Newborn deaths per 1,000 live births, by level")
            + legend([("interval", f"{self.q_span}, with its 95% interval"), ("prev", span(self.prev))])
            + self.chart_levels(MAIN_W, "wide")
            + self.chart_levels(PHONE_W, "narrow")
            + self.source(f"monthly facility reports, {self.prev_span} and {self.q_span}")
            + "</figure>"
        )

    def fig_trend(self, label: str) -> str:
        """Write the chart of the newborn death rate month by month, with its key and its source."""
        year = quarter_parts(self.q)[0]
        return (
            '<figure class="fig" id="trend">'
            + self.figcaption(label, "Newborn deaths per 1,000 live births, month by month")
            + legend([("band", "Monthly rate, with its 95% interval")])
            + self.chart_trend(MAIN_W, "wide")
            + self.chart_trend(PHONE_W, "narrow")
            + self.source(f"monthly facility reports, {year}")
            + "</figure>"
        )

    @staticmethod
    def reading_notes() -> str:
        """Write what a reader needs before comparing two rates, to sit beside the first chart that shows any."""
        return (
            '<div class="reading"><p class="nh">Reading these figures</p>'
            "<p>Rates count what facilities recorded, among births in facilities.</p>"
            "<p>A 95% interval shows how far a rate could move by chance alone.</p>"
            "<p>Compare a facility only with others of its level: levels see different mothers and "
            "newborns.</p></div>"
        )

    def trend_notes(self) -> str:
        """Write the note beside the monthly chart: why some months are empty, and what the quarters' figures
        are."""
        text = esc(self.trend_caption(quarter_parts(self.q)[0]))
        return f'<div class="reading"><p class="nh">The months shown</p><p>{text}</p></div>'

    def spread_note(self) -> str:
        """Say how many facilities chance alone would put outside the lines, and how many there are, so nobody
        reads one dot outside as proof."""
        sp = self.spread
        if sp is None or float(sp["expected by chance"]) < 1:
            return ""
        first = (
            "<p>Chance alone puts about 1 facility in 20 outside the alert lines: about "
            f"{round(float(sp['expected by chance']))} of these {sp['facilities']}. "
        )
        outside = int(sp["outside the alert lines"])
        if outside == 0:
            return first + "None is: these facilities vary less than chance alone would make them.</p>"
        return first + f"{outside} {'is' if outside == 1 else 'are'}.</p>"

    def fig_funnel(self, label: str) -> str:
        """Write the charts that set each facility against others of its level, one panel for each level with
        enough facilities, with how to read them."""
        if not self.levels:
            return (
                '<p class="note">Each level has too few facilities for a chart of each facility against its level.</p>'
            )
        ymax = self.funnel_ymax()
        panels = []
        for t in self.levels:
            n = int((self.funnel["tier"] == t).sum())
            panels.append(
                f'<div class="panel"><p class="panel-title">{esc(LEVELS.get(t, t))}: {n} facilities</p>'
                f"{self.chart_funnel(t, ymax, PANEL_W)}</div>"
            )
        explain = (
            '<div class="explain"><p>Each dot is a facility. Its height is its newborn death rate; '
            "how far right it sits is how many live births it had.</p>"
            "<p>The lines show how far a facility can sit from its level's average by chance alone. "
            "Small facilities vary more, so the lines fan out to the left.</p>"
            "<p>A dot past the action line is very unlikely to be chance: check its data first, then ask the "
            "facility what it has seen.</p>" + self.spread_note() + "</div>"
        )
        few = ""
        if self.too_few:
            names = words_list([LEVELS.get(t, t).lower() for t in self.too_few])
            few = f" There are too few {esc(names)} for a chart of their own."
        # The panels sit side by side across both columns, one per level, all on the same scale so
        # the levels can be compared at a glance, with how to read them underneath. Side by side,
        # the figure fits on one printed page with the trend above it. Assumption: three levels
        # at most have enough facilities for a panel, as in this data; a fourth would wrap to a
        # second row.
        return (
            '<figure class="fig funnel-fig">'
            + self.figcaption(label, f"Each facility against others of its level, {self.q_span}")
            + legend(
                [
                    ("dot", "A facility"),
                    ("centre", "Level average"),
                    ("alert", "Alert line (95%)"),
                    ("action", "Action line (99.8%)"),
                ]
            )
            + f'<div class="panels">{"".join(panels)}</div>'
            + '<p class="note">Newborn deaths per 1,000 live births (up the side) against live births in the quarter '
            f"(along the bottom).{few}</p>"
            + explain
            + self.source(f"monthly facility reports, {self.q_span}")
            + "</figure>"
        )

    def table_top10(self, label: str) -> str:
        """Write the top ten, with a line above each group of places that chance alone could swap."""
        t = self.r.tables["top_ten"]
        flags = [bool(f) for f in t["near-tie with next"]]
        tie = [flags[i] or (i > 0 and flags[i - 1]) for i in range(len(t))]
        ranks = [int(r) for r in t["rank"]]
        top = float(t["deliveries"].max()) if len(t) else 1.0
        # Places too close to call get one line of their own, just above them, where a reader needs it.
        # I used to shade them, which made the rows that matter least the darkest on the page.
        close = {}
        below = self.r.facts["just below the top ten"]
        for first, last in self.tie_groups(flags):
            counts = [float(v) for v in t["deliveries"].iloc[first : last + 1]]
            joined = "and" if last == first + 1 else "to"
            said = (
                ""
                if first == last
                else (
                    f"Places {first + 1} {joined} {last + 1} are only {num(max(counts) - min(counts))} "
                    "deliveries apart, so they could swap by chance from one quarter to the next."
                )
            )
            if below and last == len(t) - 1 and flags[last]:
                more = int(below["how many"])
                who = f"{below['name']} ({below['facility_id']}, {num(below['deliveries'])})"
                others = who if more == 1 else f"{more} facilities below this list, starting with {who}"
                said += (
                    f" So could {others}."
                    if said
                    else (f"Place {last + 1} could swap by chance with {others}, from one quarter to the next.")
                )
            close[first] = esc(said)
        rows = []
        for i, r in enumerate(t.to_dict("records")):
            if i in close:
                rows.append(f'<tr class="close"><td colspan="6">{close[i]}</td></tr>')
            rank = f"{ranks[i]}=" if ranks.count(ranks[i]) > 1 else str(ranks[i])
            before = "none" if pd.isna(r["previous rank"]) else str(int(r["previous rank"]))
            level = LEVEL_ONE.get(str(r["tier"]), str(r["tier"]))
            rows.append(
                f'<tr{" class=tie" if tie[i] else ""}><td class="num">{rank}</td>'
                f'<th scope="row"><span class="fname">{esc(r["name"])}</span>'
                f'<span class="fmeta">{esc(level)}, {esc(r["district"])}</span></th>'
                f'<td class="col">{esc(level)}</td><td class="col">{esc(r["district"])}</td>'
                f'<td class="deliv"><div class="dv-row"><span class="dv">{num(r["deliveries"])}</span>'
                f'<span class="track"><span class="bar" style="width:{100 * float(r["deliveries"]) / top:.1f}%">'
                f'</span></span></div></td><td class="num">{before}</td></tr>'
            )
        text = "Deliveries stand in for patient volume, which isn't in the data."
        k = int(self.r.facts["names repaired"])
        if k:
            text += (
                f" {k} of {self.total} facility names {'suggests' if k == 1 else 'suggest'} a different level from "
                "the one the facility file records; the file's level is shown."
            )
        title = f"Top {len(t)} facilities by deliveries, {self.q_span}"
        return (
            f'<div class="table-wrap" id="top10"><table>{caption(label, title)}'
            '<thead><tr><th class="num" scope="col">Rank</th><th scope="col">Facility</th>'
            '<th class="col" scope="col">Level</th><th class="col" scope="col">District</th>'
            '<th class="deliv" scope="col">Deliveries</th>'
            f'<th class="num prev-rank" scope="col">Rank, {esc(self.prev_span)}</th></tr></thead><tbody>'
            + "".join(rows)
            + f'</tbody></table></div><p class="note">{text}</p>'
            + self.source(f"monthly facility reports, {self.prev_span} and {self.q_span}")
        )

    @staticmethod
    def tie_groups(flags: Sequence[bool]) -> list[tuple[int, int]]:
        """Find the groups of places too close to call, as (first, last) counted from 0. Each flag says that
        chance alone could swap that place with the next one down (metrics.top_ten)."""
        out: list[tuple[int, int]] = []
        for i, tied in enumerate(flags):
            if not tied:
                continue
            last = min(i + 1, len(flags) - 1)
            if out and out[-1][1] == i and i > 0 and flags[i - 1]:
                out[-1] = (out[-1][0], last)
            else:
                out.append((i, last))
        return out

    def table_deliveries(self, label: str) -> str:
        """Write the table of deliveries by level, whose lines add up to the total."""
        rows = []
        for tier, r in self.d.iterrows():
            total = tier == "All tiers"
            pct = pct_change(r["change"], r[self.prev])
            rows.append(
                f'<tr{" class=total" if total else ""}><th scope="row">{esc(LEVELS.get(str(tier), str(tier)))}</th>'
                f'<td class="num">{num(r[self.prev])}</td><td class="num">{num(r[self.q])}</td>'
                f'<td class="num">{signed(r["change"])} <span class="pct">({signed_pct(pct)}%)</span></td></tr>'
            )
        return (
            f'<div class="table-wrap" id="deliveries-by-level"><table>{caption(label, "Deliveries by level")}'
            "<thead><tr>"
            f'<th scope="col">Level</th><th class="num" scope="col">{esc(self.prev_span)}</th>'
            f'<th class="num" scope="col">{esc(span(self.q, False))}</th><th class="num" scope="col">Change</th>'
            "</tr></thead><tbody>"
            + "".join(rows)
            + "</tbody></table></div>"
            + self.source(f"monthly facility reports, {self.prev_span} and {self.q_span}")
        )

    def mover_note(self) -> str:
        """Write the note beside the deliveries table: the level that moved most, and whether one facility explains
        it."""
        now, before, pct = self.deliveries_change()
        if round(abs(pct), 1) == 0:
            return ""
        tier, change, level_pct = self.biggest_mover()
        return (
            f"<p>The largest {'rise' if now > before else 'fall'} was at "
            f"{esc(LEVELS.get(tier, tier).lower())}, {signed_pct(level_pct)}%."
            f"{esc(self.one_facility(tier, change))}</p>"
        )

    def table_causes(self, label: str) -> str:
        """Write the table of causes of newborn deaths."""
        c = self.r.tables["causes"]
        total = int(c["deaths"].sum())
        rows = [
            (str(r["cause"]), num(r["deaths"]), float(r["deaths"]), f"{dec(r['share %'])}%")
            for r in c.to_dict("records")
        ]
        title = f"Causes of newborn deaths, {self.q_span} ({num(total)} deaths)"
        return bar_table(label, title, ("Cause", "Deaths", "Share"), rows) + self.source(
            f"monthly facility reports, {self.q_span}"
        )

    def causes_note(self) -> str:
        """Write the note beside the causes table. It warns the reader when the biggest group is no cause at all."""
        c = self.r.tables["causes"]
        if len(c) and str(c.iloc[0]["cause"]) == "Other causes":
            return (
                f'<p>The largest group is "other causes" ({dec(c.iloc[0]["share %"])}%), which limits '
                "what the causes can tell us.</p>"
            )
        return ""

    def table_at_risk(self, label: str) -> str:
        """Write the table of low birth weight, early birth and low Apgar score by level."""
        rows = []
        for r in self.r.tables["at_risk"].to_dict("records"):
            tier = str(r["tier"])
            rows.append(
                f'<tr{" class=total" if tier == "All tiers" else ""}><th scope="row">{esc(LEVELS.get(tier, tier))}</th>'
                f'<td class="num">{dec(r["low birth weight per 100"])}</td>'
                f'<td class="num">{dec(r["preterm per 100"])}</td>'
                f'<td class="num">{dec(r["Apgar under 7 per 100"])}</td></tr>'
            )
        title = f"Low birth weight, early birth and low Apgar score, per 100 live births, {self.q_span}"
        return (
            f'<div class="table-wrap" id="at-risk"><table>{caption(label, title)}'
            '<thead><tr><th scope="col">Level</th><th class="num" scope="col">Low birth weight</th>'
            '<th class="num" scope="col">Born early</th><th class="num" scope="col">Apgar under 7 at 5 minutes</th>'
            "</tr></thead><tbody>"
            + "".join(rows)
            + "</tbody></table></div>"
            + self.source(f"monthly facility reports, {self.q_span}")
        )

    @staticmethod
    def at_risk_note() -> str:
        """Explain the two less familiar columns. The file counts early births from 28 weeks only."""
        return (
            "<p>Born early means 28 to 37 weeks, the range the file records. The Apgar score rates a newborn's "
            "condition out of 10, and 7 or more at 5 minutes is reassuring.</p>"
        )

    def block_completeness(self, label: str) -> tuple[str, str]:
        """Write the scores in two sentences for the section's opening, and the table of them."""
        c = self.r.facts["completeness"]
        g = self.r.data.typed["governance"]["hmis_reporting_completeness"].astype(float).dropna()
        lo = int(math.floor(float(g.min()) / 10) * 10)
        hi = max(lo + 10, int(math.ceil(float(g.max()) / 10) * 10))
        edges = list(range(lo, hi + 1, 10))
        counts, _ = np.histogram(g, bins=edges)
        rows = []
        for i, k in enumerate(counts):
            a, b = edges[i], edges[i + 1]
            scores = f"{a} to {b}%" if i == len(counts) - 1 else f"{a} to {b - 1}%"
            rows.append((scores, num(k), float(k), f"below {m.LOW_SCORE}%" if b <= m.LOW_SCORE else ""))
        low, high, mid = (as_supplied(c[f"supplied {k} %"]) for k in ("lowest", "highest", "median"))
        lead = (
            f"The completeness scores supplied with the data run from {low}% to {high}%, with half the facilities at "
            f"{mid}% or more. {c['facilities with a low score']} of {c['facilities']} facilities score "
            f"below {m.LOW_SCORE}%."
        )
        return lead, (
            bar_table(label, "Facilities by completeness score, as supplied", ("Score", "Facilities", "Note"), rows)
            + self.source("the completeness score supplied for each facility")
        )

    def completeness_note(self) -> str:
        """Write the note beside the completeness table: what nobody has told us about the scores."""
        c = self.r.facts["completeness"]
        months = list(c["months received (every facility)"])
        if len(months) == 1:
            received = (
                f"Every facility has reports for the same {months[0]} of {c['months expected']} months, so the monthly "
                "file can't show who misses reports, and the scores can't be checked against it."
            )
        else:
            received = (
                f"In the monthly file facilities have between {min(months)} and {max(months)} of "
                f"{c['months expected']} months."
            )
        latest = c["latest date in their file"]
        newer = (
            f" Their file has dates up to {month_name(pd.Period(latest, freq='M'), True)}, long after these months."
            if latest
            else ""
        )
        return f"<p>What the scores measure, and over which period, isn't stated.{newer}</p><p>{received}</p>"

    def gaps_grid(self) -> str:
        """Write the boxes for the items the files can't fill."""
        return '<div class="gaps">' + "".join(gap_box(*g) for g in GAPS) + "</div>"

    def held_in_quarters(self) -> int:
        """Count the reports held back inside the two quarters compared. The list comes from the rows that left the
        figures (prepare.held_in_clean_months), so none can be missed."""
        return int(self.r.tables["held_in_clean_months"]["quarter"].isin([self.prev, self.q]).sum())

    def slip(self) -> tuple[int, int, float] | None:
        """Return this quarter's deliveries, the quarter before's and this quarter's newborn death rate if the
        month labels slipped (labels.py). It returns None when nothing suggests they did, or when the
        run has already read the rows in order."""
        t = self.r.tables["month_readings"]
        t = t[t["reading"] == labels.IN_ORDER].set_index("quarter")
        if self.r.facts["month labels read"] == labels.IN_ORDER or not {self.q, self.prev} <= set(t.index):
            return None
        now, before = (round(as_float(t.loc[q, "deliveries"])) for q in (self.q, self.prev))
        return now, before, as_float(t.loc[self.q, "newborn deaths per 1,000 live births"])

    def slip_note(self) -> str:
        """Say why the labels may have slipped, and what this quarter would show if they did."""
        if self.r.facts["month labels read"] == labels.IN_ORDER:
            return (
                "The month labels in the file had slipped, so each facility's reports are read as consecutive "
                "months, in the order they were filed."
            )
        found = self.slip()
        if found is None:
            return (
                "In nearly every facility the months are the ones that counting 30 days at a time gives, so the labels "
                "may have slipped. The rows are in no clear order, so I can't show what the quarter would look like."
                if self.r.facts["month labels look slipped"]
                else ""
            )
        now, before, rate = found
        c = self.r.data.typed["clinical_neonatal"]
        fits = labels.followers(c)
        filed = sorted(c.loc[c["facility_id"] == fits[0], "reporting_month"])
        real = [filed[0] + k for k, month in enumerate(filed) if month in quarter_periods(self.q)]
        year = quarter_parts(self.q)[0]
        change = dec(abs(pct_change(now - before, before)))
        return (
            f"{'Every facility has' if len(fits) == self.total else f'{len(fits)} of {self.total} facilities have'} "
            f"{len(filed)} reports, and counting 30 days at a time from the first month gives "
            f"exactly the months in the file. If the labels were made that way, what this issue calls "
            f"{span(self.q, False)} is really {month_runs(real).removesuffix(f' {year}')}. Read in filing order, "
            f"{span(self.q, False)} has {num(now)} deliveries, {change}% {'more' if now > before else 'fewer'} than "
            f"{self.prev_span}, and {dec(rate)} newborn deaths per 1,000 live births."
        )

    def caveats(self) -> list[str]:
        """List what the figures leave out, and what is in doubt. The first page prints them, because the first page is
        the one that gets forwarded, and the dashboard prints the same ones."""
        items = []
        usable = [pd.Period(s, freq="M") for s in self.r.facts["usable months"]]
        why = sentence(left_out(self.coverage, self.total))
        items.append(f"Only {month_runs(usable)} can be counted." + (f" {why}" if why else ""))
        held = self.held_in_quarters()
        if held:
            line = (
                f"{held} report{'s' if held != 1 else ''} in {self.prev_span} and {self.q_span} "
                f"{'are' if held != 1 else 'is'} held back under query."
            )
            n = len(self.left_out)
            if n:
                named = f" ({', '.join(self.left_out)})" if n <= FEW else ""
                line += (
                    f" So {n} facilit{'ies' if n != 1 else 'y'}{named} {'are' if n != 1 else 'is'} left out of both "
                    "quarters, to compare like with like."
                )
            items.append(line)
        unknown = self.r.facts["facilities with no known level"]
        if unknown:
            n = len(unknown)
            items.append(
                f"The level of {n} facilit{'ies' if n != 1 else 'y'} can't be read. "
                f"{'They count' if n != 1 else 'It counts'} in the totals, and not in any comparison between levels."
            )
        found = self.slip()
        if self.r.facts["month labels read"] == labels.IN_ORDER:
            items.append(
                "The month labels in the file had slipped, so the reports are read in the order they were filed: see "
                "Notes on the data."
            )
        elif found is not None:
            now, before, _ = found
            items.append(
                f"The month labels may have slipped. If they have, deliveries {'rose' if now > before else 'fell'} by "
                f"{dec(abs(pct_change(now - before, before)))}%: see Notes on the data."
            )
        elif self.r.facts["month labels look slipped"]:
            items.append("The month labels may have slipped, so these may be the wrong months: see Notes on the data.")
        items.append("The files don't say what the completeness scores in section\u00a04 measure.")
        return items

    def block_caveats(self) -> str:
        """Write the box that prints the caveats."""
        return (
            '<aside class="caveats" aria-labelledby="cav">'
            '<h2 id="cav"><span>Before you use these figures</span></h2><ul>'
            + "".join(f"<li>{esc(i)}</li>" for i in self.caveats())
            + "</ul></aside>"
        )

    def contents(self) -> str:
        """Write the list of the seven items I was asked to cover, with the section each is in, or where the
        page says it is missing."""
        items = "".join(
            f'<li><span class="in"><span class="visually-hidden">Section </span>{number}</span> '
            f'<span><a href="#{anchor}">{esc(label)}</a>'
            f"{f' <span class="state">{esc(state)}</span>' if state else ''}</span></li>"
            for anchor, label, state, number in CONTENTS
        )
        return f'<nav class="toc" aria-label="Contents"><p class="toc-title">In this bulletin</p><ol>{items}</ol></nav>'

    def block_notes(self) -> str:
        """Write the notes at the end: what is in doubt about the data, who made the page and how, and the
        credits the photo and the fonts require."""
        notes = [self.slip_note()] if self.slip_note() else []
        notes.append(
            f"The figures cover births in these {self.counted} facilities, so they can't be set beside survey "
            "figures for the whole population."
        )
        sp = self.spread
        if sp is not None and float(sp["dispersion"]) < 0.5:
            # A reader who knows funnel plots will notice that no dot is
            # outside the lines, and should know the bulletin noticed too.
            notes.append(
                f"Newborn death rates here differ between facilities about {times_spread(float(sp['dispersion']))} as "
                "much as chance alone would make them differ. Real records usually differ more than that, so on real "
                "data the lines in Figure 3.3 have to be checked, and widened if needed, before any facility is named."
            )
        source = (
            ", from the five sample files shared for this exercise. Their figures look made up"
            if self.sample
            else ", from the made-up example files. None of these facilities is real"
            if self.origin == "example"
            else " from five HMIS exports"
        )
        return (
            '<section class="sec" id="notes" aria-labelledby="h-notes"><h2 id="h-notes">Notes on the data</h2>'
            '<ul class="notes">'
            + "".join(f"<li>{esc(n)}</li>" for n in notes)
            + '</ul><div class="colophon"><div><p class="nh">About this bulletin</p>'
            f"<p>A prototype, made by a script on {esc(self.made)}{source}. Not a Ministry of Health "
            f'publication.</p></div><div><p class="nh">Cover photo</p><p>{PHOTO_CREDIT}</p></div>'
            '<div><p class="nh">Type</p><p>Archivo by Omnibus-Type and Literata by TypeTogether, under the SIL Open '
            "Font License 1.1.</p></div></div></section>"
        )

    def cover(self) -> str:
        """Write the front page: a photo and the title, with no data on it, as agency reports open.

        The quarter is written in months. Rwanda's budget year starts in July, so a reader who plans by it
        could take "Q3" to mean January to March. The photo's width and height let the browser hold its
        place while the rest of the page loads."""
        return (
            '<header class="cover" aria-labelledby="title">'
            '<svg class="cutter" aria-hidden="true"><clipPath id="around-her" clipPathUnits="objectBoundingBox">'
            f'<path clip-rule="evenodd" d="{around(COVER_OUTLINE)}"/></clipPath></svg>'
            '<div class="art"><div class="stage">'
            f'<img src="{photo(COVER_PHOTO)}" width="1200" height="1524" alt="{esc(COVER_ALT)}">'
            '<div class="words"><h1 id="title">Maternal <br>and newborn <br>health</h1></div>'
            f'<p class="qtr">{esc(self.q_span)}</p><p class="kind">Quarterly bulletin, <span>Rwanda</span></p>'
            f'</div></div><p class="proto">{esc(self.proto_line())}</p></header>'
        )

    @staticmethod
    def heading(number: int, anchor: str, title: str, sub: str = "") -> str:
        """Write a section's number and title."""
        under = f'<p class="sub">{esc(sub)}</p>' if sub else ""
        return f'<div class="opener"><h2 id="{anchor}"><span class="no">{number}</span> {esc(title)}</h2>{under}</div>'

    def body(self) -> str:
        """Put the sections in reading order. Each is a grid of rows: a main cell (m) with its side
        cell (sd) level beside it, two equal cells (pair), or one cell across the page. See
        style.py.

        Section 3 goes from the general to the particular: by level, month by month, then facility
        by facility. On paper each numbered section starts a page. The page breaks suit the sample.
        A file with much more wrong with it can push a part onto a page of its own, and nothing is
        cut off when it does."""
        scores, table = self.block_completeness("Table 4.1")
        # A file with more wrong than the sample needs more warnings and more follow-up. On paper the first section
        # then sets its parts closer together, so that it still fits on one page.
        tight = " tight" if len(self.caveats()) > 3 else ""
        return (
            f'<section class="sec{tight}" id="this-quarter" aria-labelledby="h-1">'
            + self.heading(1, "h-1", "This quarter", f"{self.facilities_counted()}, {self.q_span}")
            + f'<p class="verdict">{esc(self.verdict())}</p>'
            + f'<div class="span">{self.table_quarter("Table 1.1")}</div>'
            + f'<div class="m">{self.findings()}{self.follow_up()}</div>'
            + f'<div class="sd">{self.block_caveats()}{self.contents()}</div>'
            + "</section>"
            + '<section class="sec new-page" id="deliveries" aria-labelledby="h-2">'
            + self.heading(2, "h-2", "Where the deliveries were")
            + self.lead_deliveries()
            + f'<div class="span">{self.table_top10("Table 2.1")}</div>'
            + f'<div class="m">{self.table_deliveries("Table 2.2")}</div><div class="sd">{self.mover_note()}</div>'
            + "</section>"
            + '<section class="sec new-page" id="outcomes" aria-labelledby="h-3">'
            + self.heading(3, "h-3", "Newborn outcomes")
            + self.lead_outcomes()
            + f'<div class="m">{self.fig_levels("Figure 3.1")}</div><div class="sd">{self.reading_notes()}</div>'
            + f'<div class="m">{self.fig_trend("Figure 3.2")}</div><div class="sd">{self.trend_notes()}</div>'
            + f'<div class="span">{self.fig_funnel("Figure 3.3")}</div>'
            + f'<div class="pair"><div>{self.table_causes("Table 3.1")}'
            + f'<div class="note">{self.causes_note()}</div></div>'
            + f'<div>{self.table_at_risk("Table 3.2")}<div class="note">{self.at_risk_note()}</div></div></div>'
            + "</section>"
            + '<section class="sec new-page" id="reporting" aria-labelledby="h-4">'
            + self.heading(4, "h-4", "Reporting")
            + f'<p class="lead" id="completeness">{esc(scores)}</p>'
            + f'<div class="m">{table}</div><div class="sd">{self.completeness_note()}</div>'
            + "<h3>Not in this data</h3>"
            + f'<div class="span">{self.gaps_grid()}</div>'
            + "</section>"
            + self.block_notes()
        )

    def page_css(self) -> str:
        """Set up the A4 pages. Each has a running head with the title and the quarter, and the
        prototype line and the page number at the foot. The cover is a page of its own, with no
        margin, no head and no foot."""
        box = "font:500 8.8pt Archivo,Arial,sans-serif;color:#000"
        head = f"{box};vertical-align:bottom;padding-bottom:1.8mm;margin-bottom:8mm;border-bottom:.8mm solid #0B4A75"
        foot = f"{box};vertical-align:top;padding-top:2.5mm"
        return (
            "@page{size:A4;margin:27mm 18mm 19mm;"
            f'@top-left{{content:"Maternal and newborn health";{head}}}'
            f'@top-right{{content:"{self.q_span}";{head}}}'
            f'@bottom-left{{content:"{self.proto_line()}";{foot}}}'
            f"@bottom-right{{content:counter(page);{foot}}}}}"
            "@page cover{margin:0;@top-left{content:none}@top-right{content:none}"
            "@bottom-left{content:none}@bottom-right{content:none}}"
        )

    def html(self) -> str:
        """Put the whole page together: the head, the styles, the cover and the sections."""
        title = f"Maternal and newborn health bulletin, {short(self.q)} (prototype)"
        text = (
            '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{esc(title)}</title>\n<style>{FONT_FACE}{CSS}{self.page_css()}</style>\n</head>\n<body>\n"
            + curly(f'{self.cover()}\n<main class="doc">\n{self.body()}\n</main>')
            + "\n</body>\n</html>\n"
        )
        return text


def render(r: Run) -> str:
    """Return the bulletin for one run, as one HTML document."""
    return Bulletin(r).html()
