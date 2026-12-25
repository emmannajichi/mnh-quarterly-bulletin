"""These tests give a run the kinds of files a ministry could really send.

Each one began as a file that went wrong: it crashed the run, gave a message nobody could act on, or changed a
figure without a word on the page. A run now has two honest ways out. It stops and says what to put right, or it
carries on and says on the first page what it left out.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from mnh_bulletin import bulletin, cli, pipeline, sources
from tests import made_up
from tests.helpers import Data, add, edit, text_of

Q3 = ("2024-07", "2024-08", "2024-09")


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return made_up.write(tmp_path / "exports")


def page_of(folder: Path) -> tuple[pipeline.Run, str]:
    run = pipeline.run(folder)
    return run, text_of(bulletin.render(run))


def raw_text(folder: Path, table: str) -> str:
    return (folder / f"{table}.csv").read_text(encoding="utf-8")


def stop(folder: Path, out: Path, capsys: pytest.CaptureFixture[str]) -> str:
    """Run the command on files that should stop it, and return what it says."""
    assert cli.main(["run", "--data", str(folder), "--out", str(out)]) == 2
    said = capsys.readouterr().err
    assert said.startswith("Stopped: ") and not (out / "bulletin.html").exists()
    return said


def all_deliveries(data: Data, quarter: tuple[str, ...]) -> int:
    c = data.typed["clinical_neonatal"]
    return int(c.loc[c["reporting_month"].astype(str).isin(quarter), "total_deliveries"].sum())


# These files carry on, and the first page has to say what was left out.


def test_a_blank_cell_is_named_on_the_first_page(folder: Path):
    """A blank count used to drop its row, and the headline moved with nothing on the page to say why."""

    def blank(row: dict[str, str]) -> None:
        if row["facility_id"] == "HUY004" and row["reporting_month"] == "2024-08":
            row["birth_weight_less_2500g"] = ""

    run, words = page_of(edit(folder, "clinical_neonatal", blank))
    asked = run.tables["query_list"].set_index(["facility_id", "reporting_month"])
    assert "birth_weight_less_2500g: not a whole number" in asked.loc[("HUY004", "2024-08"), "problems"]
    assert "1 report in April to June and July to September 2024 is held back under query" in words
    assert "the totals for 1 facility are too low." in words


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("total_deliveries", ""),
        ("live_births", "abc"),
        ("stillbirths", "-1"),
        ("death_sepsis", "99"),
        ("preterm_births_28_32w", "9999"),
    ],
)
def test_no_row_leaves_the_figures_unseen(folder: Path, column: str, value: str):
    """However a row breaks, the reports the page counts as held back are exactly the ones missing from the total."""
    whole = pipeline.run(folder).tables["facility_months"]

    def spoil(row: dict[str, str]) -> None:
        if row["facility_id"] in ("GAS001", "RUB006") and row["reporting_month"] in ("2024-05", "2024-09"):
            row[column] = value

    run, words = page_of(edit(folder, "clinical_neonatal", spoil))
    gone = len(whole) - len(run.tables["facility_months"])
    assert gone == len(run.tables["held_in_clean_months"]) == 4
    assert "4 reports in April to June and July to September 2024 are held back under query" in words
    assert "the totals for 2 facilities are too low." in words


def test_a_level_nobody_can_read_still_counts(folder: Path):
    """An unfamiliar level used to take its facilities out of the total and leave "6 facilities" on the page."""

    def misspell(row: dict[str, str]) -> None:
        if row["tier_level"] == "Health Center":
            row["tier_level"] = "Health Centre"

    run, words = page_of(edit(folder, "facilities", misspell))
    table = run.tables["deliveries"].set_index("tier")
    assert table.loc["All tiers", "2024 Q3"] == all_deliveries(run.data, Q3) == 1716
    assert table.drop(index="All tiers")["2024 Q3"].sum() == 1716
    assert "Level not known 342 342 0 (0.0%)" in words
    assert "1 of 6 facility names suggests a different level" in words  # Nobody can compare a name with no level.
    assert "The level of 2 facilities can't be read. They count in the totals, and not in any comparison" in words


def test_an_id_that_stands_in_for_another_is_not_a_full_month(folder: Path):
    """Six rows for six facilities looks complete, unless one of the six IDs is blank or belongs to nobody."""

    def stranger(row: dict[str, str]) -> None:
        if row["facility_id"] == "GAS001" and row["reporting_month"] == "2024-10":
            row["facility_id"] = "XYZ999"

    run, words = page_of(edit(folder, "clinical_neonatal", stranger))
    assert "2024-10" not in run.facts["usable months"]
    assert "not every facility reported in October" in words


def test_a_row_held_back_is_never_also_kept_in(folder: Path):
    """One row can break a hard rule and look odd as well. The list of what happened to it has to agree with itself."""

    def odd(row: dict[str, str]) -> None:
        if row["facility_id"] == "GAS001" and row["reporting_month"] == "2024-08":
            add(row, total_deliveries=900)

    run, _ = page_of(edit(folder, "clinical_neonatal", odd))
    about = run.treated[(run.treated["facility_id"] == "GAS001") & (run.treated["reporting_month"] == "2024-08")]
    assert {"C16", "C26"} <= set(about["check"])
    assert set(about["treatment"]) == {"held back, under query with the HMIS team"}


def test_a_facility_with_no_births_is_not_called_normal(folder: Path):
    def closed(row: dict[str, str]) -> None:
        if row["facility_id"] == "GAS002" and row["reporting_month"] in Q3:
            for column in row:
                if column not in ("facility_id", "reporting_month"):
                    row[column] = "0"

    run, _ = page_of(edit(folder, "clinical_neonatal", closed))
    assert run.tables["funnel_deaths"].set_index("facility_id").loc["GAS002", "position"] == "no births to compare"


def test_a_blank_point_does_not_pass_everyone(folder: Path):
    before = {f.id: f for f in pipeline.run(folder).findings}["C14"]

    def blank(row: dict[str, str]) -> None:
        if row["facility_id"] == "MUS005":
            row["gps_lat"] = ""

    run, _ = page_of(edit(folder, "facilities", blank))
    after = {f.id: f for f in run.findings}["C14"]
    assert "nan" not in after.result and after.checked == before.checked


def test_names_in_capitals_or_british_spelling_agree_with_their_level(folder: Path):
    def shout(row: dict[str, str]) -> None:
        row["facility_name"] = row["facility_name"].replace("Center", "Centre").upper()

    run, _ = page_of(edit(folder, "facilities", shout))
    assert run.facts["names repaired"] == 1


def test_a_name_is_escaped_once_and_may_hold_a_dash(folder: Path):
    def rename(row: dict[str, str]) -> None:
        if row["facility_id"] == "HUY004":
            row["facility_name"] = "Huye Hospital & l'Espoir \u2014 Annexe"

    def more(row: dict[str, str]) -> None:
        if row["facility_id"] == "HUY004" and row["reporting_month"] in Q3:
            add(row, total_deliveries=100, live_births=100)

    run = pipeline.run(edit(edit(folder, "facilities", rename), "clinical_neonatal", more))
    page = bulletin.render(run)
    assert "&amp;amp;" not in page and "&amp;#x27;" not in page
    assert "Ask Huye Hospital & l'Espoir \u2014 Annexe (HUY004) why it recorded 300 more" in text_of(page)


def test_a_late_report_is_named_when_the_run_repeats_an_older_quarter(folder: Path, tmp_path: Path, capsys):
    """December arrives for everybody but one facility, so October to December can't be reported. The run says so."""

    def december(text: str) -> str:
        header, *rows = text.splitlines()
        november = [r for r in rows if ",2024-11," in r and not r.startswith("RUB006")]
        return "\n".join([header, *rows, *(r.replace(",2024-11,", ",2024-12,") for r in november)]) + "\n"

    path = folder / "clinical_neonatal.csv"
    path.write_bytes(december(path.read_text(encoding="utf-8")).encode("utf-8"))
    assert cli.main(["run", "--data", str(folder), "--out", str(tmp_path / "out")]) == 0
    said = capsys.readouterr().out
    assert "Bulletin quarter 2024 Q3" in said
    assert "Left out, though it's newer: 2024-12 (1 facility didn't report (RUB006))." in said


