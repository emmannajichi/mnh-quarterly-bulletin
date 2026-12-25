"""Each check catches the error it's for, and lets a clean row through."""

from mnh_bulletin import borders, checks, sources
from tests.helpers import clinical_row, data_of, facility

# These tests plant errors in the files' keys and months.


def test_a_facility_month_reported_twice_is_flagged():
    data = data_of(clinical_neonatal=[clinical_row(), clinical_row(), clinical_row(month="2024-02")])
    finding = checks.check_one_row_per_facility_month(data)
    assert finding.failed == 2
    assert set(finding.rows["line"]) == {2, 3}


def test_a_gap_between_months_is_flagged():
    data = data_of(
        facilities=[facility()], clinical_neonatal=[clinical_row(month="2024-01"), clinical_row(month="2024-03")]
    )
    finding = checks.check_no_missing_months(data)
    assert finding.failed == 1
    assert finding.rows["reporting_month"].tolist() == ["2024-02"]


def test_an_orphan_id_is_flagged():
    data = data_of(facilities=[facility()], governance=[{"facility_id": "XYZ999"}])
    finding = checks.check_same_facilities_everywhere(data)
    # XYZ999 is an orphan, and GAS001 is missing from governance: two problems.
    assert finding.failed == 2


def test_a_shared_prefix_is_flagged():
    data = data_of(
        facilities=[
            facility("NYA001", district="Nyarugenge"),
            facility("NYA002", district="Nyanza", province="Southern"),
            facility("GAS003"),
        ]
    )
    finding = checks.check_prefix_identifies_district(data)
    assert finding.failed == 2
    assert set(finding.rows["facility_id"]) == {"NYA001", "NYA002"}


# These tests plant errors in districts, provinces and GPS points.


def test_an_unknown_district_is_flagged():
    data = data_of(facilities=[facility(), facility("KIG002", district="Kigal")])
    assert checks.check_district_names(data).failed == 1


def test_a_district_in_the_wrong_province_is_flagged():
    data = data_of(facilities=[facility(), facility("HUY002", district="Huye", province="Kigali City")])
    finding = checks.check_district_in_province(data)
    assert finding.failed == 1
    assert "Huye is in Southern" in finding.rows["detail"].iloc[0]


def test_a_point_outside_rwanda_is_flagged():
    # Bukavu, over the border in the Democratic Republic of the Congo, sits inside
    # the box around Rwanda. The old check, which only knew the box, let it through.
    data = data_of(facilities=[facility(), facility("GAS002", lat=-2.52, lon=28.80)])
    finding = checks.check_gps_inside_rwanda(data)
    assert finding.failed == 1
    assert "km outside Rwanda" in finding.rows["detail"].iloc[0]


def test_a_point_in_another_province_is_flagged():
    data = data_of(
        facilities=[
            facility(lat=-1.9525, lon=30.115),  # This point is in the middle of Kigali.
            facility(
                "GAS002", lat=-2.596, lon=29.739
            ),  # This point is in Huye, but the facility is filed under Kigali.
            facility("GAS003", lat=-0.5, lon=30.0),  # This point is abroad, so the check before this one reports it.
        ]
    )
    finding = checks.check_gps_in_own_province(data)
    assert (finding.checked, finding.failed) == (2, 1)
    assert finding.rows["detail"].iloc[0] == "in Southern, not City of Kigali"


def test_the_provinces_are_where_their_towns_are():
    # Town centres, in degrees: a wrong or swapped outline would move at least one of them.
    # Each point is in a town whose province I know: Kigali, Rwamagana, Musanze, Huye and Karongi, in that order.
    towns = {
        "City of Kigali": (-1.944, 30.062),
        "Eastern": (-1.949, 30.435),
        "Northern": (-1.499, 29.635),
        "Southern": (-2.596, 29.739),
        "Western": (-2.060, 29.348),
    }
    assert {name: borders.province_at(*point) for name, point in towns.items()} == {name: name for name in towns}


def test_distance_is_right_on_a_known_pair():
    # One degree of latitude is about 111 km anywhere on Earth.
    assert abs(checks.haversine_km(-1.0, 30.0, -2.0, 30.0) - 111.2) < 0.5


# These tests plant names that disagree with their level.


def test_a_health_center_name_at_a_referral_tier_is_flagged():
    data = data_of(
        facilities=[
            facility(name="Gasabo Hospital", tier="District"),
            facility("GAS002", name="Gasabo Health Center 1", tier="Referral"),
            facility("GAS003", name="Gasabo Health Center 2", tier="Health Center"),
        ]
    )
    finding = checks.check_name_matches_tier(data)
    assert finding.failed == 1
    assert finding.rows["facility_id"].tolist() == ["GAS002"]


# These tests plant counts that don't add up.


