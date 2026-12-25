"""These tests cover the bulletin's metrics: the statistics on known values, the arithmetic on a
tiny hand-made dataset, and the real data's Q3 numbers pinned.

As in test_sample.py, a pinned number that moves fails the test, so no figure in the bulletin
changes without someone noticing.
"""

import math

import pandas as pd
import pytest

from mnh_bulletin import metrics as m
from tests.helpers import clean_clinical, clinical_row, data_of

# The tiny dataset and the sample both report this quarter against the one before it.
Q3, Q2 = "2024 Q3", "2024 Q2"

# These are exact (chi-squared) 95% intervals for a Poisson count, from published tables.
EXACT = {5: (1.6235, 11.6683), 10: (4.7954, 18.3904), 100: (81.3644, 121.6299)}


def exact_interval(count: int) -> tuple[float, float]:
    """Find the exact 95% interval, by halving a range until each limit is pinned down.

    It's slow and needs no statistics library, so it's fine here and I wouldn't use it in the
    bulletin's own code.
    """

    def at_most(k: int, mean: float) -> float:
        term = total = math.exp(-mean)
        for j in range(1, k + 1):
            term *= mean / j
            total += term
        return total

    def halve(too_small, low: float, high: float) -> float:
        for _ in range(60):
            middle = (low + high) / 2
            low, high = (middle, high) if too_small(middle) else (low, middle)
        return low

    return (
        halve(lambda mean: 1 - at_most(count - 1, mean) < 0.025, 0, count),
        halve(lambda mean: at_most(count, mean) > 0.025, count, 3 * count + 12),
    )


@pytest.mark.parametrize("count", sorted(EXACT))
def test_my_exact_interval_matches_the_published_tables(count):
    for mine, published in zip(exact_interval(count), EXACT[count], strict=True):
        assert math.isclose(mine, published, rel_tol=1e-4)


def test_byar_is_within_one_percent_of_exact_from_five_events_up():
    for count in range(5, 401):
        for quick, exact in zip(m.byar_interval(count), exact_interval(count), strict=True):
            assert math.isclose(quick, exact, rel_tol=0.01), count
    # Below five it drifts, and at a single event the lower limit is no use at all.
    assert m.byar_interval(1)[0] < 0.6 * exact_interval(1)[0]


def test_byar_zero_and_negative():
    low, high = m.byar_interval(0)
    assert low == 0 and math.isclose(high, 3.689, rel_tol=0.02)
    with pytest.raises(ValueError):
        m.byar_interval(-1)


def test_rate_and_its_interval():
    r = m.rate(50, 1000)
    assert r.value == 50.0 and r.low < 50 < r.high
    with pytest.raises(ValueError):
        m.rate(1, 0)


def test_within_chance():
    # By pure chance, two counts of about 1,500 can be 106 apart. When facilities move six times more than that, the
    # limit grows by the square root of six, to about 260.
    assert m.within_chance(1500, 1450, spread=1)
    assert not m.within_chance(1500, 1300, spread=1)
    assert m.within_chance(1500, 1300, spread=6)
    assert not m.within_chance(1500, 1200, spread=6)


def quarters_of(counts: dict[str, tuple[int, int]]) -> pd.DataFrame:
    """Make clean rows for facilities with these deliveries in the two quarters, split evenly over the months."""
    rows = [
        {"facility_id": fid, "quarter": q, "total_deliveries": total}
        for fid, pair in counts.items()
        for q, total in zip((Q2, Q3), pair, strict=True)
    ]
    return pd.DataFrame(rows)


