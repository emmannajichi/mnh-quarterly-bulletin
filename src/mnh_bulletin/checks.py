"""This module holds the rules the numbers must obey, and the standard checks I run on every export.

Each check is a small function that takes the data and returns a Finding: the
rule in plain words, how many rows it tested, how many broke it, and those
rows, with their line numbers in the raw file.

A failure has one of two severities. It is hard when real data can't break the
rule (live births plus stillbirths must equal deliveries), or when breaking it
changes a bulletin number. It is soft when the data looks wrong, or needs a
definition before I can trust it, but isn't impossible.

The checks are numbered C01 to C26, and the lists in output/tables use the numbers.

These checks never fix anything. Finding a problem and deciding what the
bulletin does about it are separate steps: the second lives in prepare.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import borders, labels
from . import reference as ref
from .parse import Data, months_covered
from .schema import SNAPSHOT_TABLES
from .sources import matches_sample, read_with_defaults

ROW_COLUMNS = ["table", "line", "facility_id", "reporting_month", "detail"]


@dataclass
class Finding:
    """This is what one check found: its rule in plain words, how many rows it tested, how many broke the rule,
    and those rows."""

    id: str
    title: str
    rule: str
    # Severity is "hard" or "soft", as the top of this file explains. What the bulletin does about a failure depends on
    # the file too: only rows of the monthly file are ever held back (prepare.treatment).
    severity: str
    table: str
    checked: int
    failed: int
    result: str
    rows: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=ROW_COLUMNS))

    @property
    def passed(self) -> bool:
        """Say whether no row broke the rule."""
        return self.failed == 0


def _rows(table: str, frame: pd.DataFrame, detail: pd.Series | list[str] | str) -> pd.DataFrame:
    """Put the failing rows in one shape, whatever the check: table, line, facility, month, detail."""
    month = frame["reporting_month"].astype(str) if "reporting_month" in frame else ""
    return pd.DataFrame(
        {
            "table": table,
            "line": frame.index,
            "facility_id": frame["facility_id"].to_numpy(),
            "reporting_month": month if isinstance(month, str) else month.to_numpy(),
            "detail": detail if isinstance(detail, str) else np.asarray(detail),
        }
    )


def haversine_km(lat1: Any, lon1: Any, lat2: Any, lon2: Any) -> Any:
    """Return the distance along the Earth's surface in km (mean radius 6,371 km). It takes degrees,
    and works on single numbers or numpy arrays."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dlat = p2 - p1
    dlon = np.radians(lon2) - np.radians(lon1)
    a = np.sin(dlat / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlon / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(a))


# These checks ask whether the right files arrived, and whether their keys pick out one row each.


def check_inputs_recorded(hashes: dict[str, str]) -> Finding:
    """C01. Every other finding stands on the bytes this run read, so I record
    each file's SHA-256. sources.fingerprint has already stopped the run if a
    file is missing. Matching the sample's hashes means what I found in the
    sample (the numbers tests/test_sample.py pins) holds for these files; a new
    export won't match, and that's expected, not a failure."""
    same = matches_sample(hashes)
    shown = ", ".join(f"{t} {h[:12]}" for t, h in hashes.items())
    n = sum(same.values())
    result = (
        f"All {n} match the sample of 16 Dec 2026 ({shown})."
        if n == len(hashes)
        else f"{n} of {len(hashes)} match the sample of 16 Dec 2026; the rest are another export ({shown})."
    )
    return Finding(
        "C01",
        "The run records the files it read",
        "Each file's SHA-256 is recorded and compared with the sample's",
        "hard",
        "all five",
        len(hashes),
        0,
        result,
    )


def check_one_row_per_facility(data: Data) -> Finding:
    """C02. The four snapshot files should describe each facility once. A second
    row would mean two answers to "how many incubators?" and no way to choose.
    When the second row is in facilities.csv, the run stops (pipeline.run), because
    every figure needs one level and one district for each facility."""
    rows, checked = [], 0
    for table in SNAPSHOT_TABLES:
        frame = data.typed[table]
        checked += len(frame)
        dup = frame["facility_id"].duplicated(keep=False)
        if dup.any():
            rows.append(_rows(table, frame[dup], "facility_id appears more than once"))
    found = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=ROW_COLUMNS)
    sizes = ", ".join(f"{t} {len(data.typed[t])}" for t in SNAPSHOT_TABLES)
    return Finding(
        "C02",
        "One row per facility in each snapshot file",
        "facility_id is unique in facilities, governance, healthcare_workers and operations",
        "hard",
        "4 snapshot files",
        checked,
        len(found),
        f"Unique in all four ({sizes} rows)." if found.empty else f"{len(found)} rows share an ID.",
        found,
    )


