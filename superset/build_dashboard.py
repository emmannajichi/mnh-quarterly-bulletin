"""Build the Superset dashboard from the bulletin's tables: two pages, as code.

I build the dashboard with a script instead of by hand, so anyone can rebuild
it on a fresh Superset and review it like the rest of the code. Running it
again updates what the last run made, in place: the same datasets, charts and
dashboard, never a second set.

So this file has the last word: a chart changed by hand would go back to what
the file says at the next run. I don't want anyone to lose work that way, so I
mark the dashboard, its charts and its datasets as managed outside Superset,
which switches off their edit buttons. To change something, save a copy and
edit that. A copy reads the same datasets, so its figures keep up with each
load; only what names a quarter stays as it was when it was copied.

It runs inside the Superset container, after `superset init`; start.sh runs it:

    python /app/mnh/build_dashboard.py

Run it again after each quarter's load. The default quarter, and the titles
that name a quarter, come from the run's facts in the database.

Page 1, "This quarter", is the bulletin with filters. A level, a province or a
district gets its own figures, added up from the same rows as the bulletin
(bulletin.facility_months), so with only the quarter picked the two agree
number for number. Page 2, "Data quality", is for the team that compiles the
bulletin: what the checks found, and what to send back to districts first.

Assumption: Superset 6.1.0, the version the Dockerfile pins. I use Superset's
own models, the way its example dashboards are built, so a later version may
need small changes.
"""

from __future__ import annotations

import json
import os
import textwrap
import uuid
from typing import Any

DASHBOARD_TITLE = "Maternal and newborn health: quarterly dashboard"
DASHBOARD_SLUG = "mnh-bulletin"
DATABASE_NAME = "MNH bulletin"

# Each object this script makes gets a fixed id worked out from its name, so a
# second run finds the same objects and updates them instead of adding copies.
NAMESPACE = uuid.UUID("6f1f3c8e-2b7d-4c1e-9a55-0d3e7c2a9b10")

# These are the bulletin's chart colours (style.py). Chart blue marks this quarter, and grey marks
# the quarter before. Status is said in words, never by colour.
THIS_QUARTER, QUARTER_BEFORE = "#0A7DC1", "#8A949C"

# This is the value behind the bulletin's 95% limits (1.959964, as in metrics.py), so a filtered
# slice gets the interval the bulletin would give it.
Z95 = 1.959964

MONTH_NAMES = [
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
]

# These are the bulletin's names for the five causes (metrics.py). The build stops if they stop
# matching bulletin.causes, so the dashboard can't drift from it.
CAUSES = {
    "death_birth_asphyxia": "Birth asphyxia",
    "death_prematurity": "Prematurity",
    "death_sepsis": "Sepsis",
    "death_congenital": "Congenital conditions",
    "death_other": "Other causes",
}

# These are the column headings people read, in the bulletin's words.
COLUMN_LABELS = {
    "facility_id": "Facility code",
    "name": "Facility",
    "tier": "Level",
    "district": "District",
    "province": "Province",
    "quarter": "Quarter",
    "full_quarter": "All three months counted",
    "month": "Month",
    "live_births": "Live births",
    "newborn_deaths": "Newborn deaths",
    "rate": "Deaths per 1,000 live births",
    "level_rate": "Its level's rate",
    "position": "Against its level's alert lines",
    "check": "Check",
    "title": "What it checks",
    "severity": "Hard or soft",
    "table": "File",
    "checked": "Rows checked",
    "failed": "Rows failing",
    "result": "What it found",
    "rows": "Rows",
    "facilities_reporting": "Facilities reporting",
    "why": "Why it's held back",
    "completeness": "Completeness score (%)",
    "name_as_filed": "Name as filed",
    "shown_as": "Shown as",
    "reporting_month": "Month",
    "checks": "Checks it failed",
    "problems": "What to ask the district",
    "lines": "Lines in the file",
    "cause": "Cause",
    "deaths": "Newborn deaths",
}


def uid(kind: str, key: str) -> uuid.UUID:
    """Work out an object's fixed ID from its kind and its key."""
    return uuid.uuid5(NAMESPACE, f"{kind}:{key}")


def span(quarter: str) -> str:
    """Say a quarter the way the bulletin does: "2024 Q3" is "July to September 2024"."""
    year, q = quarter.split(" Q")
    first = (int(q) - 1) * 3
    return f"{MONTH_NAMES[first]} to {MONTH_NAMES[first + 2]} {year}"


