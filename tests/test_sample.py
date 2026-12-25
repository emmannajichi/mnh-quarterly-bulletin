"""These tests pin what the checks and the metrics find in the sample's five files.

If a code change moves one of these numbers, a test here fails, and the bulletin has to be read again before
anything else. That's the point: a published number should never change without someone noticing. Every test
here needs the sample's files, so CI skips them (conftest.py).
"""

from dataclasses import replace
from pathlib import Path

import pytest

from mnh_bulletin import checks, labels, metrics, pipeline, prepare, sources
from mnh_bulletin.parse import Data

pytestmark = pytest.mark.sample


@pytest.fixture(scope="module")
def findings(sample_data: Data, sample_dir: Path) -> dict[str, checks.Finding]:
    return {f.id: f for f in checks.run_all(sample_data, sources.fingerprint(sample_dir), sample_dir)}


@pytest.fixture(scope="module")
def run(sample_dir: Path) -> pipeline.Run:
    return pipeline.run(sample_dir)


def test_shape(sample_data):
    assert len(sample_data.typed["clinical_neonatal"]) == 1404
    assert all(
        len(sample_data.typed[t]) == 117 for t in ("facilities", "governance", "healthcare_workers", "operations")
    )


def test_hard_flags(findings):
    assert {f.id for f in findings.values() if f.severity == "hard" and not f.passed} == {"C06", "C07", "C12"}


def test_duplicates_and_missing_months(findings):
    assert findings["C06"].failed == 468  # That is 234 facility-months, each filed twice.
    assert findings["C07"].failed == 117  # Every facility's February is missing.
    assert set(findings["C07"].rows["reporting_month"]) == {"2024-02"}


def test_places(findings):
    assert findings["C10"].passed and findings["C11"].passed
    assert findings["C12"].failed == 57  # These GPS points fall outside Rwanda.
    assert findings["C13"].failed == 46 and findings["C13"].checked == 60  # These fall in another province.


def test_names_and_snapshots(findings):
    assert findings["C15"].failed == 62  # These names contradict their level.
    assert findings["C09"].failed == 63  # A default read would lose these "None" answers.
    assert findings["C22"].failed == 36  # These say "Never" trained, yet count trained nurses.
    assert findings["C24"].failed == 11  # These report more stockout days than a month has.


def test_every_check_runs_on_the_sample(findings):
    assert sorted(findings) == [f"C{i:02d}" for i in range(1, 27)]
    assert findings["C01"].result.startswith("All 5 match the sample")


def test_what_the_bulletin_holds_back(run):
    held = run.tables["query_list"]
    assert len(held) == 351  # That is January, February and March for 117 facilities.
    assert set(held["reporting_month"]) == {"2024-01", "2024-02", "2024-03"}
    assert run.facts["held back rows"] == 468
    months = run.tables["withheld_months"].set_index("month")
    assert months.loc["2024-01", "why"] == "117 facilities reported twice"
    assert months.loc["2024-02", "why"] == "no report from any of the 117 facilities"


def test_what_the_bulletin_repairs_and_flags(run):
    assert run.facts["names repaired"] == 62
    treated = run.treated
    places = treated[treated["treatment"] == prepare.REPAIR_PLACE]
    assert set(places["check"]) == {"C12", "C13", "C14"}
    assert set(treated.loc[treated["check"] == "C24", "treatment"]) == {prepare.FLAG}


def test_the_run_reports_the_quarter_it_computed(run):
    assert (run.quarter, run.previous) == ("2024 Q3", "2024 Q2")
    assert run.facts["usable months"][0] == "2024-04" and run.facts["usable months"][-1] == "2024-11"
    assert (
        run.facts["deaths dispersion"]["dispersion"] == 0.26
    )  # It is far below 1: the rates spread less than chance would spread them.


def test_the_months_look_slipped_and_both_readings_agree_on_the_quarter(sample_data, sample_dir):
    """All 117 facilities follow 30-day steps from 1 January. Both readings show a small fall in the third quarter's
    deliveries, and both falls are within facilities' usual moves. Read in order, the year is complete, so the
    bulletin moves on to the fourth quarter."""
    assert labels.slipped(sample_data.typed["clinical_neonatal"])
    both = labels.readings(sample_data.typed["clinical_neonatal"]).set_index(["reading", "quarter"])["deliveries"]
    assert both["as-filed"].tolist() == [73553, 55911, 54544, 36961]
    assert both["in-order"].tolist() == [55384, 55537, 54886, 55162]
    c = prepare.clinical_with_tier(
        replace(
            sample_data,
            typed={**sample_data.typed, "clinical_neonatal": labels.in_order(sample_data.typed["clinical_neonatal"])},
        )
    )
    assert metrics.deliveries_change(c, "2024 Q3", "2024 Q2")["within chance"]
    in_order = pipeline.run(sample_dir, labels.IN_ORDER)
    assert (in_order.quarter, in_order.previous) == ("2024 Q4", "2024 Q3")
    assert in_order.tables["withheld_months"].empty
    assert in_order.facts["held back rows"] == 0


def test_the_funnel_limits_rest_on_enough_events(run):
    """The limits use a normal approximation, which needs about five expected events in the smallest facility."""
    expected = {}
    for name, events, base in (
        ("funnel_deaths", "newborn_deaths", "live_births"),
        ("funnel_stillbirths", "stillbirths", "total_deliveries"),
    ):
        t = run.tables[name]
        level = t.groupby("tier")[events].transform("sum") / t.groupby("tier")[base].transform("sum")
        expected[name] = round(float((level * t[base]).min()), 1)
    assert expected["funnel_deaths"] >= 10 and expected["funnel_stillbirths"] >= 5