def check_same_facilities_everywhere(data: Data) -> Finding:
    """C03. Every join I'll make is on facility_id. An ID in one file but not
    another would silently drop a facility from a merged table."""
    master = set(data.typed["facilities"]["facility_id"])
    rows, problems = [], 0
    for table in data.typed:
        if table == "facilities":
            continue
        frame = data.typed[table]
        ids = set(frame["facility_id"])
        orphan = frame["facility_id"].isin(ids - master)
        if orphan.any():
            rows.append(_rows(table, frame[orphan], "not in facilities.csv"))
            problems += int(orphan.sum())
        for missing in sorted(master - ids):
            rows.append(
                pd.DataFrame(
                    [
                        {
                            "table": table,
                            "line": None,
                            "facility_id": missing,
                            "reporting_month": "",
                            "detail": f"in facilities.csv but not in {table}",
                        }
                    ]
                )
            )
            problems += 1
    found = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=ROW_COLUMNS)
    return Finding(
        "C03",
        "The same facilities in all five files",
        "Every facility_id in any file is in facilities.csv, and every facility appears in every file",
        "hard",
        "all five",
        len(master) * (len(data.typed) - 1),
        problems,
        f"All five files hold the same {len(master)} IDs: no orphans, none missing."
        if not problems
        else f"{problems} mismatches.",
        found,
    )


def check_facility_id_format(data: Data) -> Finding:
    """C04. IDs look like NYA001: three capitals, three digits. A different shape
    usually means a typo, and a typo means a facility that won't join."""
    f = data.typed["facilities"]
    bad = ~f["facility_id"].str.fullmatch(r"[A-Z]{3}\d{3}")
    # I only read the number part where the shape is right, so an ID like
    # "GAS0A2" gets flagged here instead of crashing the check.
    numbers = pd.to_numeric(f["facility_id"].str[3:].where(~bad), errors="coerce")
    in_order = not bad.any() and numbers.tolist() == list(range(1, len(f) + 1))
    note = " They're numbered 001 to {} in file order.".format(f"{len(f):03d}") if in_order else ""
    return Finding(
        "C04",
        "Facility IDs are three capitals and three digits",
        "facility_id matches AAA999",
        "hard",
        "facilities",
        len(f),
        int(bad.sum()),
        f"All {len(f)} match.{note}" if not bad.any() else f"{int(bad.sum())} don't match.",
        _rows("facilities", f[bad], "unexpected ID shape"),
    )


def check_prefix_identifies_district(data: Data) -> Finding:
    """C05. The prefix looks like a district code, which tempts anyone to read
    the district off the ID. That only works if each prefix maps to one district.
    It doesn't (in the sample, 'NYA' starts the IDs of 7 districts and 'NGO'
    of 2), so I always join on facility_id to get the district,
    and never parse it out of the ID."""
    f = data.typed["facilities"]
    prefix = f["facility_id"].str[:3]
    is_first_three = (prefix == f["district"].str[:3].str.upper()).all()
    districts_per_prefix = f.groupby(prefix)["district"].nunique()
    shared = districts_per_prefix[districts_per_prefix > 1]
    bad = prefix.isin(shared.index)
    shared_text = "; ".join(
        f"'{p}' is shared by {n} districts ({', '.join(sorted(f.loc[prefix == p, 'district'].unique()))})"
        for p, n in shared.items()
    )
    lead = "The prefix is always the district's first three letters. " if is_first_three else ""
    return Finding(
        "C05",
        "The ID prefix names one district",
        "Each 3-letter prefix belongs to exactly one district",
        "soft",
        "facilities",
        len(f),
        int(bad.sum()),
        lead + (shared_text + "." if shared_text else "Each prefix is unique."),
        _rows("facilities", f[bad], "prefix " + prefix[bad] + " covers several districts"),
    )


def check_one_row_per_facility_month(data: Data) -> Finding:
    """C06. The clinical file should hold one report per facility per month.
    Two rows for the same month double that month in any total, which fakes a
    rise, and the file can't tell me which row is right: only the HMIS team can,
    from DHIS2's own records.

    When the doubled months are exactly the ones that 30-day steps would double,
    I say so here, because then the likelier fault is the label (labels.py)."""
    c = data.typed["clinical_neonatal"]
    key = ["facility_id", "reporting_month"]
    dup = c.duplicated(key, keep=False)
    pairs = c[dup].groupby(key, observed=True).ngroups
    months = sorted(c.loc[dup, "reporting_month"].astype(str).unique())
    return Finding(
        "C06",
        "One row per facility per month",
        "(facility_id, reporting_month) is unique in clinical_neonatal",
        "hard",
        "clinical_neonatal",
        len(c),
        int(dup.sum()),
        f"{pairs} facility-months appear twice ({int(dup.sum())} rows), in {', '.join(months)}."
        + (
            " Counting 30 days at a time from the first month gives exactly these months, so the labels may"
            " have slipped, with nothing filed twice. Ask whoever made the export."
            if labels.slipped(c)
            else ""
        )
        if pairs
        else "Every facility-month appears once.",
        _rows("clinical_neonatal", c[dup], "this facility-month appears twice"),
    )