def test_births_that_dont_add_up_are_flagged():
    data = data_of(clinical_neonatal=[clinical_row(), clinical_row(month="2024-02", live_births=98)])
    finding = checks.check_births_add_up(data)
    assert finding.failed == 1
    assert finding.rows["detail"].iloc[0] == "off by 1"


def test_deaths_by_age_must_equal_deaths_by_cause():
    data = data_of(clinical_neonatal=[clinical_row(death_other=2)])
    assert checks.check_deaths_by_age_equal_by_cause(data).failed == 1


def test_more_deaths_than_live_births_is_flagged():
    row = clinical_row(
        total_deliveries=5,
        live_births=3,
        stillbirths=2,
        neonatal_deaths_0_7d=4,
        neonatal_deaths_8_28d=0,
        death_birth_asphyxia=4,
        death_prematurity=0,
        death_sepsis=0,
        death_other=0,
        preterm_births_28_32w=0,
        preterm_births_32_37w=1,
        apgar_less_7_at_5min=1,
        birth_weight_less_2500g=1,
    )
    finding = checks.check_no_part_exceeds_whole(data_of(clinical_neonatal=[row]))
    assert finding.rows["detail"].tolist() == ["newborn deaths > live births"]


def test_a_clean_clinical_row_passes_every_arithmetic_rule():
    data = data_of(clinical_neonatal=[clinical_row()])
    for check in (
        checks.check_births_add_up,
        checks.check_deaths_by_age_equal_by_cause,
        checks.check_no_part_exceeds_whole,
    ):
        assert check(data).passed


# These tests plant answers that contradict each other in the files with one row for each facility.


def test_nicu_yes_without_beds_is_flagged():
    data = data_of(
        facilities=[
            facility(nicu_available="Yes", nicu_beds=0),
            facility("GAS002", nicu_available="Partial", nicu_beds=0),
        ]
    )
    assert checks.check_nicu_beds_match_nicu(data).failed == 1


def test_never_trained_with_trained_nurses_is_flagged():
    data = data_of(
        healthcare_workers=[
            {
                "facility_id": "GAS001",
                "last_neonatal_training_date": "Never",
                "neonatal_trained_nurses": 2,
                "total_nurses": 9,
            },
            {
                "facility_id": "GAS002",
                "last_neonatal_training_date": "Never",
                "neonatal_trained_nurses": 0,
                "total_nurses": 9,
            },
        ]
    )
    assert checks.check_never_trained_means_no_trained_nurses(data).failed == 1


def test_no_protocol_with_a_date_is_flagged():
    data = data_of(
        governance=[{"facility_id": "GAS001", "newborn_protocol_exists": "No", "protocol_last_updated": "2024-05"}]
    )
    assert checks.check_no_protocol_means_never_updated(data).failed == 1


def test_an_outlier_month_is_flagged():
    months = [f"2024-{m:02d}" for m in range(1, 12)]
    rows = [clinical_row(month=m) for m in months]
    rows.append(clinical_row(month="2024-12", total_deliveries=400, live_births=397))
    finding = checks.check_monthly_outliers(data_of(clinical_neonatal=rows))
    assert finding.rows["reporting_month"].tolist() == ["2024-12"]


# This part shows what a default pandas read would lose.


def test_a_default_pandas_read_loses_the_word_none(tmp_path):
    rows = [
        {"facility_id": "GAS001", "night_shift_coverage": "None"},
        {"facility_id": "GAS002", "night_shift_coverage": "Full"},
    ]
    data = data_of(healthcare_workers=rows)
    data.raw["healthcare_workers"].to_csv(tmp_path / "healthcare_workers.csv", index=False)
    finding = checks.check_pandas_defaults_keep_answers(data, tmp_path)
    assert finding.failed == 1
    assert finding.rows["facility_id"].tolist() == ["GAS001"]


# These tests plant an error for each check that the tests above leave out.


def test_inputs_are_recorded_and_compared_with_the_sample():
    same = dict(sources.SAMPLE_SHA256)
    finding = checks.check_inputs_recorded(same)
    assert finding.passed and finding.result.startswith("All 5 match the sample")
    other = {**same, "operations": "0" * 64}
    finding = checks.check_inputs_recorded(other)
    # Another export is expected, not a failure: it's recorded and named.
    assert finding.passed and finding.result.startswith("4 of 5 match")


def test_a_facility_listed_twice_in_a_snapshot_file_is_flagged():
    ids = [{"facility_id": "GAS001"}, {"facility_id": "GAS002"}]
    data = data_of(
        facilities=[facility(), facility("GAS002")],
        governance=[*ids, {"facility_id": "GAS002"}],
        healthcare_workers=ids,
        operations=ids,
    )
    finding = checks.check_one_row_per_facility(data)
    assert finding.failed == 2
    assert set(finding.rows["table"]) == {"governance"}
    assert finding.rows["facility_id"].tolist() == ["GAS002", "GAS002"]