def test_the_spread_is_how_much_more_facilities_move_than_chance():
    """The typical facility here has as many births in one quarter as in the other. The middle one of the five moves
    from 100 to 140: 20 away from an even split of 240, where chance has a variance of 60. That is 6.67, against the
    0.455 that chance alone would put in the middle."""
    c = quarters_of({"A": (100, 100), "B": (100, 100), "C": (100, 140), "D": (140, 100), "E": (100, 160)})
    assert math.isclose(m.delivery_spread(c, Q3, Q2), 400 / 60 / 0.4549)
    # Births do come partly by chance, so the spread never falls below 1.
    assert m.delivery_spread(quarters_of({"A": (100, 100), "B": (90, 90)}), Q3, Q2) == 1.0


def test_a_rise_every_facility_shares_is_not_noise():
    """When every facility records a fifth more births, that is the clearest change there is."""
    c = quarters_of({f"F{n}": (100 * n, 120 * n) for n in range(1, 9)})
    assert m.delivery_spread(c, Q3, Q2) == 1.0
    assert not m.deliveries_change(c, Q3, Q2)["within chance"]


def test_one_facility_cannot_hide_its_own_fall():
    """Forty facilities move a little, some up and some down, and a big one closes. A spread worked out as a mean would
    grow with that one fall until the fall looked normal. The middle value hardly moves, so the change stays clear."""
    steady = {f"F{n:02d}": (500, 500 + 4 * (n - 20)) for n in range(41)}
    open_, closed = quarters_of({**steady, "BIG": (1500, 1500)}), quarters_of({**steady, "BIG": (1500, 0)})
    assert m.delivery_spread(closed, Q3, Q2) < 1.5 * m.delivery_spread(open_, Q3, Q2)
    assert m.deliveries_change(open_, Q3, Q2)["within chance"]
    assert not m.deliveries_change(closed, Q3, Q2)["within chance"]


# These tests use a dataset small enough to work out by hand.


def tiny():
    """Make two facilities with one row a month each, from April to September 2024."""
    facilities = [
        {"facility_id": "GAS001", "facility_name": "Gasabo Hospital", "tier_level": "District"},
        {"facility_id": "GAS002", "facility_name": "Gasabo Health Center 1", "tier_level": "Health Center"},
    ]
    months = ["2024-04", "2024-05", "2024-06", "2024-07", "2024-08", "2024-09"]
    clinical = [clinical_row("GAS001", mo) for mo in months]
    clinical += [
        clinical_row(
            "GAS002",
            mo,
            total_deliveries=50,
            live_births=48,
            stillbirths=2,
            neonatal_deaths_0_7d=1,
            neonatal_deaths_8_28d=1,
            death_birth_asphyxia=1,
            death_prematurity=1,
            death_sepsis=0,
            death_other=0,
        )
        for mo in months
    ]
    ids = [{"facility_id": f["facility_id"]} for f in facilities]
    return data_of(
        facilities=facilities, clinical_neonatal=clinical, governance=ids, healthcare_workers=ids, operations=ids
    )


def test_deliveries_sum_by_tier():
    c = clean_clinical(tiny())
    d = m.deliveries(c, Q3, Q2).set_index("tier")
    assert d.loc["District", "2024 Q3"] == 300  # That is three months of 100.
    assert d.loc["Health Center", "2024 Q3"] == 150  # That is three months of 50.
    assert d.loc["All tiers", "change"] == 0


def test_top_ten_orders_and_labels():
    data = tiny()
    t = m.top_ten(clean_clinical(data), m.facility_labels(data), Q3, Q2, spread=1)
    assert t["facility_id"].tolist() == ["GAS001", "GAS002"]
    assert t.loc[0, "tier"] == "District"
    assert not t.loc[0, "near-tie with next"]  # A count of 300 against 150 is no tie.


def test_newborn_rates_arithmetic():
    rates = m.newborn_rates(clean_clinical(tiny()), Q3).set_index("tier")
    # The district hospital has 4 deaths a month over 97 live births, so 12 over 291 in a quarter.
    assert rates.loc["District", "deaths per 1,000"] == round(1000 * 12 / 291, 1)
    assert rates.loc["All tiers", "newborn deaths"] == 12 + 6