def check_no_missing_months(data: Data) -> Finding:
    """C07. Between the first and last month in the file, every facility should
    have a report for every month. A missing month makes its quarter look
    smaller than it was, which fakes a fall."""
    c = data.typed["clinical_neonatal"]
    span = months_covered(data)
    facilities = sorted(data.typed["facilities"]["facility_id"])
    present = set(zip(c["facility_id"], c["reporting_month"], strict=True))
    missing = [(fid, m) for fid, m in product(facilities, span) if (fid, m) not in present]
    # A report whose month can't be right looks missing from the month it belongs to. Saying where it is saves
    # somebody a phone call.
    written = data.raw["clinical_neonatal"]["reporting_month"].to_dict()
    lost = c[~c["reporting_month"].isin(span)]
    astray = {str(fid): f'; line {line} has the month "{written[line]}"' for line, fid in lost["facility_id"].items()}
    rows = pd.DataFrame(
        [
            {
                "table": "clinical_neonatal",
                "line": None,
                "facility_id": fid,
                "reporting_month": str(m),
                "detail": "no report for this month" + astray.get(fid, ""),
            }
            for fid, m in missing
        ],
        columns=ROW_COLUMNS,
    )
    by_month = pd.Series([str(m) for _, m in missing]).value_counts().sort_index()
    detail = ", ".join(f"{m} missing for {n} facilities" for m, n in by_month.items())
    return Finding(
        "C07",
        "No missing months",
        f"Every facility reports every month from {span[0]} to {span[-1]}",
        "hard",
        "clinical_neonatal",
        len(facilities) * len(span),
        len(missing),
        (detail + ".") if missing else "No gaps.",
        rows,
    )


# These checks ask whether every cell can be read as the type its column promises, and what a careless read loses.


def check_cells_parse(data: Data) -> Finding:
    """C08. Every cell fits its column's kind (schema.py) once '%' and 'Never'
    are handled, and no cell is blank. parse.py did the work; this reports it.

    I look up the facility and the month of each bad cell, so that a row held back for one
    blank cell is named in the query list and counted on the bulletin's front page. An earlier
    version left them out, and a blank cell moved the headline unseen. When the bad cell is the
    month itself, the report is missing from its month, and C07 says which line it is on."""
    cells = sum(frame.size for frame in data.raw.values())
    problems = data.problems
    named = [
        _rows(str(table), data.typed[str(table)].loc[p["line"]], list(p["column"] + ": " + p["problem"]))
        for table, p in problems.groupby("table", sort=False)
    ]
    rows = pd.concat(named, ignore_index=True) if named else pd.DataFrame(columns=ROW_COLUMNS)
    return Finding(
        "C08",
        "Every cell fits its column's type, and none is blank",
        "Each cell parses under its kind's rule in parse.py",
        "hard",
        "all five",
        cells,
        len(problems),
        f"All {cells:,} cells parse; none is blank." if not len(problems) else f"{len(problems)} cells don't.",
        rows,
    )


def check_pandas_defaults_keep_answers(data: Data, raw_dir: Path) -> Finding:
    """C09. This is a trap for whoever builds the pipeline next. Read with pandas'
    defaults, some real answers turn into missing values. I compare a default
    read with my text read, cell by cell. In the sample, 63 'None' answers
    for night-shift cover would vanish this way."""
    rows, checked = [], 0
    for table in data.raw:
        text = data.raw[table]
        default = read_with_defaults(table, raw_dir).reindex(index=text.index, columns=text.columns)
        checked += text.size
        lost = default.isna().to_numpy() & text.ne("").to_numpy()
        for j, column in enumerate(text.columns):
            hit = lost[:, j]
            if hit.any():
                frame = text[hit]
                rows.append(_rows(table, frame, f"{column}: '" + frame[column] + "' read as missing"))
    found = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=ROW_COLUMNS)
    if found.empty:
        result = "A default read keeps every answer."
    else:
        lost_cols = found["detail"].str.extract(r"^(\w+): '([^']*)'")
        summary = lost_cols.value_counts().reset_index()
        result = (
            "With pandas' defaults, "
            + "; ".join(f"{r[0]} loses {r['count']} '{r[1]}' answers" for _, r in summary.iterrows())
            + " to missing values."
        )
    return Finding(
        "C09",
        "A default pandas read keeps every answer",
        "pd.read_csv with default settings turns no real answer into a missing value",
        "soft",
        "all five",
        checked,
        len(found),
        result,
        found,
    )


# These checks ask whether each facility is where the file says: its district, its province and its GPS point.