def rate_sql(events: str, base: str, end: str = "") -> str:
    """Write a rate per 1,000 as SQL, or one end of its 95% interval ("low" or "high").

    The interval is Byar's approximation, the formula metrics.byar_interval uses
    in the pipeline. I write it in SQL so it is worked out for whatever slice
    the filters pick: a district with 40 births gets the wide interval it
    should, not the country's."""
    k = f"SUM({events})"
    n = f"NULLIF(SUM({base}), 0)"
    if end == "low":
        cube = f"POWER(1 - 1.0 / (9 * {k}) - {Z95} / (3 * SQRT({k})), 3)"
        return f"CASE WHEN {k} = 0 THEN 0 ELSE 1000.0 * {k} * {cube} / {n} END"
    if end == "high":
        k1 = f"({k} + 1)"
        cube = f"POWER(1 - 1.0 / (9 * {k1}) + {Z95} / (3 * SQRT({k1})), 3)"
        return f"1000.0 * {k1} * {cube} / {n}"
    return f"1000.0 * {k} / {n}"


def per_100(events: str) -> str:
    """Write low birth weight, early birth and low Apgar score per 100 live births as SQL, counted as in the
    bulletin's Table 3.2."""
    return f"100.0 * SUM({events}) / NULLIF(SUM(live_births), 0)"


# These are the metrics saved on the facility-month rows. Each has a name, a heading, its SQL and a
# number format. Counts sit beside the rates, so a reader always sees what a rate rests on.
MONTH_METRICS = [
    ("facilities", "Facilities", "COUNT(DISTINCT facility_id)", ",d"),
    ("deliveries", "Deliveries", "SUM(total_deliveries)", ",d"),
    ("live_births", "Live births", "SUM(live_births)", ",d"),
    ("newborn_deaths", "Newborn deaths", "SUM(newborn_deaths)", ",d"),
    ("deaths_per_1000", "Newborn deaths per 1,000 live births", rate_sql("newborn_deaths", "live_births"), ".1f"),
    ("deaths_low", "Newborn deaths: 95% interval from", rate_sql("newborn_deaths", "live_births", "low"), ".1f"),
    ("deaths_high", "Newborn deaths: 95% interval to", rate_sql("newborn_deaths", "live_births", "high"), ".1f"),
    ("stillbirths", "Stillbirths", "SUM(stillbirths)", ",d"),
    ("stillbirths_per_1000", "Stillbirths per 1,000 births", rate_sql("stillbirths", "total_deliveries"), ".1f"),
    ("stillbirths_low", "Stillbirths: 95% interval from", rate_sql("stillbirths", "total_deliveries", "low"), ".1f"),
    ("stillbirths_high", "Stillbirths: 95% interval to", rate_sql("stillbirths", "total_deliveries", "high"), ".1f"),
    ("low_birth_weight_per_100", "Low birth weight per 100 live births", per_100("birth_weight_less_2500g"), ".1f"),
    ("preterm_per_100", "Preterm per 100 live births", per_100("preterm_births_28_32w + preterm_births_32_37w"), ".1f"),
    ("apgar_under_7_per_100", "Apgar under 7 per 100 live births", per_100("apgar_less_7_at_5min"), ".1f"),
]

# This turns the five causes into rows, one per facility, month and cause, so the causes chart takes
# the same filters as everything else.
CAUSES_SQL = "\nUNION ALL\n".join(
    "SELECT facility_id, name, tier, district, province, month, quarter, full_quarter, "
    f"'{label}' AS cause, {column} AS deaths FROM bulletin.facility_months"
    for column, label in CAUSES.items()
)

# The tables below come from the bulletin as they are, with each facility's
# place beside them, so the level, province and district filters work on them.
FUNNEL_SQL = """
SELECT d.facility_id, d.name, d.tier, d.district, f.province,
       d.live_births, d.newborn_deaths, d.rate, d.level_rate, d.position
FROM bulletin.funnel_deaths AS d
LEFT JOIN checked.facilities AS f USING (facility_id)
"""
COMPLETENESS_SQL = """
SELECT f.facility_id, f.facility_name AS name, f.tier_level AS tier, f.district, f.province,
       g.hmis_reporting_completeness AS completeness
FROM checked.governance AS g
JOIN checked.facilities AS f USING (facility_id)
"""
NAMES_SQL = """
SELECT r.facility_id, r.name_as_filed, r.tier, r.shown_as, f.district, f.province
FROM bulletin.name_repairs AS r
LEFT JOIN checked.facilities AS f USING (facility_id)
"""
QUERIES_SQL = """
SELECT q.facility_id, f.facility_name AS name, f.tier_level AS tier, f.district, f.province,
       q.reporting_month, q.checks, q.problems, q.lines
FROM bulletin.query_list AS q
LEFT JOIN checked.facilities AS f USING (facility_id)
"""