# These tests pin the figures I computed from the sample files.


@pytest.fixture(scope="module")
def real(sample_data):
    return sample_data, clean_clinical(sample_data)


@pytest.mark.sample
def test_real_deliveries(real):
    _, c = real
    d = m.deliveries(c, Q3, Q2).set_index("tier")
    assert d.loc["All tiers", "2024 Q2"] == 55911
    assert d.loc["All tiers", "2024 Q3"] == 54544


@pytest.mark.sample
def test_real_top_ten(real):
    data, c = real
    t = m.top_ten(c, m.facility_labels(data), Q3, Q2, m.delivery_spread(c, Q3, Q2))
    assert len(t) == 10
    assert t.loc[0, "facility_id"] == "NYA004" and t.loc[0, "deliveries"] == 1505
    assert t.loc[1, "tier"] == "Referral"  # Its name says health centre, but the filed level wins.
    # Places 3 to 10 are one group: even its first and last are within chance of each other. So is the eleventh place,
    # three deliveries behind the tenth, so the flag is set all the way down.
    assert t.loc[2:9, "near-tie with next"].all() and not t.loc[0:1, "near-tie with next"].any()
    assert m.within_chance(t.loc[2, "deliveries"], t.loc[9, "deliveries"], m.delivery_spread(c, Q3, Q2))
    below = m.just_below(c, m.facility_labels(data), Q3, m.delivery_spread(c, Q3, Q2), t)
    assert (below["facility_id"], below["deliveries"], below["how many"]) == ("NYA107", 856, 13)


@pytest.mark.sample
def test_a_closed_hospital_is_a_clear_fall(real):
    """The question a health minister would ask: if the second-busiest hospital closed, would the page notice?"""
    _, c = real
    closed = c.assign(
        total_deliveries=c["total_deliveries"].where((c["facility_id"] != "KIC012") | (c["quarter"] != Q3), 0)
    )
    ch = m.deliveries_change(closed, Q3, Q2)
    assert (ch["change"], ch["spread"], ch["within chance"]) == (-2584, 6.54, False)


def test_the_fall_in_deliveries_is_within_facilities_usual_moves(real):
    """My first version treated deliveries as pure chance and called this fall clear. Facilities move about six times
    more than that between the two quarters, so it isn't."""
    _, c = real
    ch = m.deliveries_change(c, Q3, Q2)
    assert (ch["previous"], ch["current"], ch["change"]) == (55911, 54544, -1367)
    assert (ch["spread"], ch["limit"], ch["within chance"]) == (6.54, 1666, True)
    assert not m.within_chance(ch["current"], ch["previous"], spread=1)


def test_a_rise_in_every_facility_is_clear(real):
    _, c = real
    more = c.assign(total_deliveries=c["total_deliveries"] + 20 * (c["quarter"] == Q3))
    assert not m.deliveries_change(more, Q3, Q2)["within chance"]


@pytest.mark.sample
def test_real_rates(real):
    _, c = real
    r = m.newborn_rates(c, Q3).set_index("tier")
    assert r.loc["All tiers", "deaths per 1,000"] == 50.8
    assert r.loc["All tiers", "stillbirths per 1,000"] == 28.9
    assert r.loc["Referral", "deaths per 1,000"] == 15.5
    change = m.rate_change(c, "newborn_deaths", "live_births", Q3, Q2)
    assert change["within chance"] and change["previous"] == 50.3


@pytest.mark.sample
def test_real_rates_and_their_change(real):
    _, c = real
    r = m.rate(c["newborn_deaths"].sum(), c["live_births"].sum())
    assert round(r.value, 1) == 50.4  # This covers April to November.


@pytest.mark.sample
def test_real_completeness(real):
    data, _ = real
    comp = m.completeness(data)
    assert comp["supplied lowest %"] == 50 and comp["supplied highest %"] == 99
    assert comp["months received (every facility)"] == [10]