def check_district_names(data: Data) -> Finding:
    """C10. District names must be Rwanda's official 30, spelled the official
    way (reference.py names the source). A misspelled district splits one
    district into two in any table."""
    f = data.typed["facilities"]
    bad = ~f["district"].isin(ref.PROVINCE_OF)
    present = f["district"].nunique()
    return Finding(
        "C10",
        "Districts are Rwanda's official 30",
        "Every district name is on the official list",
        "hard",
        "facilities",
        len(f),
        int(bad.sum()),
        f"All match; {present} of {len(ref.PROVINCE_OF)} districts appear."
        if not bad.any()
        else f"{int(bad.sum())} rows have an unknown district.",
        _rows("facilities", f[bad], "unknown district " + f.loc[bad, "district"]),
    )


def check_district_in_province(data: Data) -> Finding:
    """C11. Each district must sit in its own province, as the official list
    has it. I read the data's
    'Kigali City' as the City of Kigali (reference.PROVINCE_LABEL_IN_DATA)."""
    f = data.typed["facilities"]
    official = f["province"].map(ref.PROVINCE_LABEL_IN_DATA)
    expected = f["district"].map(ref.PROVINCE_OF)
    bad = official.isna() | expected.isna() | (official != expected)
    detail = f.loc[bad, "district"] + " is in " + expected[bad].fillna("?") + ", not " + f.loc[bad, "province"]
    return Finding(
        "C11",
        "Each district is in its own province",
        "province matches the district's official province",
        "hard",
        "facilities",
        len(f),
        int(bad.sum()),
        "All match." if not bad.any() else f"{int(bad.sum())} don't.",
        _rows("facilities", f[bad], detail),
    )


def with_points(data: Data) -> tuple[pd.DataFrame, str]:
    """Return the facilities whose GPS point can be read, and a sentence about the others."""
    f = data.typed["facilities"]
    ok = f["gps_lat"].notna() & f["gps_lon"].notna()
    without = int((~ok).sum())
    return f[ok], f" {without} {'has' if without == 1 else 'have'} no point that can be read." if without else ""


def check_gps_inside_rwanda(data: Data) -> Finding:
    """C12. A Rwandan facility stands in Rwanda, so its point has to lie inside
    the country's border, give or take the kilometre the border itself is good
    to (borders.py). Passing proves less than it sounds: the point can still be
    in the wrong place, which is what the next two checks look at. A facility with
    no readable point isn't judged, and the result says how many there are."""
    f, no_point = with_points(data)
    km = pd.Series(
        [borders.km_outside(float(lat), float(lon)) for lat, lon in zip(f["gps_lat"], f["gps_lon"], strict=True)],
        index=f.index,
        dtype=float,
    )
    bad = km > borders.MARGIN_KM
    return Finding(
        "C12",
        "GPS points fall inside Rwanda",
        f"Each point lies inside Rwanda's border, or less than {borders.MARGIN_KM:.0f} km outside it",
        "hard",
        "facilities",
        len(f),
        int(bad.sum()),
        f"{int(bad.sum())} of {len(f)} are outside the country, by up to {km.max():.0f} km." + no_point
        if bad.any()
        else "All inside." + no_point,
        _rows("facilities", f[bad], km[bad].map(lambda d: f"{d:.0f} km outside Rwanda")),
    )


def check_gps_in_own_province(data: Data) -> Finding:
    """C13. A facility's point should fall in the province it is filed under.
    I only ask this of the points inside Rwanda, so that no facility is counted
    against both rules."""
    f, _ = with_points(data)
    at = pd.Series(
        [borders.province_at(float(lat), float(lon)) for lat, lon in zip(f["gps_lat"], f["gps_lon"], strict=True)],
        index=f.index,
        dtype=object,
    )
    inside = f[at.notna()]
    own = inside["province"].astype(str).map(ref.PROVINCE_LABEL_IN_DATA)
    away = pd.Series(
        [
            borders.km_outside(float(lat), float(lon), name) if isinstance(name, str) else 0.0
            for lat, lon, name in zip(inside["gps_lat"], inside["gps_lon"], own, strict=True)
        ],
        index=inside.index,
        dtype=float,
    )
    bad = away > borders.MARGIN_KM
    return Finding(
        "C13",
        "GPS points fall in their own province",
        "Each point inside Rwanda lies in the province its facility is filed under",
        "soft",
        "facilities",
        len(inside),
        int(bad.sum()),
        f"{int(bad.sum())} of the {len(inside)} points inside Rwanda are in another province."
        if bad.any()
        else "All in their own province.",
        _rows("facilities", inside[bad], "in " + at[inside.index][bad].astype(str) + ", not " + own[bad].astype(str)),
    )


