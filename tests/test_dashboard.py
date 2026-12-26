"""These tests hold the Superset dashboard's figures to the bulletin's.

The dashboard tells its readers that, with only the quarter picked, its figures
agree with the bulletin number for number. These tests hold it to that, by
running its own SQL against the tables a run loads. They connect as the account
Superset uses, so they also show that it can read all it needs and change
nothing. They need PostgreSQL, but not Superset.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest
from sqlalchemy import Connection, create_engine, make_url, text
from sqlalchemy.exc import ProgrammingError

from mnh_bulletin import load, metrics, pipeline

SCRIPT = Path(__file__).resolve().parents[1] / "superset" / "build_dashboard.py"

# This made-up password has the characters that break SQL pasted together by hand.
PASSWORD = "the reader's 100% test"


@pytest.fixture(scope="module")
def dashboard() -> ModuleType:
    """Load the script that builds the dashboard, as a module. It imports Superset only when it
    builds, so its SQL can be read without Superset."""
    spec = importlib.util.spec_from_file_location("build_dashboard", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def run(made_up_dir: Path) -> pipeline.Run:
    return pipeline.run(made_up_dir)


@pytest.fixture(scope="module")
def reader(run: pipeline.Run, db_url: str) -> Iterator[Connection]:
    """Connect to the database as Superset does, after two loads: the second replaces every table
    and the password, so the rights must have been given again."""
    layers = pipeline.database_tables(run)
    load.write(layers, db_url, reader_password="an older password")
    load.write(layers, db_url, reader_password=PASSWORD)
    engine = create_engine(make_url(db_url).set(username=load.READER, password=PASSWORD))
    with engine.connect() as conn:
        yield conn
    engine.dispose()


def as_shown(value: float, number_format: str) -> str:
    """Write a figure as its reader sees it. I compare these, not the bare numbers, because the
    bulletin's tables hold rates already rounded to one decimal."""
    return format(int(value) if number_format == ",d" else float(value), number_format)


@pytest.mark.db
def test_with_only_the_quarter_picked_the_dashboard_gives_the_bulletins_figures(reader, dashboard, run):
    columns = ", ".join(f"{expression} AS {name}" for name, _, expression, _ in dashboard.MONTH_METRICS)
    rows = reader.execute(
        text(
            f"SELECT COALESCE(tier, 'All tiers') AS tier, {columns} FROM bulletin.facility_months "
            "WHERE quarter = :quarter GROUP BY ROLLUP (tier)"
        ),
        {"quarter": run.quarter},
    ).mappings()
    shown = {row["tier"]: row for row in rows}

    bulletin = (
        run.tables["newborn_rates"].merge(run.tables["at_risk"], on="tier").rename(columns={"births": "deliveries"})
    )
    bulletin.columns = [load.sql_name(c) for c in bulletin.columns]
    assert set(shown) == set(bulletin["tier"])
    formats = {name: number_format for name, _, _, number_format in dashboard.MONTH_METRICS}
    assert set(formats) == set(bulletin.columns) - {"tier"}  # Every saved metric has its figure in the bulletin.
    for expected in bulletin.to_dict("records"):
        tier = expected["tier"]
        for name, number_format in formats.items():
            assert as_shown(shown[tier][name], number_format) == as_shown(expected[name], number_format), (tier, name)


@pytest.mark.db
@pytest.mark.parametrize(("deaths", "births"), [(0, 40), (1, 40), (5, 300), (64, 1000)])
def test_a_small_slice_gets_the_interval_the_pipeline_would_give_it(reader, dashboard, deaths, births):
    low, high = (dashboard.rate_sql("deaths", "births", end) for end in ("low", "high"))
    row = reader.execute(
        text(
            f"SELECT {low} AS low, {high} AS high "
            "FROM (VALUES (CAST(:deaths AS integer), CAST(:births AS integer))) AS slice (deaths, births)"
        ),
        {"deaths": deaths, "births": births},
    ).one()
    expected = [1000 * end / births for end in metrics.byar_interval(deaths)]
    assert [float(row.low), float(row.high)] == pytest.approx(expected)


@pytest.mark.db
def test_supersets_account_can_read_every_dataset(reader, dashboard):
    for schema, name, query, _ in dashboard.DATASETS.values():
        source = f"({query}) AS dataset" if query else f"{schema}.{name}"
        assert reader.execute(text(f"SELECT count(*) FROM {source}")).scalar_one() >= 1, name
    assert reader.execute(text("SELECT count(*) FROM raw.inputs")).scalar_one() == 5


@pytest.mark.db
@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE bulletin.facility_months SET newborn_deaths = 0",
        "DELETE FROM checked.facilities",
        "INSERT INTO bulletin.facts (name, value) VALUES ('quarter', '\"2030 Q1\"')",
        "DROP TABLE bulletin.newborn_rates",
        "CREATE TABLE bulletin.extra (n integer)",
        # The raw files stay shut too: they are the exports before any check.
        "SELECT * FROM raw.clinical_neonatal",
    ],
)
def test_supersets_account_can_change_nothing(reader, statement):
    with pytest.raises(ProgrammingError, match="permission denied|must be owner"):
        reader.execute(text(statement))
    reader.rollback()


def test_the_dashboard_names_nobody_when_the_lines_are_too_narrow(dashboard, run):
    """The bulletin names nobody then, so the table beside it can't either."""
    assert "position" in dashboard.funnel_words(run.facts)[1]
    narrow = {**run.facts, "deaths dispersion": {**run.facts["deaths dispersion"], "lines too narrow": True}}
    note, columns = dashboard.funnel_words(narrow)
    assert "position" not in columns and "too narrow to judge anyone by" in note


def test_slipped_labels_are_one_question_for_whoever_made_the_export(dashboard, run):
    """Every facility would be on the list for the same reason, so nobody should write to thirty districts first."""
    assert dashboard.questions_note(run.facts).startswith("One line per facility and month")
    slipped = {**run.facts, "month labels look slipped": True}
    assert "ask whoever made it before you write to any district" in dashboard.questions_note(slipped)
    assert "ask whoever" not in dashboard.questions_note({**slipped, "month labels read": "in-order"})
