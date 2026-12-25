"""These tests cover the one command, and the PostgreSQL load behind it."""

import json
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import create_engine, text

from mnh_bulletin import cli, load, pipeline
from tests.helpers import text_of


def test_the_command_writes_the_tables(made_up_dir: Path, tmp_path: Path, monkeypatch, capsys):
    monkeypatch.delenv(load.DATABASE_URL_ENV, raising=False)
    assert cli.main(["run", "--data", str(made_up_dir), "--out", str(tmp_path / "out")]) == 0
    said = capsys.readouterr().out
    assert "Bulletin quarter 2024 Q3, compared with 2024 Q2." in said
    assert "PostgreSQL" not in said
    assert (tmp_path / "out" / "run.json").exists()


def test_a_missing_file_stops_the_command(tmp_path: Path, capsys):
    assert cli.main(["run", "--data", str(tmp_path), "--out", str(tmp_path / "out")]) == 2
    assert "Stopped: Not in" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("deaths per 1,000", "deaths_per_1000"),
        ("change %", "change_pct"),
        ("near-tie with next", "near_tie_with_next"),
        ("2024 Q3", "2024_q3"),
        ("???", "value"),
    ],
)
def test_column_names_become_plain_sql_names(name, expected):
    assert load.sql_name(name) == expected


def test_frames_are_made_ready_for_postgresql():
    frame = pd.DataFrame(
        {
            "month": pd.PeriodIndex(["2024-04", None], freq="M"),
            "tier": pd.Categorical(["District", None]),
            "deaths per 1,000": [1.5, 2.0],
        },
        index=pd.Index([2, 3], name="line"),
    )
    ready = load.db_ready(frame)
    assert list(ready.columns) == ["line", "month", "tier", "deaths_per_1000"]
    assert ready["month"].iloc[0] == "2024-04" and pd.isna(ready["month"].iloc[1])
    assert ready["tier"].iloc[0] == "District" and pd.isna(ready["tier"].iloc[1])
    plain = load.db_ready(pd.DataFrame({"a": [1]}, index=[7]))
    assert list(plain.columns) == ["a"] and list(plain.index) == [0]


@pytest.mark.db
def test_a_run_loads_into_three_schemas_and_a_rerun_replaces_it(made_up_dir: Path, db_url: str):
    layers = pipeline.database_tables(pipeline.run(made_up_dir))
    first = load.write(layers, db_url)
    second = load.write(layers, db_url)
    assert first == second
    engine = create_engine(db_url)
    with engine.connect() as conn:
        rows = conn.execute(text("select count(*) from bulletin.top_ten")).scalar_one()
        held = conn.execute(text("select count(*) from checked.annex where treatment like 'held back%'")).scalar_one()
        schemas = set(conn.execute(text("select schema_name from information_schema.schemata")).scalars())
    engine.dispose()
    assert rows == 6 and held == 18  # That is 12 doubled January rows and 6 missing Februaries.
    assert {"raw", "checked", "bulletin"} <= schemas


@pytest.mark.db
def test_the_command_loads_when_given_a_database(made_up_dir: Path, tmp_path: Path, db_url: str, monkeypatch, capsys):
    command = ["run", "--data", str(made_up_dir), "--out", str(tmp_path), "--db", db_url]
    monkeypatch.delenv(load.READER_PASSWORD_ENV, raising=False)
    assert cli.main(command) == 0
    said = capsys.readouterr().out
    assert "tables to PostgreSQL" in said and load.READER not in said
    # Given a password for it, the load also lets the dashboard's account in.
    monkeypatch.setenv(load.READER_PASSWORD_ENV, "test-only")
    assert cli.main(command) == 0
    assert f"{load.READER}, can read them and change nothing" in capsys.readouterr().out


def test_the_dashboard_gets_the_warnings_the_bulletin_prints(made_up_dir: Path, tmp_path: Path):
    """The figures can be copied from either, so both have to carry the same warnings."""
    assert cli.main(["run", "--data", str(made_up_dir), "--out", str(tmp_path)]) == 0
    facts = json.loads((tmp_path / "run.json").read_text(encoding="utf-8"))["facts"]
    page = text_of((tmp_path / "bulletin.html").read_text(encoding="utf-8")).replace("\u00a0", " ")
    warnings = facts["before you use these figures"]
    assert len(warnings) == 2 and all(w.replace("\u00a0", " ") in page for w in warnings)