def check_gps_clusters_by_district(data: Data) -> Finding:
    """C14. Assumption: real facilities in one district sit close together, because Rwanda's 30
    districts share 26,338 km2, under 900 km2 each on average. So two facilities in the same
    district should be much closer than two in different districts. I flag a facility whose median
    distance to its own district's facilities is no smaller than its median distance to everyone
    else's. A facility with no readable point is left out, so that it can't spoil the medians."""
    f, _ = with_points(data)
    lat, lon = f["gps_lat"].to_numpy(), f["gps_lon"].to_numpy()
    km = haversine_km(lat[:, None], lon[:, None], lat[None, :], lon[None, :])
    district = f["district"].to_numpy(dtype=object)
    same = district[:, None] == district[None, :]
    upper = np.triu_indices(len(f), 1)
    off_diagonal = ~np.eye(len(f), dtype=bool)
    peers, strangers = same & off_diagonal, ~same
    # A facility alone in its district has nothing to be close to, so I can't
    # judge it here: it isn't counted as checked, and it can't fail.
    judged = peers.any(axis=1) & strangers.any(axis=1)

    def median_or_nan(values: np.ndarray) -> float:
        return float(np.median(values)) if values.size else float("nan")

    within = median_or_nan(km[upper][same[upper]])
    between = median_or_nan(km[upper][~same[upper]])
    own = np.array([median_or_nan(km[i][peers[i]]) for i in range(len(f))])
    other = np.array([median_or_nan(km[i][strangers[i]]) for i in range(len(f))])
    bad = pd.Series(judged & (own >= other), index=f.index)

    def as_km(values: np.ndarray) -> pd.Series:
        return pd.Series(values, index=f.index).map(lambda v: "none" if pd.isna(v) else f"{v:.0f}")

    detail = "own district median " + as_km(own) + " km, others " + as_km(other) + " km"
    if judged.any():
        result = (
            f"Same-district pairs are a median {within:.0f} km apart, different-district pairs "
            f"{between:.0f} km. {int(bad.sum())} of {int(judged.sum())} facilities are no closer "
            "to their own district."
        )
    else:
        result = "No district has two facilities to compare, so nothing was judged."
    return Finding(
        "C14",
        "GPS points cluster by district",
        "A facility sits closer to its own district's facilities than to other districts'",
        "soft",
        "facilities",
        int(judged.sum()),
        int(bad.sum()),
        result,
        _rows("facilities", f[bad], detail[bad]),
    )


# This check compares the level in a facility's name with the level it is filed under.


def check_name_matches_tier(data: Data) -> Finding:
    """C15. Assumption: a name with "Hospital" should sit at a hospital tier (District, Provincial
    or Referral); a "Health Center" at the Health Center tier. The count depends on that rule of
    mine, so the rule is printed beside the count in the list of checks. Capitals and the British
    spelling don't matter, and a facility whose level can't be read isn't judged. In the bulletin's
    top-10 table, a conflict shows up as "Nyarugenge Health Center 3" at the top of the country's
    referral hospitals, and a reader stops trusting the page."""
    f = data.typed["facilities"]
    f = f[f["tier_level"].notna()]
    name = f["facility_name"]
    tier = f["tier_level"].astype(str)
    is_hospital = name.str.contains("hospital", case=False)
    is_centre = name.str.contains("health cent(?:er|re)", case=False)
    ok = (is_hospital & tier.isin(ref.HOSPITAL_TIERS)) | (is_centre & tier.eq("Health Center"))
    bad = ~ok
    detail = "named '" + name[bad] + "', tier '" + tier[bad] + "'"
    hc_up = int((is_centre & ~tier.eq("Health Center")).sum())
    hosp_down = int((is_hospital & tier.eq("Health Center")).sum())
    return Finding(
        "C15",
        "Facility names agree with tiers",
        "'Hospital' names sit at hospital tiers; 'Health Center' names at the Health Center tier",
        "soft",
        "facilities",
        len(f),
        int(bad.sum()),
        f"{int(bad.sum())} of {len(f)} disagree: {hc_up} 'Health Center' names at hospital tiers, "
        f"{hosp_down} 'Hospital' names at the Health Center tier.",
        _rows("facilities", f[bad], detail),
    )


# These checks do the sums on the monthly counts, because the parts of a count should add up to the whole.


def check_births_add_up(data: Data) -> Finding:
    """C16. Every delivery ends in a live birth or a stillbirth, so the two must add up to
    total_deliveries. If they don't, one of three numbers is wrong, and every rate built on them is
    too. Assumption: total_deliveries counts babies, so twins count twice, because the two sides
    agree in every row of the sample. If a real export counts mothers instead, this rule has to
    change first, or it would hold back every month with twins in it."""
    c = data.typed["clinical_neonatal"]
    gap = c["live_births"] + c["stillbirths"] - c["total_deliveries"]
    bad = gap.ne(0)
    return Finding(
        "C16",
        "Live births plus stillbirths equal deliveries",
        "live_births + stillbirths = total_deliveries",
        "hard",
        "clinical_neonatal",
        len(c),
        int(bad.sum()),
        "True in every row." if not bad.any() else f"Broken in {int(bad.sum())} rows.",
        _rows("clinical_neonatal", c[bad], "off by " + gap[bad].astype(str)),
    )


