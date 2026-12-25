"""These tests cover what the bulletin does with each failed row: hold it back, repair it, or flag it."""

import pandas as pd

from mnh_bulletin import checks, prepare
from tests.helpers import clinical_row, data_of, facility


def three_months(**overrides):
    """Make two health centres with rows from April to June, which keep every rule unless a test overrides one."""
    facilities = [
        facility("GAS001", name="Gasabo Health Center 1", tier="Health Center"),
        facility("GAS002", name="Gasabo Health Center 2", tier="Health Center", lat=-1.92, lon=30.12),
    ]
    clinical = [clinical_row(fid, m) for fid in ("GAS001", "GAS002") for m in ("2024-04", "2024-05", "2024-06")]
    tables = {"facilities": facilities, "clinical_neonatal": clinical}
    tables.update(overrides)
    ids = [{"facility_id": f["facility_id"]} for f in tables["facilities"]]
    return data_of(governance=ids, healthcare_workers=ids, operations=ids, **tables)


def treated_of(data):
    return prepare.treatment(
        [
            check(data)
            for check in (
                checks.check_one_row_per_facility_month,
                checks.check_no_missing_months,
                checks.check_births_add_up,
                checks.check_gps_inside_rwanda,
                checks.check_name_matches_tier,
                checks.check_monthly_outliers,
            )
        ]
    )


def test_a_clean_dataset_treats_nothing():
    data = three_months()
    treated = treated_of(data)
    assert treated.empty and list(treated.columns) == prepare.TREATMENT_COLUMNS
    assert prepare.query_list(treated).empty
    assert len(prepare.usable_clinical(data, treated)) == 6
    assert prepare.withheld_months(data).empty


def test_hard_rows_are_held_back_soft_rows_flagged_names_and_places_repaired():
    facilities = [
        facility("GAS001", name="Gasabo Health Center 1", tier="Referral"),  # The name and the level disagree.
        facility("GAS002", name="Gasabo Health Center 2", tier="Health Center", lat=-0.9, lon=30.1),
    ]
    clinical = [clinical_row(fid, m) for fid in ("GAS001", "GAS002") for m in ("2024-04", "2024-05", "2024-06")]
    clinical[1] = clinical_row("GAS001", "2024-05", live_births=98)  # Its births no longer add up, which breaks C16.
    treated = treated_of(three_months(facilities=facilities, clinical_neonatal=clinical))
    by_check = treated.groupby("check")["treatment"].first()
    assert by_check["C16"] == prepare.HOLD
    assert by_check["C12"] == prepare.REPAIR_PLACE
    assert by_check["C15"] == prepare.REPAIR_NAME


def test_a_held_back_row_leaves_the_usable_rows():
    clinical = [clinical_row(fid, m) for fid in ("GAS001", "GAS002") for m in ("2024-04", "2024-05", "2024-06")]
    clinical[1] = clinical_row("GAS001", "2024-05", live_births=98)  # This is line 3 of the file.
    data = three_months(clinical_neonatal=clinical)
    treated = treated_of(data)
    usable = prepare.usable_clinical(data, treated)
    assert len(usable) == 5 and 3 not in usable.index
    q = prepare.query_list(treated)
    assert q[["facility_id", "reporting_month", "checks", "lines"]].values.tolist() == [
        ["GAS001", "2024-05", "C16", "3"]
    ]


def test_a_doubled_month_is_one_query_with_both_lines():
    clinical = [clinical_row(fid, m) for fid in ("GAS001", "GAS002") for m in ("2024-04", "2024-05", "2024-06")]
    clinical.append(clinical_row("GAS002", "2024-06", total_deliveries=90, live_births=87))
    data = three_months(clinical_neonatal=clinical)
    q = prepare.query_list(treated_of(data))
    assert q[["facility_id", "reporting_month", "lines"]].values.tolist() == [["GAS002", "2024-06", "7, 8"]]
    # The month is withheld for everyone: the facility's two rows can't be told apart.
    assert prepare.withheld_months(data).to_dict("records") == [
        {"month": "2024-06", "rows": 3, "facilities reporting": 2, "why": "1 facility reported twice"}
    ]
    assert pd.Period("2024-06", "M") not in prepare.clean_months(data)


def test_missing_months_are_named_with_their_reason():
    clinical = [clinical_row("GAS001", m) for m in ("2024-04", "2024-06")]
    clinical += [clinical_row("GAS002", m) for m in ("2024-04", "2024-05", "2024-06")]
    data = three_months(clinical_neonatal=clinical)
    months = prepare.withheld_months(data)
    assert months.to_dict("records") == [
        {"month": "2024-05", "rows": 1, "facilities reporting": 1, "why": "1 facility didn't report (GAS001)"}
    ]
    q = prepare.query_list(treated_of(data))
    assert q[["facility_id", "reporting_month", "lines"]].values.tolist() == [["GAS001", "2024-05", ""]]


def test_a_month_nobody_reported_is_named():
    clinical = [clinical_row(fid, m) for fid in ("GAS001", "GAS002") for m in ("2024-04", "2024-06")]
    months = prepare.withheld_months(three_months(clinical_neonatal=clinical))
    assert months["why"].tolist() == ["no report from any of the 2 facilities"]


def test_names_are_shown_with_their_level():
    facilities = [
        facility("GAS001", name="Gasabo Health Center 1", tier="Referral"),
        facility("GAS002", name="Gasabo Health Center 2", tier="Health Center", lat=-1.92, lon=30.12),
    ]
    data = three_months(facilities=facilities)
    repairs = prepare.name_repairs(data, treated_of(data))
    assert repairs.to_dict("records") == [
        {
            "facility_id": "GAS001",
            "name as filed": "Gasabo Health Center 1",
            "tier": "Referral",
            "shown as": "Gasabo Health Center 1 (Referral hospital, Gasabo)",
        }
    ]


def test_levels_sort_lowest_first_with_all_tiers_last():
    order = prepare.ordered_levels(pd.Series(["All tiers", "Referral", "Health Center"]))
    assert order.tolist() == [5, 3, 0]