# Each dataset has a short key. After it come its schema, its name, its SQL (or None when it is a plain table)
# and its saved metrics.
DATASETS: dict[str, tuple[str, str, str | None, list[tuple[str, str, str, str]]]] = {
    "months": ("bulletin", "facility_months", None, MONTH_METRICS),
    "causes": ("bulletin", "causes_by_month", CAUSES_SQL, [("deaths", "Newborn deaths", "SUM(deaths)", ",d")]),
    "funnel": ("bulletin", "funnel_deaths_by_place", FUNNEL_SQL, []),
    "checks": ("checked", "checks", None, []),
    "withheld": ("bulletin", "withheld_months", None, []),
    "completeness": ("checked", "completeness_by_facility", COMPLETENESS_SQL, []),
    "names": ("bulletin", "name_repairs_by_place", NAMES_SQL, []),
    "queries": ("bulletin", "query_list_by_place", QUERIES_SQL, []),
}


# These functions build the settings of each kind of chart, in the form Superset stores them.


def big_number(metric: str, number_format: str, unit: str) -> dict[str, Any]:
    """Show one number with its unit under it. The unit stays out of the title, because Superset
    sizes the number to the space the title leaves: a title that wraps on a small laptop would
    shrink its number beside the others."""
    return {
        "viz_type": "big_number_total",
        "metric": metric,
        "y_axis_format": number_format,
        "header_font_size": 0.3,
        "subtitle": unit,
        "subtitle_font_size": 0.125,
        "adhoc_filters": [],
    }


def bars(
    x: str,
    metric: str,
    series: str | None = None,
    where: list[dict[str, Any]] | None = None,
    horizontal: bool = False,
) -> dict[str, Any]:
    """Show a count as bars, one for each thing on the axis, or one for each series beside it."""

    form: dict[str, Any] = {
        "viz_type": "echarts_timeseries_bar",
        "x_axis": x,
        "metrics": [metric],
        "groupby": [series] if series else [],
        "adhoc_filters": where or [],
        "orientation": "horizontal" if horizontal else "vertical",
        "row_limit": 1000,
        "show_legend": bool(series),
        "legendOrientation": "top",
        "show_value": True,
        "rich_tooltip": True,
        "y_axis_format": ",d",
        "truncateYAxis": False,
        # Name every bar: left to itself, Superset drops names on a small screen.
        "xAxisLabelInterval": "0",
    }
    # The largest comes first, and with several series that means the largest sum. A horizontal
    # chart draws its first bar at the bottom, so there that means sorting smallest first.
    form.update(x_axis_sort="sum" if series else metric, x_axis_sort_asc=horizontal)
    return form


def monthly_line(metric: str) -> dict[str, Any]:
    """Show a rate as a line, month by month."""
    return {
        "viz_type": "echarts_timeseries_line",
        "x_axis": "month",
        "time_grain_sqla": "P1M",
        "metrics": [metric],
        "groupby": [],
        "adhoc_filters": [],
        "row_limit": 1000,
        # A month held back stays a gap in the line instead of being bridged,
        # so the line never claims a month nobody could count.
        "resample_rule": "1MS",
        "resample_method": "asfreq",
        "show_legend": False,
        "rich_tooltip": True,
        "markerEnabled": True,
        "markerSize": 6,
        "y_axis_format": ".1f",
        # The label puts the month over its year, so every month's label fits on a small screen.
        "x_axis_time_format": "%b\n%Y",
        "truncateYAxis": False,
    }


def summary_table(
    groupby: list[str], metrics: list[str], sort_by: str, totals: bool = True, page: int = 0
) -> dict[str, Any]:
    """Show one line for each level or facility, added up by Superset from the rows the filters pick."""
    return {
        "viz_type": "table",
        "query_mode": "aggregate",
        "groupby": groupby,
        "metrics": metrics,
        "all_columns": [],
        "percent_metrics": [],
        "timeseries_limit_metric": sort_by,
        "order_desc": True,
        "show_totals": totals,
        "row_limit": 1000,
        "page_length": page,
        "include_search": page > 0,
        "show_cell_bars": False,
        "adhoc_filters": [],
    }