DEATH_CAUSES = ["death_birth_asphyxia", "death_prematurity", "death_sepsis", "death_congenital", "death_other"]


def check_deaths_by_age_equal_by_cause(data: Data) -> Finding:
    """C17. The same deaths are counted twice, once by age and once by cause.
    Both counts must agree, or the cause breakdown in the bulletin won't add
    up to its death total."""
    c = data.typed["clinical_neonatal"]
    by_age = c["neonatal_deaths_0_7d"] + c["neonatal_deaths_8_28d"]
    by_cause = c[DEATH_CAUSES].sum(axis=1)
    bad = by_age.ne(by_cause)
    return Finding(
        "C17",
        "Deaths by age equal deaths by cause",
        "neonatal_deaths_0_7d + neonatal_deaths_8_28d = the five death_* causes",
        "hard",
        "clinical_neonatal",
        len(c),
        int(bad.sum()),
        "True in every row." if not bad.any() else f"Broken in {int(bad.sum())} rows.",
        _rows(
            "clinical_neonatal", c[bad], "by age " + by_age[bad].astype(str) + ", by cause " + by_cause[bad].astype(str)
        ),
    )


def check_no_part_exceeds_whole(data: Data) -> Finding:
    """C18. A part can't be bigger than its whole: deaths can't exceed live
    births, preterm births can't exceed all births, and so on."""
    c = data.typed["clinical_neonatal"]
    deaths = c["neonatal_deaths_0_7d"] + c["neonatal_deaths_8_28d"]
    preterm = c["preterm_births_28_32w"] + c["preterm_births_32_37w"]
    rules = [
        ("newborn deaths > live births", deaths > c["live_births"]),
        ("stillbirths > deliveries", c["stillbirths"] > c["total_deliveries"]),
        ("preterm births > deliveries", preterm > c["total_deliveries"]),
        ("low birth weight > live births", c["birth_weight_less_2500g"] > c["live_births"]),
        ("Apgar under 7 > live births", c["apgar_less_7_at_5min"] > c["live_births"]),
    ]
    rows = [_rows("clinical_neonatal", c[mask], label) for label, mask in rules if mask.any()]
    found = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=ROW_COLUMNS)
    return Finding(
        "C18",
        "No part exceeds its whole",
        "Deaths, low birth weight and Apgar under 7 stay within live births; "
        "stillbirths and preterm births within deliveries",
        "hard",
        "clinical_neonatal",
        len(c) * len(rules),
        len(found),
        "True in every row." if found.empty else f"{len(found)} breaks.",
        found,
    )


# These checks look for answers that contradict each other in the files with one row for each facility.


def check_nicu_beds_match_nicu(data: Data) -> Finding:
    """C19. NICU beds should exist exactly where a NICU does. 'Partial' I can't
    judge: no codebook says what a partial NICU is."""
    f = data.typed["facilities"]
    status = f["nicu_available"].astype(str)
    beds = f["nicu_beds"]
    bad = (status.eq("Yes") & beds.eq(0)) | (status.eq("No") & beds.gt(0))
    partial = status.eq("Partial")
    note = (
        f" All {int(partial.sum())} 'Partial' NICUs have {int(beds[partial].max())} beds."
        if partial.any() and beds[partial].nunique() == 1
        else ""
    )
    return Finding(
        "C19",
        "NICU beds only where there's a NICU",
        "nicu_beds > 0 when nicu_available is 'Yes', and 0 when it is 'No'",
        "hard",
        "facilities",
        len(f),
        int(bad.sum()),
        ("True for every facility." if not bad.any() else f"{int(bad.sum())} break it.") + note,
        _rows("facilities", f[bad], "NICU " + status[bad] + " with " + beds[bad].astype(str) + " beds"),
    )


def check_functional_incubators_within_total(data: Data) -> Finding:
    """C20. Working incubators are a subset of all incubators. No figure in the bulletin uses them, so a row that
    breaks this is only a question for the facility."""
    f = data.typed["facilities"]
    bad = f["incubators_functional"] > f["incubators_total"]
    return Finding(
        "C20",
        "Working incubators within the total",
        "incubators_functional <= incubators_total",
        "hard",
        "facilities",
        len(f),
        int(bad.sum()),
        "True for every facility." if not bad.any() else f"{int(bad.sum())} break it.",
        _rows("facilities", f[bad], "more working than total"),
    )