def test_an_id_of_the_wrong_shape_is_flagged_not_a_crash():
    data = data_of(facilities=[facility("GAS001"), facility("GAS0A2"), facility("gas003")])
    finding = checks.check_facility_id_format(data)
    assert finding.failed == 2
    assert finding.rows["facility_id"].tolist() == ["GAS0A2", "gas003"]
    assert "numbered" not in finding.result


def test_ids_numbered_in_file_order_are_noted():
    data = data_of(facilities=[facility("GAS001"), facility("GAS002")])
    finding = checks.check_facility_id_format(data)
    assert finding.passed and "numbered 001 to 002" in finding.result


def test_a_cell_that_breaks_its_columns_rule_is_flagged():
    data = data_of(
        governance=[{"facility_id": "GAS001", "hmis_reporting_completeness": "lots"}, {"facility_id": "GAS002"}]
    )
    finding = checks.check_cells_parse(data)
    assert finding.failed == 1
    assert finding.rows["line"].tolist() == [2]
    assert finding.rows["detail"].iloc[0].startswith("hmis_reporting_completeness: not a percentage")


def gasabo_and_huye(gas003_at: tuple[float, float]):
    """Make three facilities around Kigali and three in Huye, about 80 km south-west."""
    lat, lon = gas003_at
    huye = {"district": "Huye", "province": "Southern"}
    return data_of(
        facilities=[
            facility("GAS001", lat=-1.94, lon=30.10),
            facility("GAS002", lat=-1.92, lon=30.12),
            facility("GAS003", lat=lat, lon=lon),
            facility("HUY004", lat=-2.60, lon=29.74, **huye),
            facility("HUY005", lat=-2.59, lon=29.75, **huye),
            facility("HUY006", lat=-2.61, lon=29.73, **huye),
        ]
    )


def test_facilities_that_cluster_by_district_pass():
    assert checks.check_gps_clusters_by_district(gasabo_and_huye((-1.93, 30.11))).passed


def test_a_facility_placed_in_another_district_is_flagged():
    finding = checks.check_gps_clusters_by_district(gasabo_and_huye((-2.60, 29.745)))
    assert finding.rows["facility_id"].tolist() == ["GAS003"]


def test_a_facility_alone_in_its_district_is_not_judged():
    data = data_of(
        facilities=[
            facility("GAS001"),
            facility("GAS002", lat=-1.92, lon=30.12),
            facility("HUY003", district="Huye", province="Southern", lat=-2.6, lon=29.74),
        ]
    )
    finding = checks.check_gps_clusters_by_district(data)
    assert finding.checked == 2 and finding.passed


def test_more_working_incubators_than_incubators_is_flagged():
    data = data_of(
        facilities=[
            facility(incubators_functional=3, incubators_total=2),
            facility("GAS002", incubators_functional=2, incubators_total=2),
        ]
    )
    finding = checks.check_functional_incubators_within_total(data)
    assert finding.rows["facility_id"].tolist() == ["GAS001"]


def test_more_trained_nurses_than_nurses_is_flagged():
    data = data_of(
        healthcare_workers=[
            {"facility_id": "GAS001", "neonatal_trained_nurses": 6, "total_nurses": 5},
            {"facility_id": "GAS002", "neonatal_trained_nurses": 5, "total_nurses": 5},
        ]
    )
    finding = checks.check_trained_nurses_within_total(data)
    assert finding.rows["facility_id"].tolist() == ["GAS001"]


def test_stockouts_longer_than_a_month_are_flagged():
    data = data_of(
        operations=[
            {"facility_id": "GAS001", "essential_drugs_stockouts_days": 40},
            {"facility_id": "GAS002", "essential_drugs_stockouts_days": 31},
        ]
    )
    finding = checks.check_stockout_days_fit_a_month(data)
    assert finding.rows["facility_id"].tolist() == ["GAS001"]
    assert "highest 40" in finding.result


def test_a_staffing_ratio_that_rebuilds_passes_and_one_that_doesnt_is_flagged():
    # With 10 nurses and 10 midwives over two months of 100 deliveries, the ratio is 20 / 200 = 0.1.
    staff = {"total_nurses": 10, "midwives": 10}
    data = data_of(
        healthcare_workers=[
            {"facility_id": "GAS001", "staff_per_delivery_2024": 0.1, **staff},
            {"facility_id": "GAS002", "staff_per_delivery_2024": 0.37, **staff},
        ],
        clinical_neonatal=[
            clinical_row(fid, month) for fid in ("GAS001", "GAS002") for month in ("2024-01", "2024-02")
        ],
    )
    finding = checks.check_staffing_ratio_rebuilds(data)
    assert finding.failed == 1
    assert finding.rows["facility_id"].tolist() == ["GAS002"]
    assert "matches 1 of 2" in finding.result