# These tests check the trend and the funnel charts' limits.


def test_funnel_limits_known_value():
    low, high = m.funnel_limits(0.05, 400, m.Z95)
    se = math.sqrt(0.05 * 0.95 / 400)
    assert math.isclose(float(high), 0.05 + 1.959964 * se)
    assert math.isclose(float(low), 0.05 - 1.959964 * se)
    low, _ = m.funnel_limits(0.01, 10, m.Z998)
    assert float(low) == 0.0  # The limit stops at zero, because a rate can't go below it.


def test_funnel_flags_a_planted_outlier():
    """Make two district hospitals, one recording ten times the deaths of the other."""
    facilities = [
        {"facility_id": "GAS001", "facility_name": "Gasabo Hospital", "tier_level": "District"},
        {"facility_id": "GAS002", "facility_name": "Gasabo Hospital 2", "tier_level": "District"},
    ]
    months = ["2024-07", "2024-08", "2024-09"]
    clinical = [clinical_row("GAS001", mo, neonatal_deaths_0_7d=2, neonatal_deaths_8_28d=0) for mo in months]
    clinical += [clinical_row("GAS002", mo, neonatal_deaths_0_7d=15, neonatal_deaths_8_28d=5) for mo in months]
    ids = [{"facility_id": f["facility_id"]} for f in facilities]
    data = data_of(
        facilities=facilities, clinical_neonatal=clinical, governance=ids, healthcare_workers=ids, operations=ids
    )
    f = m.facility_funnel(clean_clinical(data), m.facility_labels(data), Q3).set_index("facility_id")
    assert f.loc["GAS002", "position"] == "above the action line"
    assert f.loc["GAS001", "position"] == "below the action line"


@pytest.mark.sample
def test_real_monthly_trend(real):
    _, c = real
    t = m.monthly_rates(c)
    assert len(t) == 8  # Only April to November can be used.
    assert t["rate"].tolist()[0] == 49.1 and t["rate"].tolist()[-1] == 49.3


@pytest.mark.sample
def test_real_funnel_has_no_outlier(real):
    data, c = real
    labels = m.facility_labels(data)
    deaths = m.facility_funnel(c, labels, Q3)
    assert (deaths["position"] == "inside the lines").all()
    still = m.facility_funnel(c, labels, Q3, events="stillbirths", base="total_deliveries").set_index("facility_id")
    assert still.loc["NGO098", "position"] == "below the alert line"
    assert (still["position"] != "inside the lines").sum() == 1


def test_dispersion_arithmetic():
    f = pd.DataFrame(
        {
            "tier": ["A"] * 4,
            "z": [1.0, -1.0, 2.0, 0.0],
            "position": ["inside the lines", "inside the lines", "above the alert line", "inside the lines"],
        }
    )
    assert m.dispersion(f) == {
        "facilities": 4,
        "dispersion": 1.5,
        "lines too narrow": False,
        "outside the alert lines": 1,
        "expected by chance": 0.2,
    }
    assert m.dispersion(f, ["B"])["facilities"] == 0


@pytest.mark.sample
def test_real_facilities_vary_less_than_chance(real):
    # Chance alone would put about 6 of the 115 outside the alert lines; none is.
    data, c = real
    d = m.dispersion(m.facility_funnel(c, m.facility_labels(data), Q3), ["Health Center", "District", "Provincial"])
    assert d == {
        "facilities": 115,
        "dispersion": 0.26,
        "lines too narrow": False,
        "outside the alert lines": 0,
        "expected by chance": 5.8,
    }


@pytest.mark.sample
def test_real_biggest_fall(real):
    data, c = real
    change = m.facility_change(c, m.facility_labels(data), Q3, Q2)
    assert change.loc[0, "facility_id"] == "KIC012" and change.loc[0, "change"] == -527