# These files can be read, once the run knows how they were saved.


def test_months_written_the_way_dhis2_writes_them(folder: Path):
    before = pipeline.run(folder).tables["deliveries"]

    def dhis2(row: dict[str, str]) -> None:
        row["reporting_month"] = row["reporting_month"].replace("-", "")

    pd.testing.assert_frame_equal(pipeline.run(edit(folder, "clinical_neonatal", dhis2)).tables["deliveries"], before)


def test_columns_in_another_order_and_a_byte_order_mark(folder: Path):
    before = pipeline.run(folder).tables["deliveries"]
    frame = pd.read_csv(folder / "clinical_neonatal.csv", dtype=str, keep_default_na=False)
    frame[list(reversed(frame.columns))].to_csv(folder / "clinical_neonatal.csv", index=False, encoding="utf-8-sig")
    pd.testing.assert_frame_equal(pipeline.run(folder).tables["deliveries"], before)


def test_blank_rows_are_dropped_and_the_line_numbers_stay_right(folder: Path):
    lines = raw_text(folder, "facilities").splitlines()
    commas = "," * lines[0].count(",")
    spaced = [*lines[:3], "", *lines[3:], commas, commas]
    (folder / "facilities.csv").write_bytes(("\r\n".join(spaced) + "\r\n").encode("utf-8"))
    frame = sources.read_raw("facilities", folder)
    assert len(frame) == 6
    for line, fid in frame["facility_id"].items():
        assert spaced[int(str(line)) - 1].startswith(fid)