def row_table(
    columns: list[str],
    *order_by: str,
    page: int = 0,
    counts: tuple[str, ...] = (),
    rates: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Show the rows as stored, sorted by the columns given. A leading "-" sorts largest first."""
    return {
        "viz_type": "table",
        "query_mode": "raw",
        "all_columns": columns,
        "order_by_cols": [json.dumps([c.lstrip("-"), not c.startswith("-")]) for c in order_by],
        "groupby": [],
        "metrics": [],
        "percent_metrics": [],
        "row_limit": 1000,
        "page_length": page,
        "include_search": page > 0,
        "show_cell_bars": False,
        "adhoc_filters": [],
        # Counts get a thousands comma and rates one decimal, as in the bulletin;
        # everything else shows as stored.
        "column_config": {c: {"d3NumberFormat": ",d"} for c in counts} | {c: {"d3NumberFormat": ".1f"} for c in rates},
    }


def only(column: str, values: list[str]) -> dict[str, Any]:
    """Write a fixed WHERE clause for one chart."""
    return {
        "expressionType": "SIMPLE",
        "subject": column,
        "operator": "IN",
        "comparator": values,
        "clause": "WHERE",
        "isExtra": False,
        "isNew": False,
    }


def funnel_words(facts: dict[str, Any]) -> tuple[str, list[str]]:
    """Choose the note and the columns for the table that sets each facility against its level.

    When facilities differ by more than chance, the lines are too narrow to judge anyone by, and the
    bulletin names nobody (bulletin.finding_funnel). So this table then leaves out the column that
    says who is outside them."""
    columns = ["name", "tier", "district", "live_births", "newborn_deaths", "rate", "level_rate"]
    if facts["deaths dispersion"]["lines too narrow"]:
        note = (
            "Figure 3.3 in the bulletin, as a table. Facilities differ by more than chance makes them differ, so the "
            "lines are too narrow to judge anyone by, and this table doesn't say who is outside them."
        )
        return note, columns
    note = (
        "Figure 3.3 in the bulletin, as a table. Outside its level's alert lines is worth a question, not a conclusion."
    )
    return note, [*columns, "position"]


def questions_note(facts: dict[str, Any]) -> str:
    """Say what the list of held reports is for. When the month labels look slipped, every facility is
    on it for the same reason, and that is one question for whoever made the export."""
    if facts["month labels look slipped"] and facts["month labels read"] == "as-filed":
        return (
            "The month labels look slipped. If they did, this is one fault in the export, so ask whoever made it "
            "before you write to any district."
        )
    return "One line per facility and month: what failed, and what to ask."


# This part places the charts on the dashboard's two pages.


class Layout:
    """This builds the layout Superset stores as position_json: two tabs of rows, each row 12 columns wide."""

    def __init__(self, title: str) -> None:
        self.nodes: dict[str, Any] = {
            "DASHBOARD_VERSION_KEY": "v2",
            "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["TABS-main"]},
            "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": [], "parents": ["ROOT_ID"]},
            "TABS-main": {"type": "TABS", "id": "TABS-main", "children": [], "parents": ["ROOT_ID"], "meta": {}},
            "HEADER_ID": {"type": "HEADER", "id": "HEADER_ID", "meta": {"text": title}},
        }
        self.tab_of: dict[int, str] = {}
        self.box_of: dict[int, str] = {}
        self.count = 0

    def tab(self, key: str, text: str) -> str:
        """Start a page of the dashboard, as a tab."""
        tab_id = f"TAB-{key}"
        self.nodes[tab_id] = {
            "type": "TAB",
            "id": tab_id,
            "children": [],
            "parents": ["ROOT_ID", "TABS-main"],
            "meta": {"text": text, "defaultText": text, "placeholder": text},
        }
        self.nodes["TABS-main"]["children"].append(tab_id)
        return tab_id

    def add(self, kind: str, meta: dict[str, Any], parents: list[str]) -> str:
        """Put one piece on the page, inside the last of its parents."""
        self.count += 1
        node_id = f"{kind}-{self.count}"
        self.nodes[node_id] = {"type": kind, "id": node_id, "children": [], "parents": parents, "meta": meta}
        self.nodes[parents[-1]]["children"].append(node_id)
        return node_id

    def inside(self, node_id: str) -> list[str]:
        """List the parents of a piece placed inside this one, which is how Superset nests its layout."""
        return [*self.nodes[node_id]["parents"], node_id]

    def row(self, tab_id: str, *items: tuple[Any, int, int]) -> None:
        """Items are (a chart or a Markdown text, width out of 12, height).

        Each chart sits in a box of its own, with its note in a small text box
        straight under it. I meant to use Superset's own chart description for
        the note, but 6.1.0 doesn't draw it on the dashboard."""
        if sum(width for _, width, _ in items) > 12:
            raise ValueError("a dashboard row is 12 columns wide")
        # Notes side by side share one height, so their boxes line up.
        notes = [note_height(thing.description, width) for thing, width, _ in items if not isinstance(thing, str)]
        row_id = self.add("ROW", {"background": "BACKGROUND_TRANSPARENT"}, ["ROOT_ID", "TABS-main", tab_id])
        for thing, width, height in items:
            if isinstance(thing, str):
                self.add("MARKDOWN", {"code": thing, "width": width, "height": height}, self.inside(row_id))
                continue
            # The box carries the chart's title, because Superset shows it when
            # someone asks which charts a filter applies to.
            about = {"width": width, "background": "BACKGROUND_TRANSPARENT", "text": thing.slice_name}
            box = self.add("COLUMN", about, self.inside(row_id))
            meta = {"chartId": thing.id, "sliceName": thing.slice_name, "uuid": str(thing.uuid)}
            self.add("CHART", {**meta, "width": width, "height": height}, self.inside(box))
            self.tab_of[thing.id], self.box_of[thing.id] = tab_id, box
            self.add("MARKDOWN", {"code": thing.description, "width": width, "height": max(notes)}, self.inside(box))


def note_height(text: str, width: int) -> int:
    """Work out how many grid rows (8 pixels each) a note needs at its width, so it never needs a
    scrollbar. Assumption: a grid column is about 59 pixels wide in a window of 1,024 pixels, the
    narrowest I size the boxes for; a character is about 7.5 pixels and a line 22, and the box takes
    32 at the sides and 44 above and below."""
    lines = len(textwrap.wrap(text, int((width * 59 - 32) / 7.5)))
    return -(-(lines * 22 + 44) // 8)


def select_filter(
    key: str,
    name: str,
    dataset_id: int,
    column: str,
    in_scope: list[int],
    layout: Layout,
    default: str | None = None,
    parent: str | None = None,
    prefilter: str | None = None,
) -> dict[str, Any]:
    """Describe one filter, for the charts listed. I list them by hand, because some charts show
    more than one quarter on purpose, and where a table has no such column Superset would ignore the
    filter without saying so.

    I name the boxes the charts sit in, not the charts' own numbers. When
    someone saves a copy with its charts, Superset numbers the charts afresh but
    keeps the boxes, so the copy's filters still reach the right ones."""
    mask: dict[str, Any] = {"extraFormData": {}, "filterState": {}, "ownState": {}}
    if default is not None:
        mask = {
            "extraFormData": {"filters": [{"col": column, "op": "IN", "val": [default]}]},
            "filterState": {"value": [default], "label": default, "validateStatus": False},
            "ownState": {},
        }
    offered = []
    if prefilter:
        offered = [
            {
                "expressionType": "SQL",
                "sqlExpression": prefilter,
                "clause": "WHERE",
                "subject": None,
                "operator": None,
                "comparator": None,
                "isExtra": False,
                "isNew": False,
                "filterOptionName": f"prefilter_{key}",
            }
        ]
    return {
        "id": f"NATIVE_FILTER-{key}",
        "name": name,
        "filterType": "filter_select",
        "type": "NATIVE_FILTER",
        "description": "",
        "targets": [{"datasetId": dataset_id, "column": {"name": column}}],
        "controlValues": {
            # A filter with a default always has a value: the quarter can be
            # changed but never left empty, or the figures would add up
            # several quarters.
            "enableEmptyFilter": default is not None,
            "defaultToFirstItem": False,
            "multiSelect": default is None,
            "searchAllOptions": False,
            "inverseSelection": False,
            "sortAscending": True,
        },
        "defaultDataMask": mask,
        "cascadeParentIds": [f"NATIVE_FILTER-{parent}"] if parent else [],
        "scope": {"rootPath": [layout.box_of[c] for c in in_scope], "excluded": []},
        "chartsInScope": in_scope,
        "tabsInScope": sorted({layout.tab_of[c] for c in in_scope}),
        # Only the values the prefilter allows are offered in the list.
        "adhoc_filters": offered,
        "time_range": "No filter",
    }


# From here on the script creates everything in Superset, or updates what an earlier start created.


def build() -> None:
    """Create or update everything in Superset, in the order each thing depends on the last: the
    database, the datasets, the charts, the layout, the filters, and then the dashboard itself."""
    from sqlalchemy import text
    from superset import db, security_manager
    from superset.connectors.sqla.models import SqlaTable, SqlMetric
    from superset.models.core import Database
    from superset.models.dashboard import Dashboard
    from superset.models.slice import Slice

    admin = security_manager.find_user(username=os.environ.get("MNH_SUPERSET_ADMIN", "admin"))
    if admin is None:
        raise SystemExit("No admin user yet: run `superset fab create-admin` first (start.sh does).")

    # The database's address comes from MNH_SUPERSET_DB_URI when it's set, so the password comes
    # from the environment and never from this file.
    database = db.session.query(Database).filter_by(database_name=DATABASE_NAME).one_or_none()
    uri = os.environ.get("MNH_SUPERSET_DB_URI")
    if database is None:
        if not uri:
            raise SystemExit("Set MNH_SUPERSET_DB_URI to the bulletin's PostgreSQL (compose.yaml does).")
        database = Database(database_name=DATABASE_NAME)
        db.session.add(database)
    if uri:
        database.set_sqlalchemy_uri(uri)
    database.expose_in_sqllab = True
    db.session.flush()

    with database.get_sqla_engine() as engine, engine.connect() as conn:
        facts = {k: json.loads(v) for k, v in conn.execute(text("SELECT name, value FROM bulletin.facts")).all()}
        ranked = [row[0] for row in conn.execute(text("SELECT cause FROM bulletin.causes ORDER BY deaths DESC"))]
        tops = conn.execute(
            text("SELECT count(*) FROM bulletin.causes WHERE deaths = (SELECT max(deaths) FROM bulletin.causes)")
        ).scalar()
    causes = set(ranked)
    # The note about "other causes" is printed only when that group really is the largest, on its own.
    other_leads = bool(ranked) and ranked[0] == "Other causes" and tops == 1
    if causes != set(CAUSES.values()):
        raise SystemExit(f"bulletin.causes names {sorted(causes)}, not the causes this dashboard names.")
    quarter, previous = facts["quarter"], facts["previous"]
    funnel_note, funnel_columns = funnel_words(facts)

    def find(model: Any, kind: str, key: str, **same_name: Any) -> Any:
        """Find what the last build made, or failing that an object with the same name, or else make
        a new one."""
        found = db.session.query(model).filter_by(uuid=uid(kind, key)).one_or_none()
        if found is None and same_name:
            found = db.session.query(model).filter_by(**same_name).one_or_none()
        if found is None:
            found = model()
            db.session.add(found)
        found.uuid = uid(kind, key)
        return found

    datasets: dict[str, Any] = {}
    for key, (schema, name, sql, metrics) in DATASETS.items():
        t = find(SqlaTable, "dataset", key, database_id=database.id, schema=schema, table_name=name)
        t.table_name, t.schema, t.database, t.sql = name, schema, database, sql
        t.owners = [admin]
        t.is_managed_externally = True
        db.session.flush()
        t.fetch_metadata()
        for col in t.columns:
            col.verbose_name = COLUMN_LABELS.get(col.column_name) or col.verbose_name
        if "month" in {col.column_name for col in t.columns} and key in ("months", "causes"):
            t.main_dttm_col = "month"
        have = {m.metric_name: m for m in t.metrics}
        for metric_name, heading, expression, number_format in metrics:
            m = have.get(metric_name)
            if m is None:
                m = SqlMetric(metric_name=metric_name)
                t.metrics.append(m)
            m.verbose_name, m.expression, m.d3format = heading, expression, number_format
        datasets[key] = t
    db.session.flush()

    q_span, prev_span = span(quarter), span(previous)
    # Each rate is shown with its interval and the counts it rests on. The number of facilities
    # stays out: it would push the last column off a small laptop's screen, and the list of
    # facilities below shows it.
    rates = [m[0] for m in MONTH_METRICS[1:11]]
    at_risk = ["low_birth_weight_per_100", "preterm_per_100", "apgar_under_7_per_100"]
    # Each chart has a short key. After it come its dataset, its title, a note for the reader and its form. The
    # titles are the bulletin's, shortened on the three number tiles, and each note says which figure or table the
    # chart matches.
    charts: dict[str, tuple[str, str, str, dict[str, Any]]] = {
        "deliveries": (
            "months",
            "Deliveries",
            "In the quarter and places the filters pick.",
            big_number("deliveries", ",d", "recorded in facilities"),
        ),
        "deaths": (
            "months",
            "Newborn deaths",
            "As facilities recorded them: not the national newborn mortality rate, which a household survey measures.",
            big_number("deaths_per_1000", ".1f", "per 1,000 live births"),
        ),
        "stillbirths": (
            "months",
            "Stillbirths",
            "As facilities recorded them.",
            big_number("stillbirths_per_1000", ".1f", "per 1,000 births"),
        ),
        "rates": (
            "months",
            "Newborn deaths and stillbirths per 1,000, by level",
            "Figure 3.1 in the bulletin. A small slice's rate swings by chance: read its 95% interval as well.",
            summary_table(["tier"], rates, "live_births"),
        ),
        "by_level": (
            "months",
            "Deliveries by level",
            f"Table 2.2 in the bulletin: {prev_span} against {q_span}, whatever quarter the filter picks.",
            # I draw this one sideways, so the two quarters' values never run into each other.
            bars("tier", "deliveries", "quarter", [only("quarter", [previous, quarter])], horizontal=True),
        ),
        "top": (
            "months",
            "Facilities by deliveries, most first",
            "Table 2.1 in the bulletin shows the first ten. Here the list follows the quarter and places the "
            "filters pick.",
            summary_table(["name", "tier", "district"], ["deliveries"], "deliveries", totals=False, page=10),
        ),
        "trend": (
            "months",
            "Newborn deaths per 1,000 live births, month by month",
            "Figure 3.2 in the bulletin. Every month that could be counted; a gap is a month held back.",
            monthly_line("deaths_per_1000"),
        ),
        "funnel": (
            "funnel",
            f"Each facility against others of its level, {q_span}",
            funnel_note,
            row_table(
                funnel_columns,
                "-rate",
                page=10,
                counts=("live_births", "newborn_deaths"),
                rates=("rate", "level_rate"),
            ),
        ),
        "causes": (
            "causes",
            "Causes of newborn deaths",
            "Table 3.1 in the bulletin."
            + (" Other causes is the largest group, so every other share depends on it." if other_leads else ""),
            bars("cause", "deaths", horizontal=True),
        ),
        "at_risk": (
            "months",
            "Low birth weight, early birth and low Apgar score, per 100 live births",
            "Table 3.2 in the bulletin. Newborn complications only: no file holds maternal complications.",
            summary_table(["tier"], at_risk, "preterm_per_100"),
        ),
        "checks": (
            "checks",
            "What the checks found",
            "A hard check on the monthly file holds its rows back from the bulletin. The others leave rows in and ask.",
            row_table(
                ["check", "title", "severity", "table", "checked", "failed", "result"],
                "check",
                counts=("checked", "failed"),
            ),
        ),
        "withheld": (
            "withheld",
            "Months held back",
            "Months the bulletin can't count, and why.",
            row_table(["month", "rows", "facilities_reporting", "why"], "month"),
        ),
        "names": (
            "names",
            "Facility names shown with their level",
            "Names that suggest a different level from the one filed. The bulletin trusts the level.",
            row_table(["name_as_filed", "tier", "shown_as", "district"], "district", "name_as_filed", page=10),
        ),
        "queries": (
            "queries",
            "Questions to send back to districts",
            questions_note(facts),
            row_table(
                ["district", "name", "tier", "reporting_month", "checks", "problems"],
                "district",
                "name",
                "reporting_month",
                page=10,
            ),
        ),
        "completeness": (
            "completeness",
            "Facilities by completeness score, as supplied",
            "Table 4.1 in the bulletin, lowest first. Nothing says which reports or which period the score covers.",
            row_table(["name", "tier", "district", "completeness"], "completeness", "name", page=10),
        ),
    }

    slices: dict[str, Any] = {}
    for key, (dataset_key, title, note, form) in charts.items():
        t = datasets[dataset_key]
        s = find(Slice, "chart", key)
        s.slice_name, s.viz_type, s.description = title, form["viz_type"], note
        s.datasource_type, s.datasource_id = "table", t.id
        s.params = json.dumps({**form, "datasource": f"{t.id}__table"})
        s.query_context = None
        s.owners = [admin]
        s.is_managed_externally = True
        slices[key] = s
    db.session.flush()

    # The words are the bulletin's (bulletin.proto_line), so the two always say the same about their data.
    built = {"sample": "sample data", "example": "made-up example data"}.get(facts["files read"], "HMIS exports")
    reading = (
        f"**Prototype built from {built} for a technical exercise. Not a Ministry of Health publication.**\n\n"
        "Every figure here is added up from the same rows as the quarterly bulletin, after the same checks, so "
        "with only the quarter picked the two agree number for number. Pick a quarter, a level, a province or a "
        "district with the filters. Only quarters with all three months counted can be picked, as in the "
        "bulletin.\n\n"
        "- Rates are as facilities recorded them, not national rates.\n"
        "- A small slice's rate swings by chance, so read its 95% interval as well as the rate.\n"
        "- Levels differ in how sick their newborns are: compare a level with itself over time, and a "
        "facility with others of its level."
    )
    caveats = facts.get("before you use these figures", [])
    reading_rows = 31
    if caveats:
        # These are the warnings on the bulletin's first page, word for word. A figure copied from here needs them too.
        reading += "\n\n**Before you use these figures**\n\n" + "\n".join(f"- {c}" for c in caveats)
        reading_rows += 6 + sum(note_height(c, 12) - 4 for c in caveats)
    quality = (
        f"**For the team that compiles the bulletin. Prototype built from {built}.**\n\n"
        "What the checks found in the files, the months held back and why, the names shown differently from "
        "how they were filed, and the questions to send back to districts before the bulletin goes out. The "
        "level, province and district filters work here too.\n\n"
        "**To change a chart,** open the ... menu at the top, choose *Save as*, tick *also copy (duplicate) "
        "charts*, and edit your copy. This original is rebuilt from code at every start, so it can't be edited."
    )

    layout = Layout(DASHBOARD_TITLE)
    page1 = layout.tab("quarter", "This quarter")
    layout.row(page1, (reading, 12, reading_rows))
    layout.row(page1, (slices["deliveries"], 4, 26), (slices["deaths"], 4, 26), (slices["stillbirths"], 4, 26))
    layout.row(page1, (slices["rates"], 12, 46))
    layout.row(page1, (slices["by_level"], 6, 60), (slices["top"], 6, 60))
    layout.row(page1, (slices["trend"], 6, 52), (slices["causes"], 6, 52))
    layout.row(page1, (slices["funnel"], 12, 64))
    layout.row(page1, (slices["at_risk"], 12, 34))
    page2 = layout.tab("quality", "Data quality")
    layout.row(page2, (quality, 12, 26))
    layout.row(page2, (slices["checks"], 12, 90))
    layout.row(page2, (slices["withheld"], 5, 42), (slices["names"], 7, 42))
    layout.row(page2, (slices["queries"], 7, 72), (slices["completeness"], 5, 72))

    ids = {key: s.id for key, s in slices.items()}
    on_months = [ids[k] for k in ("deliveries", "deaths", "stillbirths", "rates", "by_level", "top", "trend")]
    on_months += [ids["causes"], ids["at_risk"]]
    # The quarter filter leaves out the charts that show more than one quarter
    # on purpose, and the bulletin's own tables, which are fixed to its quarter.
    one_quarter = [ids[k] for k in ("deliveries", "deaths", "stillbirths", "rates", "top", "causes", "at_risk")]
    with_place = on_months + [ids[k] for k in ("funnel", "completeness", "names", "queries")]
    months_id = datasets["months"].id
    filters = [
        select_filter(
            "quarter",
            "Quarter",
            months_id,
            "quarter",
            one_quarter,
            layout,
            default=quarter,
            prefilter="full_quarter",
        ),
        select_filter("level", "Level", months_id, "tier", with_place, layout),
        select_filter("province", "Province", months_id, "province", with_place, layout),
        select_filter("district", "District", months_id, "district", with_place, layout, parent="province"),
    ]
    metadata = {
        "native_filter_configuration": filters,
        # These are the bulletin's colours, by series name and by heading.
        "label_colors": {
            quarter: THIS_QUARTER,
            previous: QUARTER_BEFORE,
            "deaths_per_1000": THIS_QUARTER,
            "Newborn deaths per 1,000 live births": THIS_QUARTER,
            "deaths": THIS_QUARTER,
            "Newborn deaths": THIS_QUARTER,
        },
        "cross_filters_enabled": False,
        "refresh_frequency": 0,
        "timed_refresh_immune_slices": [],
        "default_filters": "{}",
    }

    dashboard = find(Dashboard, "dashboard", "main", slug=DASHBOARD_SLUG)
    dashboard.dashboard_title, dashboard.slug = DASHBOARD_TITLE, DASHBOARD_SLUG
    dashboard.position_json = json.dumps(layout.nodes)
    dashboard.json_metadata = json.dumps(metadata)
    dashboard.published = True
    dashboard.owners = [admin]
    dashboard.is_managed_externally = True
    dashboard.slices = list(slices.values())
    db.session.commit()
    print(
        f"Built '{DASHBOARD_TITLE}' for {quarter} against {previous}: {len(datasets)} datasets, "
        f"{len(slices)} charts, {len(filters)} filters, at /superset/dashboard/{DASHBOARD_SLUG}/"
    )


if __name__ == "__main__":
    from superset.app import create_app

    with create_app().app_context():
        build()
