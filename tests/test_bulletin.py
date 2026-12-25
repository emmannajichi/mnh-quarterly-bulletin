"""These tests cover the bulletin page: its words follow the data, and nothing in the files can break it.

The perturbation tests change the made-up exports and check that the sentences
change with them, in number and in direction. That is the test for "no typed
facts": a number or a word typed into the template would stay put.
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from mnh_bulletin import bulletin, labels, pipeline
from tests import made_up
from tests.helpers import add, edit, text_of

Q3 = ("2024-07", "2024-08", "2024-09")


@pytest.fixture(scope="module")
def run(made_up_dir: Path) -> pipeline.Run:
    return pipeline.run(made_up_dir)


@pytest.fixture(scope="module")
def page(run: pipeline.Run) -> str:
    return bulletin.render(run)


# These tests check the page as a file: it stands alone, opens offline and reads in order.


def test_the_page_stands_alone(page: str):
    assert page.startswith("<!DOCTYPE html>")
    assert "<script" not in page
    assert not re.search(r'(src|href)="(https?:)?//', page)  # The page fetches nothing.
    assert "@import" not in page and "url(http" not in page
    assert "Not a Ministry of Health publication" in page


def test_the_cover_comes_first(page: str):
    body = page.split("<body>", 1)[1].lstrip()
    assert body.startswith('<header class="cover"')  # The cover comes before any section.
    cover = body.split("</header>", 1)[0]
    assert '<h1 id="title">Maternal <br>and newborn <br>health</h1>' in cover
    words = text_of(cover)
    assert "July to September 2024" in words and "Quarterly bulletin, Rwanda" in words
    # The cover names the months only. To someone who plans by Rwanda's budget year, "Q3" is January to March.
    assert "Q3" not in words
    # She stands in front of the title, so the title's layer is cut along her outline.
    assert '<clipPath id="around-her"' in cover and "clip-path:url(#around-her)" in page
    # The photo travels inside the page, with its size and a description for screen readers.
    assert re.search(
        r'<img src="data:image/jpeg;base64,[A-Za-z0-9+/=]+" width="1200" height="1524" alt="[^"]+">', cover
    )
    # These are the made-up files, and the cover says so.
    assert "Prototype built from made-up example data for a technical exercise." in cover
    # On paper the cover is a page of its own, edge to edge.
    assert "@page cover{margin:0" in page and ".cover{page:cover" in page


def test_the_fonts_and_the_photo_credit_are_inside(page: str):
    for family in ("Archivo", "Literata"):
        assert re.search(rf"@font-face\{{font-family:'{family}';[^}}]*src:url\(data:font/woff2;base64,", page), family
    words = text_of(page)
    # The photo's licence asks for the credit, the licence and a note of the change.
    assert 'Cover photo "Woman with Baby - Karongi-Kibuye - Western Rwanda" by Adam Jones, Ph.D.' in words
    assert "cropped, toned blue and with the street darkened. Licence: CC BY-SA 3.0" in words
    assert "SIL Open Font License 1.1" in words


def test_quotation_marks_are_curly_on_the_page_and_nowhere_else(page: str):
    body = re.sub(r"<[^>]+>", " ", page.split("<body>", 1)[1])
    assert "'" not in body and '"' not in body and "&#x27;" not in body and "&quot;" not in body
    assert bulletin.curly('<a href="#x">it&#x27;s "so"</a> ("no")') == (
        '<a href="#x">it\u2019s \u201cso\u201d</a> (\u201cno\u201d)'
    )


def test_figures_and_tables_are_numbered_and_sourced(page: str):
    labels = re.findall(r'<span class="fn">([^<]+)</span>', page)
    # The made-up exports have too few facilities for the funnel chart, so section 3 has two figures.
    assert labels == [
        "Table 1.1",
        "Table 2.1",
        "Table 2.2",
        "Figure 3.1",
        "Figure 3.2",
        "Table 3.1",
        "Table 3.2",
        "Table 4.1",
    ]
    sources = re.findall(r'<p class="src">([^<]+)</p>', page)
    assert len(sources) == len(labels)
    assert all(s.startswith("Source: ") and "sample data" not in s for s in sources)


def test_every_contents_line_leads_somewhere(page: str):
    ids = re.findall(r'id="([^"]+)"', page)
    assert len(ids) == len(set(ids))  # No id is used twice.
    assert len(bulletin.CONTENTS) == 7  # The bulletin was asked to cover seven items.
    sections = re.findall(r'<section class="sec[^"]*" id="([^"]+)"', page)
    for anchor, label, _, number in bulletin.CONTENTS:
        assert anchor in ids, label
        # The section number printed beside the item is the section it is really in.
        assert page.index(f'id="{sections[number - 1]}"') <= page.index(f'id="{anchor}"'), label
        assert page.index(f'id="{anchor}"') < page.index(f'id="{sections[number]}"'), label


def test_every_section_opens_with_a_sentence(page: str):
    openers = re.findall(r'<p class="(verdict|lead)"[^>]*>([^<]+)</p>', page)
    assert [kind for kind, _ in openers] == ["verdict", "lead", "lead", "lead"]
    assert all(text.endswith(".") for _, text in openers)


def test_the_printed_pages_say_what_they_are(page: str):
    """Each numbered section after the first starts a page; every page carries the prototype line."""
    assert re.findall(r'<section class="sec new-page" id="([^"]+)"', page) == ["deliveries", "outcomes", "reporting"]
    assert '@bottom-left{content:"Prototype built from made-up example data for a technical exercise.' in page


def test_every_chart_has_words_for_screen_readers(page: str):
    charts = re.findall(r'<svg class="chart[^"]*" viewBox[^>]*>', page)
    assert charts and all('role="img"' in c and "aria-labelledby" in c for c in charts)


def test_the_page_uses_no_em_dashes_of_its_own(page: str):
    assert "\u2014" not in page


def test_names_from_the_files_are_escaped(tmp_path: Path):
    folder = made_up.write(tmp_path / "exports")

    def rename(row: dict[str, str]) -> None:
        if row["facility_id"] == "HUY004":
            row["facility_name"] = 'Huye Provincial Hospital <script>alert("x")</script> & Co'

    page = bulletin.render(pipeline.run(edit(folder, "facilities", rename)))
    assert "<script" not in page
    assert "Huye Provincial Hospital &lt;script&gt;alert(\u201cx\u201d)&lt;/script&gt; &amp; Co" in page


def test_the_command_writes_the_page(
    made_up_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    from mnh_bulletin import cli, load

    monkeypatch.delenv(load.DATABASE_URL_ENV, raising=False)
    assert cli.main(["run", "--data", str(made_up_dir), "--out", str(tmp_path)]) == 0
    assert "The bulletin:" in capsys.readouterr().out
    assert (tmp_path / "bulletin.html").read_text(encoding="utf-8").startswith("<!DOCTYPE html>")


# These tests check that the words change when the data does.


def test_the_made_up_run_reads_right(page: str):
    words = text_of(page)
    assert re.search(r"1 This quarter \d+ facilities, July to September 2024 Facilities recorded", words)
    # Q2 and Q3 have the same deliveries in the made-up exports, facility by facility.
    assert "Facilities recorded 1,716 deliveries, the same number as in April to June." in words
    assert "Facilities recorded the same number of deliveries as in April to June. The newborn death" in words
    assert "Deliveries 1,716 in April to June 1,716 1,716 0 (0.0%) No" in words
    assert "Deliveries held level" in words
    assert "Only March to November 2024 can be counted." in words
    assert "Every facility's January reports appear twice, and February is missing." in words
    assert "HMIS unit Confirm or supply the months this issue can't count: January and February." in words
    assert "1 of 6 facility names suggests a different level" in words
    assert "Each level has too few facilities for a chart of each facility against its level." in words
    assert "March alone stands in for the first quarter." in words
    assert "October and November stand in for the fourth quarter so far." in words
    assert "from the made-up example files. None of these facilities is real. Not a Ministry of Health" in words


def test_more_deliveries_everywhere_turn_the_words_round(tmp_path: Path):
    folder = made_up.write(tmp_path / "more")

    def more(row: dict[str, str]) -> None:
        if row["reporting_month"] in Q3:
            add(row, total_deliveries=30, live_births=30)

    words = text_of(bulletin.render(pipeline.run(edit(folder, "clinical_neonatal", more))))
    assert "Facilities recorded 2,256 deliveries, 31.5% more than in April to June (1,716)." in words
    assert "Deliveries rose by 31.5% from April to June. The newborn death" in words
    assert "Deliveries rose by 31.5%" in words and "ups and downs" not in words
    assert "2,256 +540 (+31.5%) Yes" in words
    assert " from five HMIS exports. Not a Ministry of Health publication." in words  # The files aren't the example.


def test_one_hospitals_jump_is_clear_and_the_page_says_whose_it_is(tmp_path: Path):
    folder = made_up.write(tmp_path / "one")

    def more(row: dict[str, str]) -> None:
        if row["facility_id"] == "HUY004" and row["reporting_month"] in Q3:
            add(row, total_deliveries=100, live_births=100)

    words = text_of(bulletin.render(pipeline.run(edit(folder, "clinical_neonatal", more))))
    assert (
        "Facilities recorded 2,016 deliveries, 17.5% more than in April to June (1,716). Provincial hospitals" in words
    )
    assert "Provincial hospitals rose most, by 65.8%, but there is only one." in words
    assert "Deliveries rose by 17.5% from April to June. The newborn death" in words
    assert "The largest rise was at provincial hospitals, +65.8%." in words
    assert "Almost all of that is one facility, Huye Provincial Hospital (HUY004): +300 deliveries." in words
    assert "Huye district Ask Huye Provincial Hospital (HUY004) why it recorded 300 more deliveries than in" in words


def test_lines_too_narrow_name_nobody(run: pipeline.Run):
    """When facilities differ for real reasons, the lines on the chart put ordinary ones outside. The page says that
    the lines are at fault, and asks nobody to explain a rate."""
    ids = [f"F{n:02d}" for n in range(30)]
    funnel = pd.DataFrame(
        {
            "facility_id": ids,
            "newborn_deaths": [10, 90] * 15,
            "live_births": 1000,
            "name": ids,
            "tier": "District",
            "district": "Huye",
            "rate": [10.0, 90.0] * 15,
            "level rate": 50.0,
            "z": [-5.8, 5.8] * 15,
            "position": ["below the action line", "above the action line"] * 15,
        }
    )
    b = bulletin_with(run, funnel_deaths=funnel)
    point = b.finding_funnel()
    assert point.title == "The facility charts can't single anyone out yet"
    assert "33.6 times as much as chance" in point.head
    assert "outside the alert lines" not in b.follow_up()


def test_fewer_deliveries_say_fewer(tmp_path: Path):
    folder = made_up.write(tmp_path / "fewer")

    def fewer(row: dict[str, str]) -> None:
        if row["reporting_month"] in Q3:
            add(row, total_deliveries=-30, live_births=-30)

    words = text_of(bulletin.render(pipeline.run(edit(folder, "clinical_neonatal", fewer))))
    assert "Facilities recorded 1,176 deliveries, 31.5% fewer than in April to June (1,716)." in words
    assert "Deliveries fell by 31.5% from April to June. The newborn death" in words
    assert "Deliveries fell by 31.5%" in words
    # The sentence and the table give the same percentage, to one decimal.
    assert "All levels 1,716 1,176 \u2212540 (\u221231.5%)" in words


def test_a_real_change_in_deaths_is_called_one(tmp_path: Path):
    folder = made_up.write(tmp_path / "deaths")

    def deaths(row: dict[str, str]) -> None:
        if row["reporting_month"] in Q3:
            add(row, neonatal_deaths_0_7d=6, death_other=6)  # The causes still add up to the deaths.

    words = text_of(bulletin.render(pipeline.run(edit(folder, "clinical_neonatal", deaths))))
    assert "The newborn death rate rose; the stillbirth rate shows no clear change." in words
    assert "The newborn death rate rose from" in words
    assert "by more than chance alone produces." in words
    assert "The stillbirth rate hasn't clearly changed since April to June" in words


def test_a_row_held_back_inside_the_quarters_is_named(tmp_path: Path):
    folder = made_up.write(tmp_path / "held")

    def broken(row: dict[str, str]) -> None:
        if row["facility_id"] == "GAS001" and row["reporting_month"] == "2024-08":
            add(row, live_births=50)  # Now there are more live births than deliveries, a hard failure.

    words = text_of(bulletin.render(pipeline.run(edit(folder, "clinical_neonatal", broken))))
    assert "1 report in April to June and July to September 2024 is held back under query" in words
    assert "So 1 facility (GAS001) is left out of both quarters, to compare like with like." in words
    assert "Check the report held back (see query_list.csv)." in words
    assert "1 This quarter 5 of 6 facilities, July to September 2024" in words


# These tests check the findings on small tables made for the purpose.


def bulletin_with(run: pipeline.Run, **tables: pd.DataFrame) -> bulletin.Bulletin:
    return bulletin.Bulletin(replace(run, tables={**run.tables, **tables}))


def rates(per_level: dict[str, tuple[int, int]]) -> pd.DataFrame:
    rows = [
        {"tier": t, "newborn deaths": d, "live births": n, "deaths per 1,000": round(1000 * d / n, 1)}
        for t, (d, n) in per_level.items()
    ]
    return pd.DataFrame(rows)


@pytest.mark.parametrize(
    ("per_level", "head", "sure", "title"),
    [
        (
            {
                "Health Center": (600, 10000),
                "District": (640, 10000),
                "Provincial": (300, 10000),
                "Referral": (40, 2600),
            },
            "District hospitals (64.0) and health centres (60.0) record about twice the newborn death rate of "
            "provincial hospitals (30.0), and about four times that of referral hospitals (15.4).",
            "Referral hospitals receive the newborns who need the most care, so their rate would be expected to be "
            "higher",
            "The gap between levels needs checking",
        ),
        (
            {
                "Health Center": (150, 10000),
                "District": (300, 10000),
                "Provincial": (600, 10000),
                "Referral": (640, 10000),
            },
            "Referral hospitals (64.0) and provincial hospitals (60.0) record about twice the newborn death rate of "
            "district hospitals (30.0), and about four times that of health centres (15.0).",
            "Higher levels receive newborns who need more care, so a gap like this is expected",
            "Higher levels record more deaths, as expected",
        ),
        (
            {"Health Center": (300, 10000), "District": (600, 10000), "Provincial": (310, 10000)},
            "District hospitals (60.0) record about twice the newborn death rate of provincial hospitals (31.0), "
            "and about twice that of health centres (30.0).",
            "Levels see different mothers and newborns",
            "Death rates differ by level",
        ),
        (
            {"Health Center": (300, 10000), "District": (310, 10000)},
            "Newborn death rates by level run from 30.0 (health centres) to 31.0 (district hospitals), a gap within "
            "what chance alone produces.",
            "Levels see different mothers and newborns",
            "Death rates are alike across levels",
        ),
        (
            {"Health Center": (300, 10000), "District": (600, 10000), "Referral": (10, 250)},
            "Newborn death rates by level run from 30.0 (health centres) to 60.0 (district hospitals).",
            "Some levels have too few births to tell their rates apart",
            "Death rates differ by level",
        ),
        (
            {"District": (300, 10000), "Referral": (0, 500)},
            "District hospitals (30.0) record the highest newborn death rate. Referral hospitals record none.",
            "Referral hospitals receive the newborns who need the most care",
            "The gap between levels needs checking",
        ),
    ],
)
def test_the_levels_finding_groups_what_chance_could_swap(run: pipeline.Run, per_level, head, sure, title):
    got = bulletin_with(run, newborn_rates=rates(per_level)).finding_levels()
    assert got.head == head
    assert got.sure.startswith(sure)
    assert got.title == title


def test_one_level_has_no_levels_finding(run: pipeline.Run):
    assert bulletin_with(run, newborn_rates=rates({"District": (300, 10000)})).finding_levels().head == ""


@pytest.mark.parametrize(
    ("deaths", "stillbirths", "said"),
    [
        (0.0, 0.0, "The newborn death and stillbirth rates show no clear change."),
        (9.0, 0.0, "The newborn death rate rose; the stillbirth rate shows no clear change."),
        (0.0, -9.0, "The stillbirth rate fell; the newborn death rate shows no clear change."),
        (9.0, 9.0, "The newborn death and stillbirth rates rose, by more than chance alone produces."),
        (-9.0, 9.0, "The newborn death rate fell and the stillbirth rate rose, by more than chance alone produces."),
    ],
)
def test_the_verdict_says_which_rates_moved(run: pipeline.Run, deaths, stillbirths, said):
    facts = dict(run.facts)
    for name, change in (("deaths change", deaths), ("stillbirths change", stillbirths)):
        facts[name] = {**run.facts[name], "change": change, "within chance": change == 0}
    assert bulletin.Bulletin(replace(run, facts=facts)).verdict().endswith(said)


def test_the_section_openers_leave_out_what_they_cannot_say(run: pipeline.Run):
    # Two levels are too few to name the top two, and there are no more facilities than places in the list.
    two = run.tables["deliveries"]
    two = two[two["tier"].isin(["Provincial", "Referral", "All tiers"])]
    assert bulletin_with(run, deliveries=two).lead_deliveries() == ""
    # When nothing is recorded, there is nothing to share out.
    nothing = run.tables["deliveries"].assign(**{run.facts["quarter"]: 0})
    assert bulletin_with(run, deliveries=nothing).lead_deliveries() == ""
    # There are too few months to give a range, so the sentence with the counts stands alone.
    short = bulletin_with(run, monthly_deaths=run.tables["monthly_deaths"].head(2)).lead_outcomes()
    assert "this quarter.</p>" in short


def changes(tier: str, moves: dict[str, int]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"facility_id": f, "previous": 100, "current": 100 + k, "change": k, "name": f"Name {f}", "tier": tier}
            for f, k in moves.items()
        ]
    )


@pytest.mark.parametrize(
    ("moves", "says"),
    [
        ({"A1": -80, "A2": -20}, " Most of that is one facility, Name A1 (A1): \u221280 deliveries."),
        (
            {"A1": -120, "A2": 20},
            " One facility, Name A1 (A1), moved by more than the whole level: \u2212120 deliveries.",
        ),
        ({"A1": -40, "A2": -30, "A3": -30}, ""),
        ({"A1": 95, "A2": 5}, " Almost all of that is one facility, Name A1 (A1): +95 deliveries."),
    ],
)
def test_one_facility_is_named_only_when_it_makes_the_change(run: pipeline.Run, moves, says):
    b = bulletin_with(run, facility_change=changes("District", moves))
    assert b.one_facility("District", sum(moves.values())) == says


def test_a_facility_filed_at_another_level_says_so(run: pipeline.Run):
    fc = changes("Referral", {"MUS005": -50})
    said = bulletin_with(run, facility_change=fc).one_facility("Referral", -50)
    assert "Name MUS005, filed as a referral hospital (MUS005)" in said
    assert bulletin_with(run, facility_change=fc).one_facility("Referral", 0) == ""


def funnel(outside: int, n: int = 20) -> pd.DataFrame:
    rows = []
    for i in range(n):
        births = 200 + 20 * i
        deaths = round(births * (0.12 if i < outside else 0.06))
        position = "above the alert line" if i < outside else "inside the lines"
        rows.append(
            {
                "facility_id": f"F{i:02d}",
                "newborn_deaths": deaths,
                "live_births": births,
                "name": f"Facility {i}",
                "tier": "Health Center",
                "district": "D",
                "rate": round(1000 * deaths / births, 1),
                "level rate": 60.0,
                "z": 2.5 if i < outside else 0.1,
                "position": position,
            }
        )
    return pd.DataFrame(rows)


def test_facilities_outside_the_lines_are_counted(run: pipeline.Run):
    b = bulletin_with(run, funnel_deaths=funnel(outside=2))
    found = b.finding_funnel()
    assert found.head == "2 of 20 facilities sit outside the alert lines for their level: 2 above, 0 below."
    assert found.title == "2 facilities need a closer look"
    assert "about 1 of these 20. 2 are." in b.spread_note()
    words = text_of(b.html())
    assert "Health centres: 20 facilities" in words
    assert "There are too few" not in words  # The other levels have no rows in this funnel.


def test_no_facility_outside_the_lines(run: pipeline.Run):
    b = bulletin_with(run, funnel_deaths=funnel(outside=0))
    assert b.finding_funnel().head.startswith("All 20 health centres sit inside the alert lines for their level")
    assert b.spread_note().endswith("None is: these facilities vary less than chance alone would make them.</p>")


def test_one_facility_outside_the_lines(run: pipeline.Run):
    b = bulletin_with(run, funnel_deaths=funnel(outside=1))
    assert b.finding_funnel().head.startswith("1 of 20 facilities sits outside")
    assert b.finding_funnel().title == "1 facility needs a closer look"
    assert b.spread_note().endswith("1 is.</p>")


# These tests check the small helpers.


@pytest.mark.parametrize(
    ("a", "b", "says"),
    [
        (62.8, 31.8, "about twice"),
        (62.8, 15.5, "about four times"),
        (30, 10, "about three times"),
        (1.5, 1, "1.5 times"),
    ],
)
def test_times(a, b, says):
    assert bulletin.times(a, b) == says


@pytest.mark.parametrize(("phi", "says"), [(0.26, "half"), (0.1, "a third"), (4.0, "2.0 times")])
def test_times_spread(phi, says):
    assert bulletin.times_spread(phi) == says


def months(*names: str) -> list[pd.Period]:
    return [pd.Period(n, freq="M") for n in names]


@pytest.mark.parametrize(
    ("periods", "says"),
    [
        (months("2024-04", "2024-05", "2024-06", "2024-07"), "April to July 2024"),
        (months("2024-01", "2024-02"), "January and February 2024"),
        (months("2024-01", "2024-03", "2024-04", "2024-05"), "January and March to May 2024"),
        (months("2023-12", "2024-01"), "December 2023 and January 2024"),
    ],
)
def test_month_runs(periods, says):
    assert bulletin.month_runs(periods) == says


def test_words_and_sentences():
    assert bulletin.words_list(["a"]) == "a"
    assert bulletin.words_list(["a", "b", "c"]) == "a, b and c"
    assert bulletin.clauses(["a", "b", "c"]) == "a, b, and c"
    assert bulletin.sentence("") == "" and bulletin.sentence("it is") == "It is."
    assert bulletin.made_on("") == "date not recorded"
    assert bulletin.made_on("2026-12-19T13:05:00+00:00") == "19 December 2026"
    assert bulletin.signed_pct(2.44) == "+2.4" and bulletin.signed_pct(-2.44) == "\u22122.4"
    assert bulletin.signed_pct(-0.04) == "0.0"  # It must never print as minus zero.
    assert bulletin.as_supplied(76.0) == "76" and bulletin.as_supplied(75.5) == "75.5"
    assert bulletin.nice_step(72.1, 8) == 10 and bulletin.nice_step(250, 4) == 100 and bulletin.nice_step(0.5) == 1


def test_every_kind_of_left_out_month_is_explained():
    cov = pd.DataFrame(
        [
            {"month": pd.Period("2024-01", freq="M"), "repeated": 2, "most": 3, "state": "doubled"},
            {"month": pd.Period("2024-02", freq="M"), "repeated": 0, "most": 0, "state": "missing"},
            {"month": pd.Period("2024-03", freq="M"), "repeated": 0, "most": 1, "state": "missing"},
            {"month": pd.Period("2024-04", freq="M"), "repeated": 0, "most": 1, "state": "partial"},
            {"month": pd.Period("2024-05", freq="M"), "repeated": 0, "most": 1, "state": "held"},
            {"month": pd.Period("2024-06", freq="M"), "repeated": 0, "most": 1, "state": "used"},
        ]
    )
    assert bulletin.left_out(cov, total=6) == (
        "some facilities' January reports appear more than once, February and March are missing, "
        "not every facility reported in April, and May failed other checks"
    )


# These tests pin the figures I computed from the sample files, so a change in the code can't move them unseen.


@pytest.mark.sample
def test_the_sample_read_in_filing_order_says_so(sample_dir: Path):
    words = text_of(bulletin.render(pipeline.run(sample_dir, labels.IN_ORDER)))
    assert (
        "The month labels in the file had slipped, so each facility's reports are read as consecutive months" in words
    )
    assert "may have slipped" not in words
    assert "HMIS unit" not in words.split("What to follow up")[1].split("Where the deliveries were")[0]


@pytest.mark.sample
def test_the_sample_reads_right(sample_dir: Path):
    page = bulletin.render(pipeline.run(sample_dir))
    words = text_of(page)
    # Three levels have enough facilities for a funnel panel, so section 3 has its third figure,
    # and every source line says the figures come from the sample.
    assert "Figure 3.3" in re.findall(r'<span class="fn">([^<]+)</span>', page)
    assert all(s.endswith("(sample data).") for s in re.findall(r'<p class="src">([^<]+)</p>', page))
    assert "Prototype built from sample data for a technical exercise." in page
    for line in [
        "Nothing clearly changed this quarter. Deliveries fell by 2.4%, within their usual ups and downs.",
        "Deliveries: no clear change Facilities recorded 54,544 deliveries",
        "Deliveries 55,911 in April to June 55,911 54,544 \u22121,367 (\u22122.4%) No "
        "Newborn deaths per 1,000 live births 50.3 in April to June 50.3 50.8 +0.5 No "
        "Stillbirths per 1,000 births 27.5 in April to June 27.5 28.9 +1.4 No",
        "Provincial and district hospitals recorded 74.3% of deliveries. The 10 busiest of the 117 facilities "
        "recorded 18.1%.",
        "Places 3 to 10 are only 103 deliveries apart, so they could swap by chance from one quarter to the next. So "
        "could 13 facilities below this list, starting with Nyamasheke Health Center 1 (NYA107, 856).",
        "What the scores measure, and over which period, isn't stated. Their file has dates up to October 2025, long "
        "after these months.",
        "Facilities recorded 2,691 newborn deaths and 1,579 stillbirths this quarter. Over the 8 months counted, "
        "the newborn death rate ran from 49.1 to 51.8 per 1,000 live births.",
        "Facilities recorded 54,544 deliveries, 2.4% fewer than in April to June (55,911). That is within their usual "
        "ups and downs.",
        "Referral hospitals fell most, by 16.4%, but there are only two.",
        "The largest fall was at referral hospitals, \u221216.4%. Almost all of that is one facility, Kicukiro Health "
        "Center 2, filed as a referral hospital (KIC012): \u2212527 deliveries.",
        "The month labels may have slipped. If they have, deliveries fell by 1.2%: see Notes on the data.",
        "HMIS unit Say whether the month labels slipped. If they didn't, confirm or supply January, February and "
        "March.",
        "Every facility has 12 reports, and counting 30 days at a time from the first month gives exactly the months "
        "in the file. If the labels were made that way, what this issue calls July to September is really August to "
        "October. Read in filing order, July to September has 54,886 deliveries, 1.2% fewer than April to June, and "
        "51.0 newborn deaths per 1,000 live births.",
        "Kicukiro district Ask Kicukiro Health Center 2, filed as a referral hospital (KIC012) why it recorded 527 "
        "fewer deliveries than in April to June.",
        "Facilities recorded 50.8 newborn deaths per 1,000 live births and 28.9 stillbirths per 1,000 births.",
        "Neither differs from April to June (50.3 and 27.5) by more than chance alone could produce.",
        "District hospitals (68.3) and health centres (62.8) record about twice the newborn death rate of "
        "provincial hospitals (31.8), and about four times that of referral hospitals (15.5).",
        "The 115 facilities compared are within the expected range",
        "All 115 health centres, district hospitals and provincial hospitals sit inside the alert lines for their "
        "level (Figure 3.3).",
        "Only April to November 2024 can be counted. Every facility's January and March reports appear twice, "
        "and February is missing.",
        "62 of 117 facility names suggest a different level from the one the facility file records",
        "43 of 117 facilities score below 70%.",
        "differ between facilities about half as much as chance alone would make them differ",
        "from the five sample files shared for this exercise. Their figures look made up.",
    ]:
        assert line in words
