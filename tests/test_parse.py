"""These tests cover the one rule for each kind of column: what passes, and what gets recorded as a problem."""

import pandas as pd
import pytest

from mnh_bulletin.parse import parse_column, parse_table
from mnh_bulletin.schema import Column
from tests.helpers import raw_frame


def parse(values, kind, **extra):
    col = Column("x", kind, "test column", **extra)
    raw = pd.Series(values, dtype=str, index=range(2, len(values) + 2))
    typed, bad, _ = parse_column(raw, col)
    return typed, list(bad)


def test_percent_text_becomes_a_number_on_a_0_to_100_scale():
    typed, bad = parse(["63%", " 7% ", "100%", "0%"], "percent")
    assert list(typed["x"]) == [63.0, 7.0, 100.0, 0.0]
    assert bad == [False] * 4


@pytest.mark.parametrize("value", ["63", "101%", "-5%", "", "N/A", "6 3%"])
def test_percent_problems_are_recorded_not_guessed(value):
    typed, bad = parse([value], "percent")
    assert bad == [True]
    assert pd.isna(typed["x"].iloc[0])


def test_counts_must_be_whole_and_not_negative():
    _, bad = parse(["3", "0", "-1", "3.5", "", "three"], "count")
    assert bad == [False, False, True, True, True, True]


def test_months_must_be_real_months():
    typed, bad = parse(["2024-01", "2024-12", "2024-13", "24-01", "2024-1"], "month")
    assert bad == [False, False, True, True, True]
    assert typed["x"].iloc[0] == pd.Period("2024-01", "M")


def test_never_is_kept_as_its_own_answer():
    typed, bad = parse(["Never", "2025-03", "never", ""], "month_or_never")
    assert list(typed["x_never"]) == [True, False, False, False]
    assert pd.isna(typed["x"].iloc[0])
    assert typed["x"].iloc[1] == pd.Period("2025-03", "M")
    # Lower-case "never" and a blank are problems: I don't widen the rule on a guess.
    assert bad == [False, False, True, True]


def test_categories_accept_only_their_answers():
    typed, bad = parse(["Yes", "No", "Maybe", "yes"], "category", allowed=("No", "Yes"))
    assert bad == [False, False, True, True]
    assert list(typed["x"].astype(str)[:2]) == ["Yes", "No"]


def test_none_is_a_valid_night_shift_answer():
    typed, bad = parse(["None", "Full"], "category", allowed=("None", "Partial", "Full"), ordinal=True)
    assert bad == [False, False]
    assert typed["x"].iloc[0] == "None"


def test_a_renamed_column_stops_parsing():
    frame = raw_frame("operations", [{}]).rename(columns={"oxygen_plant": "o2_plant"})
    with pytest.raises(ValueError, match="it lacks oxygen_plant and it has o2_plant"):
        parse_table("operations", frame)