def check_trained_nurses_within_total(data: Data) -> Finding:
    """C21. Nurses with newborn training are a subset of all nurses. No figure in the bulletin uses them, so a row
    that breaks this is only a question for the facility."""
    w = data.typed["healthcare_workers"]
    bad = w["neonatal_trained_nurses"] > w["total_nurses"]
    return Finding(
        "C21",
        "Trained nurses within all nurses",
        "neonatal_trained_nurses <= total_nurses",
        "hard",
        "healthcare_workers",
        len(w),
        int(bad.sum()),
        "True for every facility." if not bad.any() else f"{int(bad.sum())} break it.",
        _rows("healthcare_workers", w[bad], "more trained nurses than nurses"),
    )


def check_never_trained_means_no_trained_nurses(data: Data) -> Finding:
    """C22. If newborn training never happened, I'd expect no newborn-trained
    nurses. It's soft: nurses may have trained before they joined, or the date
    may mean training held at this facility only. That's a definition question
    for whoever wrote the form's codebook, not proof of an error."""
    w = data.typed["healthcare_workers"]
    bad = w["last_neonatal_training_date_never"] & w["neonatal_trained_nurses"].gt(0)
    return Finding(
        "C22",
        "'Never trained' means no trained nurses",
        "last_neonatal_training_date is 'Never' only where neonatal_trained_nurses is 0",
        "soft",
        "healthcare_workers",
        int(w["last_neonatal_training_date_never"].sum()),
        int(bad.sum()),
        f"{int(bad.sum())} of {int(w['last_neonatal_training_date_never'].sum())} 'Never' facilities "
        "have newborn-trained nurses.",
        _rows(
            "healthcare_workers",
            w[bad],
            "training 'Never', " + w.loc[bad, "neonatal_trained_nurses"].astype(str) + " trained nurses",
        ),
    )


def check_no_protocol_means_never_updated(data: Data) -> Finding:
    """C23. A protocol that doesn't exist can't have been updated, and one
    that exists should have a date."""
    g = data.typed["governance"]
    no = g["newborn_protocol_exists"].astype(str).eq("No")
    never = g["protocol_last_updated_never"]
    bad = no.ne(never)
    return Finding(
        "C23",
        "'No protocol' exactly where 'never updated'",
        "newborn_protocol_exists is 'No' if and only if protocol_last_updated is 'Never'",
        "hard",
        "governance",
        len(g),
        int(bad.sum()),
        f"True for every facility ({int(no.sum())} have no protocol)."
        if not bad.any()
        else f"{int(bad.sum())} break it.",
        _rows("governance", g[bad], "status and date disagree"),
    )


def check_stockout_days_fit_a_month(data: Data) -> Finding:
    """C24. The column doesn't say over what period it counts. If it's
    a month, no value can pass 31. If it's a quarter, all values are possible.
    So this is soft: it tells me which reading the data rules out."""
    o = data.typed["operations"]
    days = o["essential_drugs_stockouts_days"]
    bad = days > 31
    return Finding(
        "C24",
        "Stockout days fit in a month",
        "essential_drugs_stockouts_days <= 31, if the period is a month",
        "soft",
        "operations",
        len(o),
        int(bad.sum()),
        f"{int(bad.sum())} facilities exceed 31 days (highest {int(days.max())}).",
        _rows("operations", o[bad], days[bad].astype(str) + " days"),
    )


def check_staffing_ratio_rebuilds(data: Data) -> Finding:
    """C25. staff_per_delivery_2024 is a derived number. If I can rebuild it from
    the other columns, I know what it means; if not, I shouldn't put it in front
    of a reader. I try twelve sensible definitions: three staff counts
    times four ways of counting 2024's deliveries, rounded to 2 decimals as the
    column is. neonatal_trained_nurses is left out of the staff count because
    those nurses are already inside total_nurses (C21)."""
    w = data.typed["healthcare_workers"].set_index("facility_id")
    c = data.typed["clinical_neonatal"]
    given = w["staff_per_delivery_2024"]
    staff = {
        "all six cadres": w[
            ["total_nurses", "midwives", "obstetricians", "pediatricians", "neonatologists", "anesthetists"]
        ].sum(axis=1),
        "nurses and midwives": w["total_nurses"] + w["midwives"],
        "midwives": w["midwives"],
    }
    deliveries = {
        "all 12 rows": c.groupby("facility_id")["total_deliveries"].sum(),
        "first of each duplicate": c.drop_duplicates(["facility_id", "reporting_month"], keep="first")
        .groupby("facility_id")["total_deliveries"]
        .sum(),
        "last of each duplicate": c.drop_duplicates(["facility_id", "reporting_month"], keep="last")
        .groupby("facility_id")["total_deliveries"]
        .sum(),
        "monthly average x 12": c.groupby("facility_id")["total_deliveries"].mean() * 12,
    }
    tries = []
    for (s_name, s), (d_name, d) in product(staff.items(), deliveries.items()):
        rebuilt = (s.astype(float) / d.reindex(s.index).astype(float)).round(2)
        tries.append((int((rebuilt == given).sum()), f"{s_name} / deliveries ({d_name})", rebuilt))
    tries.sort(key=lambda t: -t[0])
    best_hits, best_name, best = tries[0]
    # These are the same rows, indexed by their line in the file, so that each mismatch can name its line.
    by_line = data.typed["healthcare_workers"]
    given_line = by_line["staff_per_delivery_2024"].to_numpy()
    best_line = best.reindex(by_line["facility_id"]).to_numpy()
    bad = given_line != best_line
    frame = by_line[bad]
    values = ", ".join(f"{v:g} ({n})" for v, n in given.value_counts().sort_index().items())
    return Finding(
        "C25",
        "staff_per_delivery_2024 can be rebuilt",
        "Some plain definition reproduces the column for every facility",
        "soft",
        "healthcare_workers",
        len(w),
        int(bad.sum()),
        f"No: the best of {len(tries)} definitions ({best_name}) matches {best_hits} of {len(w)}. "
        f"The column holds only {given.nunique()} values: {values}.",
        _rows(
            "healthcare_workers",
            frame,
            [f"given {g:g}, best rebuild {b:g}" for g, b in zip(given_line[bad], best_line[bad], strict=True)],
        ),
    )


