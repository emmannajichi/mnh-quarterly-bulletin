"""This module makes tiny tables by hand for the tests.

Each test builds only the rows it needs. Every column it doesn't mention gets
a valid default, so a test can plant exactly one error and prove the check
catches it, and prove a clean row passes. I never test a check only on the
sample: a check that passes there might simply be blind.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd

from mnh_bulletin.parse import Data, build
from mnh_bulletin.prepare import clean_months, clinical_with_tier
from mnh_bulletin.schema import SCHEMA

DEFAULTS = {
    "id": "GAS001",
    "month": "2024-01",
    "count": "0",
    "decimal": "0",
    "percent": "50%",
    "month_or_never": "2024-01",
    "text": "Gasabo Hospital",
}
PLACE_DEFAULTS = {"district": "Gasabo", "province": "Kigali City"}


def raw_frame(table: str, rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Make a raw (all-text) table with the schema's columns, and fill in the defaults."""
    filled = []
    for row in rows:
        full = {}
        for col in SCHEMA[table]:
            if col.name in row:
                full[col.name] = str(row[col.name])
            elif col.kind == "category":
                full[col.name] = col.allowed[-1]
            elif col.kind == "place":
                full[col.name] = PLACE_DEFAULTS[col.name]
            else:
                full[col.name] = DEFAULTS[col.kind]
        filled.append(full)
    frame = pd.DataFrame(filled, columns=[c.name for c in SCHEMA[table]], dtype=str)
    frame.index = pd.RangeIndex(2, len(frame) + 2, name="line")
    return frame


def data_of(**tables: list[dict[str, Any]]) -> Data:
    """Build a Data object from lists of row dicts, one keyword per table."""
    return build({table: raw_frame(table, rows) for table, rows in tables.items()})


def clinical_row(facility: str = "GAS001", month: str = "2024-01", **overrides: Any) -> dict[str, Any]:
    """Make a clinical row that passes every arithmetic rule unless told otherwise."""
    row: dict[str, Any] = {
        "facility_id": facility,
        "reporting_month": month,
        "total_deliveries": 100,
        "live_births": 97,
        "stillbirths": 3,
        "neonatal_deaths_0_7d": 3,
        "neonatal_deaths_8_28d": 1,
        "death_birth_asphyxia": 1,
        "death_prematurity": 1,
        "death_sepsis": 1,
        "death_congenital": 0,
        "death_other": 1,
        "avg_gestational_age": 38.2,
        "preterm_births_28_32w": 2,
        "preterm_births_32_37w": 8,
        "apgar_less_7_at_5min": 4,
        "birth_weight_less_2500g": 9,
    }
    row.update(overrides)
    return row


def facility(
    fid: str = "GAS001",
    name: str = "Gasabo Hospital",
    district: str = "Gasabo",
    province: str = "Kigali City",
    tier: str = "District",
    lat: float = -1.95,
    lon: float = 30.10,
    **more: Any,
) -> dict[str, Any]:
    row = {
        "facility_id": fid,
        "facility_name": name,
        "district": district,
        "province": province,
        "tier_level": tier,
        "gps_lat": lat,
        "gps_lon": lon,
    }
    row.update(more)
    return row


def clean_clinical(data: Data) -> pd.DataFrame:
    """Return the clinical rows for the clean months. A run also takes out the rows a hard check failed, but
    the tests that use this have none."""
    return clinical_with_tier(data, clean_months(data))


def text_of(page: str) -> str:
    """Return the page's words as a reader gets them: no CSS, no chart drawing, one space between words."""
    page = re.sub(r"<style>.*?</style>", " ", page, flags=re.S)
    page = re.sub(r"<svg.*?</svg>", " ", page, flags=re.S)
    words = re.sub(r"<[^>]+>", " ", page)
    words = words.replace("&#x27;", "'").replace("&quot;", '"').replace("&amp;", "&")
    # The page prints curly quotation marks; the tests read more easily with straight ones.
    words = words.translate({0x2019: "'", 0x201C: '"', 0x201D: '"'})
    return re.sub(r"\s+", " ", words).replace(" .", ".").replace(" ,", ",").replace(" :", ":")


def edit(folder: Path, table: str, change: Callable[[dict[str, str]], None]) -> Path:
    """Change one of the made-up exports in place, row by row."""
    path = folder / f"{table}.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    for row in rows:
        change(row)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return folder


def add(row: dict[str, str], **by: int) -> None:
    for column, k in by.items():
        row[column] = str(int(row[column]) + k)