@pytest.mark.sample
def test_real_causes(real):
    _, c = real
    k = m.causes(c, Q3).set_index("cause")
    assert k["deaths"].sum() == 2691 and k.loc["Other causes", "deaths"] == 838
    assert k.loc["Other causes", "share %"] == 31.1
    assert k.index[0] == "Other causes"  # It is the largest group, so the counts sit beside the shares.


@pytest.mark.sample
def test_real_at_risk_barely_differs_by_level(real):
    _, c = real
    a = m.at_risk(c, Q3).set_index("tier").drop("All tiers")

    def span(col):
        return a[col].min(), a[col].max()

    assert span("low birth weight per 100") == (12.1, 15.0)
    assert span("preterm per 100") == (14.0, 14.7)
    assert span("Apgar under 7 per 100") == (4.9, 5.3)


@pytest.mark.sample
def test_real_changes_are_within_chance(real):
    _, c = real
    deaths = m.rate_change(c, "newborn_deaths", "live_births", Q3, Q2)
    still = m.rate_change(c, "stillbirths", "total_deliveries", Q3, Q2)
    assert (deaths["change"], deaths["low"], deaths["high"]) == (0.5, -2.2, 3.2)
    assert (still["previous"], still["current"], still["low"], still["high"]) == (27.5, 28.9, -0.6, 3.4)
    assert deaths["within chance"] and still["within chance"]  # Two quarters can't settle it either way.


def test_a_facility_new_this_quarter_has_blanks_not_a_crash():
    data = tiny()
    new = clinical_row("GAS003", "2024-07", total_deliveries=500, live_births=490, stillbirths=10)
    c = pd.concat([clean_clinical(data), clean_clinical(data).iloc[:1].assign(**new, quarter="2024 Q3")])
    c.loc[c.index[-1], "tier_level"] = "District"
    labels = pd.concat(
        [
            m.facility_labels(data),
            pd.DataFrame(
                {
                    "name": ["Gasabo Hospital 3"],
                    "tier": ["District"],
                    "district": ["Gasabo"],
                    "province": ["Kigali City"],
                },
                index=pd.Index(["GAS003"], name="facility_id"),
            ),
        ]
    )
    t = m.top_ten(c, labels, Q3, Q2, spread=1).set_index("facility_id")
    assert t.loc["GAS003", "rank"] == 1 and pd.isna(t.loc["GAS003", "previous rank"])
    assert pd.isna(t.loc["GAS003", "previous deliveries"])
    change = m.facility_change(c, labels, Q3, Q2)
    assert change["facility_id"].iloc[-1] == "GAS003" and pd.isna(change["change"].iloc[-1])


# These tests check which quarter a run reports.


def test_the_latest_complete_quarter_and_the_one_before():
    c = clean_clinical(tiny())
    assert m.complete_quarters(c) == ["2024 Q2", "2024 Q3"]
    assert m.latest_complete_quarter(c) == ("2024 Q3", "2024 Q2")


def test_a_quarter_with_nothing_to_compare_stops_the_run():
    c = clean_clinical(tiny())
    only_q3 = c[c["quarter"] == "2024 Q3"]
    with pytest.raises(ValueError, match="2024 Q2 isn't"):
        m.latest_complete_quarter(only_q3)
    with pytest.raises(ValueError, match="No complete quarter"):
        m.latest_complete_quarter(c[c["reporting_month"] == pd.Period("2024-04", "M")])


def test_the_quarter_before_the_first_is_last_years_fourth():
    c = clean_clinical(tiny()).assign(quarter=lambda d: d["quarter"].map({"2024 Q2": "2023 Q4", "2024 Q3": "2024 Q1"}))
    assert m.latest_complete_quarter(c) == ("2024 Q1", "2023 Q4")


@pytest.mark.sample
def test_real_quarter_is_computed_not_typed(real):
    _, c = real
    assert m.latest_complete_quarter(c) == ("2024 Q3", "2024 Q2")
