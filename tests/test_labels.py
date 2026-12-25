"""These tests cover the doubled months: were they filed twice, or did their labels slip by counting 30 days at a
time?"""

import pandas as pd
import pytest

from mnh_bulletin import checks, labels, pipeline
from tests.helpers import clinical_row, data_of, facility

SLIPPED = ["2024-01", "2024-01", "2024-03", "2024-03", *(f"2024-{m:02d}" for m in range(4, 12))]
CALENDAR = [f"2024-{m:02d}" for m in range(1, 13)]


def clinical(months, facilities=("GAS001", "GAS002")):
    rows = [clinical_row(f, m, total_deliveries=100 + k) for f in facilities for k, m in enumerate(months)]
    ids = [{"facility_id": f} for f in facilities]
    data = data_of(
        clinical_neonatal=rows,
        facilities=[facility(f) for f in facilities],
        governance=ids,
        healthcare_workers=ids,
        operations=ids,
    )
    return data.typed["clinical_neonatal"], data


def test_thirty_day_steps_give_two_januaries_and_no_february():
    assert [str(m) for m in labels.stepped_months(pd.Period("2024-01", freq="M"), 12)] == SLIPPED


TEN = tuple(f"GAS{n:03d}" for n in range(1, 11))


def test_the_slip_is_seen_when_nearly_every_facility_follows_it():
    assert labels.slipped(clinical(SLIPPED)[0])
    assert not labels.slipped(clinical(CALENDAR)[0])
    # One facility in ten lost its October report. The warning has to survive that.
    rows, _ = clinical(SLIPPED, TEN)
    one_lost = rows.drop(rows.index[10])
    assert labels.slipped(one_lost) and len(labels.followers(one_lost)) == 9
    # Nobody can say which month each of its other reports belongs to, so reading in order stops and names it.
    with pytest.raises(ValueError, match="30-day steps: GAS001"):
        labels.in_order(one_lost)
    # With two in ten off the pattern, the export probably isn't the cause.
    two_lost = one_lost.drop(rows.index[22])
    assert not labels.slipped(two_lost)


def test_a_file_sorted_newest_first_reads_the_same():
    rows, _ = clinical(SLIPPED)
    newest_first = rows.iloc[::-1]
    assert labels.slipped(newest_first)
    read = labels.in_order(newest_first)
    assert (
        read["reporting_month"].astype(str).to_dict() == labels.in_order(rows)["reporting_month"].astype(str).to_dict()
    )


def test_rows_in_no_order_get_the_warning_and_no_comparison():
    rows, _ = clinical(SLIPPED)
    shuffled = rows.iloc[[5, 0, 1, 2, 3, 4, *range(6, 24)]]
    assert labels.slipped(shuffled) and labels.readings(shuffled).empty
    with pytest.raises(ValueError, match="30-day steps: GAS001"):
        labels.in_order(shuffled)


def test_a_few_months_that_agree_with_the_calendar_are_not_a_slip():
    assert not labels.slipped(clinical(["2024-04", "2024-05", "2024-06"])[0])


def test_no_rows_or_an_unreadable_month_is_not_a_slip():
    rows, _ = clinical(SLIPPED)
    assert not labels.slipped(rows.iloc[0:0])
    rows["reporting_month"] = pd.Series(pd.PeriodIndex([pd.NaT] * len(rows), freq="M"), index=rows.index)
    assert not labels.slipped(rows)


def test_reading_in_order_gives_a_full_year_and_moves_no_other_value():
    rows, _ = clinical(SLIPPED)
    read = labels.in_order(rows)
    assert read.groupby("facility_id", observed=True)["reporting_month"].apply(
        lambda s: [str(m) for m in s]
    ).tolist() == [
        CALENDAR,
        CALENDAR,
    ]
    pd.testing.assert_frame_equal(read.drop(columns="reporting_month"), rows.drop(columns="reporting_month"))


def test_months_that_did_not_slip_cannot_be_read_in_order(made_up_dir):
    with pytest.raises(ValueError, match="30-day steps"):
        labels.in_order(clinical(CALENDAR)[0])
    with pytest.raises(ValueError, match="30-day steps"):
        pipeline.run(made_up_dir, labels.IN_ORDER)


def test_the_two_readings_are_compared_quarter_by_quarter():
    rows, _ = clinical(SLIPPED, facilities=("GAS001",))
    both = labels.readings(rows).set_index(["reading", "quarter"])["deliveries"]
    assert both["as-filed", "2024 Q1"] == 100 + 101 + 102 + 103
    assert both["in-order", "2024 Q1"] == 100 + 101 + 102
    assert both["in-order", "2024 Q4"] == 109 + 110 + 111
    assert labels.readings(clinical(CALENDAR)[0]).empty


def test_the_check_names_the_likely_cause_only_when_it_fits():
    assert "labels may have slipped" in checks.check_one_row_per_facility_month(clinical(SLIPPED)[1]).result
    twice = clinical(["2024-04", "2024-04", "2024-05"])[1]
    assert "slipped" not in checks.check_one_row_per_facility_month(twice).result
