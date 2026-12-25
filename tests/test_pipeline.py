"""These tests do a whole run on the made-up exports, and check what it computes, writes and would load."""

import json
from pathlib import Path

import pytest

from mnh_bulletin import pipeline, prepare
from mnh_bulletin.schema import SCHEMA


@pytest.fixture(scope="module")
def run(made_up_dir: Path) -> pipeline.Run:
    return pipeline.run(made_up_dir)


def test_the_quarter_is_computed_from_the_usable_months(run):
    assert (run.quarter, run.previous) == ("2024 Q3", "2024 Q2")
    # January is doubled and February missing, so both are held back; March is clean.
    assert run.facts["usable months"][0] == "2024-03"


def test_the_planted_problems_are_handled(run):
    assert run.facts["held back rows"] == 12  # Six facilities have two January rows each.
    assert len(run.tables["query_list"]) == 12  # That is six doubled Januaries and six missing Februaries.
    assert run.facts["names repaired"] == 1
    assert run.tables["name_repairs"]["facility_id"].tolist() == ["MUS005"]
    places = run.treated[run.treated["treatment"] == prepare.REPAIR_PLACE]
    assert "RUB006" in set(places["facility_id"])
    c09 = next(f for f in run.findings if f.id == "C09")
    assert c09.rows["facility_id"].tolist() == ["RUB006"]


def test_the_metric_tables_are_all_there(run):
    assert set(run.tables) >= {
        "deliveries",
        "top_ten",
        "newborn_rates",
        "causes",
        "at_risk",
        "monthly_deaths",
        "funnel_deaths",
        "funnel_stillbirths",
        "facility_change",
    }
    assert len(run.tables["top_ten"]) == 6
    assert (
        run.tables["top_ten"]["facility_id"].iloc[0] == "HUY004"
    )  # It records 150 deliveries a month, the most of any.


def test_the_dashboard_rows_add_up_to_the_bulletin(run):
    rows = run.tables["facility_months"]
    # There is one row per facility per usable month, with nothing doubled and nothing held back.
    assert not rows.duplicated(["facility_id", "month"]).any()
    assert sorted(rows["month"].dt.strftime("%Y-%m").unique()) == run.facts["usable months"]
    # Summed by level, the rows give the bulletin's deliveries table, both quarters.
    sums = rows.pivot_table(index="tier", columns="quarter", values="total_deliveries", aggfunc="sum")
    table = run.tables["deliveries"].set_index("tier")
    for tier in sums.index:
        for quarter in (run.previous, run.quarter):
            assert sums.loc[tier, quarter] == table.loc[tier, quarter], (tier, quarter)
    # The rows also give the quarter's newborn deaths, which the death rates are built on.
    q = rows[rows["quarter"] == run.quarter]
    rates = run.tables["newborn_rates"].set_index("tier")
    assert q["newborn_deaths"].sum() == rates.loc["All tiers", "newborn deaths"]
    assert q["live_births"].sum() == rates.loc["All tiers", "live births"]
    # Only quarters with all three months usable can be picked on the dashboard.
    full = set(rows.loc[rows["full_quarter"], "quarter"])
    assert {run.previous, run.quarter} <= full
    assert (rows["quarter"] == "2024 Q1").any() and "2024 Q1" not in full  # Only March can be used in that quarter.


def test_outputs_are_written(run, tmp_path: Path):
    written = pipeline.write_outputs(run, tmp_path)
    names = {p.name for p in written}
    assert {"checks.csv", "annex.csv", "top_ten.csv", "run.json"} <= names
    manifest = json.loads((tmp_path / "run.json").read_text(encoding="utf-8"))
    assert manifest["facts"]["quarter"] == "2024 Q3"
    assert manifest["checks"]["run"] == 26
    assert not manifest["inputs"]["facilities"]["same as the sample of 16 Dec 2026"]


def test_the_database_gets_three_layers(run):
    layers = pipeline.database_tables(run)
    assert set(layers) == {"raw", "checked", "bulletin"}
    assert {"clinical_neonatal", "inputs"} <= set(layers["raw"])
    assert {"checks", "annex", "problems"} <= set(layers["checked"])
    assert {"top_ten", "facts", "facility_months"} <= set(layers["bulletin"])
    assert not layers["raw"]["inputs"]["same as the sample"].any()  # The files are made up, so none matches.


def test_the_example_data_is_what_the_generator_writes(made_up_dir):
    """The folder data-example/ is committed so the bulletin runs straight from a clone, and it must stay made up."""
    example = Path(__file__).parents[1] / "data-example"
    for table in SCHEMA:
        name = f"{table}.csv"
        assert (example / name).read_text(encoding="utf-8").splitlines() == (made_up_dir / name).read_text(
            encoding="utf-8"
        ).splitlines()