# These files stop the run, and the message has to say which file, where, and what to do.


@pytest.mark.parametrize(
    ("table", "content", "expected"),
    [
        ("governance", b"", "governance.csv is empty. Export it again."),
        (
            "operations",
            b"PK\x03\x04rest",
            'operations.csv is an Excel workbook, not a CSV. In Excel, save it as "CSV UTF-8".',
        ),
        (
            "facilities",
            "facility_id\nGAS001\nH\u00f4pital\n".encode("cp1252"),
            "facilities.csv has a character on line 3 that isn't UTF-8.",
        ),
        (
            "operations",
            b"facility_id;oxygen_plant\nGAS001;Yes\n",
            "operations.csv has its columns split by semicolons.",
        ),
        ("operations", b"a,b\n1,2\n1,2,3,4\n", "operations.csv can't be read as a table"),
    ],
)
def test_a_file_saved_the_wrong_way_is_named(
    folder: Path, tmp_path: Path, capsys, table: str, content: bytes, expected: str
):
    (folder / f"{table}.csv").write_bytes(content)
    assert expected in stop(folder, tmp_path / "out", capsys)
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("table", ["governance", "healthcare_workers"])
def test_a_header_with_no_rows_stops_the_run(folder: Path, tmp_path: Path, capsys, table: str):
    (folder / f"{table}.csv").write_text(raw_text(folder, table).splitlines()[0] + "\n", encoding="utf-8")
    assert f"{table}.csv has a header and no rows. Export it again." in stop(folder, tmp_path / "out", capsys)


def test_a_column_in_a_new_format_is_shown_with_an_example(folder: Path, tmp_path: Path, capsys):
    """Excel turns 2024-01 into Jan-24 when somebody opens and saves the file."""

    def excel(row: dict[str, str]) -> None:
        row["reporting_month"] = pd.Period(row["reporting_month"], freq="M").strftime("%b-%y")

    said = stop(edit(folder, "clinical_neonatal", excel), tmp_path / "out", capsys)
    assert "clinical_neonatal.csv: 66 of 66 cells in reporting_month are not a YYYY-MM month." in said
    assert 'The first is "Jan-24" on line 2.' in said


def test_percentages_without_their_sign_are_shown_with_an_example(folder: Path, tmp_path: Path, capsys):
    def bare(row: dict[str, str]) -> None:
        row["hmis_reporting_completeness"] = row["hmis_reporting_completeness"].rstrip("%")

    said = stop(edit(folder, "governance", bare), tmp_path / "out", capsys)
    assert "governance.csv: 6 of 6 cells in hmis_reporting_completeness are not a percentage" in said


def test_a_facility_listed_twice_stops_the_run_and_keeps_the_checks(folder: Path, tmp_path: Path, capsys):
    lines = raw_text(folder, "facilities").splitlines()
    (folder / "facilities.csv").write_text("\n".join([*lines, lines[1]]) + "\n", encoding="utf-8")
    said = stop(folder, tmp_path / "out", capsys)
    assert "facilities.csv lists GAS001 more than once (lines 2 and 8). Keep the right one." in said
    checks = pd.read_csv(tmp_path / "out" / "tables" / "checks.csv").set_index("check")
    assert checks.loc["C02", "failed"] == 2


def test_when_no_quarter_can_be_reported_the_missing_report_is_named(folder: Path, tmp_path: Path, capsys):
    """One lost August report leaves no two full quarters in a row. The run used to stop without saying whose it was."""
    kept = [r for r in raw_text(folder, "clinical_neonatal").splitlines() if not r.startswith("MUS005,2024-08")]
    (folder / "clinical_neonatal.csv").write_text("\n".join(kept) + "\n", encoding="utf-8")
    said = stop(folder, tmp_path / "out", capsys)
    assert "2024-08: 1 facility didn't report (MUS005)" in said and "What the checks found is in" in said
    written = {p.stem for p in (tmp_path / "out" / "tables").glob("*.csv")}
    assert written == {"checks", "annex", "query_list", "withheld_months"}


def test_a_page_that_fails_leaves_the_last_issue_alone(folder: Path, tmp_path: Path, monkeypatch, capsys):
    out = tmp_path / "out"
    assert cli.main(["run", "--data", str(folder), "--out", str(out)]) == 0
    before = {p.name: p.read_bytes() for p in out.rglob("*") if p.is_file()}

    def fail(_: pipeline.Run) -> str:
        raise ValueError("the page can't be made")

    monkeypatch.setattr(bulletin, "render", fail)
    assert cli.main(["run", "--data", str(folder), "--out", str(out)]) == 2
    assert {p.name: p.read_bytes() for p in out.rglob("*") if p.is_file()} == before


def test_the_example_files_are_known_as_the_example():
    """The page built from data-example/ says it is made up. That depends on these hashes, so they have to match."""
    example = Path(__file__).parents[1] / "data-example"
    assert sources.origin(sources.fingerprint(example)) == "example"