def check_monthly_outliers(data: Data) -> Finding:
    """C26. A month far from a facility's own usual level is worth a look: a typo, a merged report,
    or a real event. I measure "far" from the median, in units of the median absolute deviation
    (MAD), so one wild month can't hide itself by dragging the average along. I multiply the MAD by
    1.4826, which makes it equal the standard deviation when values follow a normal curve. For small
    counts it can still be tiny, so I never let the unit fall below 1. Above 3.5 units I flag the
    month. Assumption: 3.5 is the usual cut-off for this measure (Iglewicz and Hoaglin), and I
    haven't tuned it to this data. Flagged isn't wrong: it's a question for the facility."""
    c = data.typed["clinical_neonatal"]
    measures = {
        "total_deliveries": c["total_deliveries"],
        "newborn deaths": c["neonatal_deaths_0_7d"] + c["neonatal_deaths_8_28d"],
        "stillbirths": c["stillbirths"],
    }
    rows = []
    for label, series in measures.items():
        values = series.astype(float)
        grouped = values.groupby(c["facility_id"])
        median = grouped.transform("median")
        mad = (values - median).abs().groupby(c["facility_id"]).transform("median").mul(1.4826).clip(lower=1.0)
        z = (values - median) / mad
        hit = z.abs() > 3.5
        if hit.any():
            rows.append(
                _rows(
                    "clinical_neonatal",
                    c[hit],
                    label
                    + ": "
                    + values[hit].astype(int).astype(str)
                    + " against a usual "
                    + median[hit].round(0).astype(int).astype(str)
                    + " (robust z "
                    + z[hit].round(1).astype(str)
                    + ")",
                )
            )
    found = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=ROW_COLUMNS)
    counts = found["detail"].str.split(":").str[0].value_counts() if len(found) else pd.Series(dtype=int)
    return Finding(
        "C26",
        "No month far from the facility's usual level",
        "Each value lies within 3.5 robust units of its facility's median",
        "soft",
        "clinical_neonatal",
        len(c) * len(measures),
        len(found),
        f"{len(found)} facility-month values flagged (" + ", ".join(f"{k} {v}" for k, v in counts.items()) + ").",
        found,
    )


def run_all(data: Data, hashes: dict[str, str], raw_dir: Path) -> list[Finding]:
    """Run every check, in the order the report lists them."""
    return [
        check_inputs_recorded(hashes),
        check_one_row_per_facility(data),
        check_same_facilities_everywhere(data),
        check_facility_id_format(data),
        check_prefix_identifies_district(data),
        check_one_row_per_facility_month(data),
        check_no_missing_months(data),
        check_cells_parse(data),
        check_pandas_defaults_keep_answers(data, raw_dir),
        check_district_names(data),
        check_district_in_province(data),
        check_gps_inside_rwanda(data),
        check_gps_in_own_province(data),
        check_gps_clusters_by_district(data),
        check_name_matches_tier(data),
        check_births_add_up(data),
        check_deaths_by_age_equal_by_cause(data),
        check_no_part_exceeds_whole(data),
        check_nicu_beds_match_nicu(data),
        check_functional_incubators_within_total(data),
        check_trained_nurses_within_total(data),
        check_never_trained_means_no_trained_nurses(data),
        check_no_protocol_means_never_updated(data),
        check_stockout_days_fit_a_month(data),
        check_staffing_ratio_rebuilds(data),
        check_monthly_outliers(data),
    ]
