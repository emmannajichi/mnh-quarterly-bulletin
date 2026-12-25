"""This module makes up a set of the five exports, small enough to read in full.

This is test data only. It has six invented facilities, from January to November 2024, and none of
these numbers describes a real one. They let every CI run go end to end without the sample I was
given, which stays out of the repo.

I planted the sample's main problems, one of each, so the run has something
to handle:
  - every facility reported January twice (held back)
  - nobody reported February (held back)
  - MUS005 is named a health centre but filed at the Referral tier (repaired)
  - RUB006's GPS point is north of Rwanda (repaired: placed by district)
  - RUB006 answers "None" for night-shift cover (a default pandas read loses it)
Everything else is clean, and the arithmetic rules hold in every row.
"""

from __future__ import annotations

import csv
from pathlib import Path

from mnh_bulletin.schema import SCHEMA

FACILITIES = [
    # Each line gives the id, name, district, province, level, latitude, longitude and deliveries a month.
    ("GAS001", "Gasabo District Hospital", "Gasabo", "Kigali City", "District", -1.94, 30.10, 120),
    ("GAS002", "Gasabo Health Center 1", "Gasabo", "Kigali City", "Health Center", -1.92, 30.12, 60),
    ("HUY003", "Huye Health Center 1", "Huye", "Southern", "Health Center", -2.60, 29.74, 50),
    ("HUY004", "Huye Provincial Hospital", "Huye", "Southern", "Provincial", -2.59, 29.75, 150),
    ("MUS005", "Musanze Health Center 2", "Musanze", "Northern", "Referral", -1.50, 29.63, 80),
    ("RUB006", "Rubavu District Hospital", "Rubavu", "Western", "District", -0.90, 29.26, 100),
]
# February is missing on purpose, as it is in the sample.
MONTHS = [f"2024-{m:02d}" for m in range(1, 12) if m != 2]


def clinical_rows() -> list[dict[str, object]]:
    rows = []
    for fid, *_, base in FACILITIES:
        for i, month in enumerate(MONTHS):
            copies = 2 if month == "2024-01" else 1
            for copy in range(copies):
                deliveries = base + (i % 3) * 2 + copy * 5
                still = 2 + (i % 2)
                rows.append(
                    {
                        "facility_id": fid,
                        "reporting_month": month,
                        "total_deliveries": deliveries,
                        "live_births": deliveries - still,
                        "neonatal_deaths_0_7d": 3,
                        "neonatal_deaths_8_28d": 1,
                        "death_birth_asphyxia": 1,
                        "death_prematurity": 1,
                        "death_sepsis": 1,
                        "death_congenital": 0,
                        "death_other": 1,
                        "avg_gestational_age": 38.1,
                        "preterm_births_28_32w": 1,
                        "preterm_births_32_37w": 5,
                        "apgar_less_7_at_5min": 3,
                        "birth_weight_less_2500g": 7,
                        "stillbirths": still,
                    }
                )
    return rows


def snapshot_rows(table: str) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for fid, name, district, province, tier, lat, lon, _ in FACILITIES:
        if table == "facilities":
            rows.append(
                {
                    "facility_id": fid,
                    "facility_name": name,
                    "district": district,
                    "province": province,
                    "tier_level": tier,
                    "gps_lat": lat,
                    "gps_lon": lon,
                    "nicu_available": "No",
                    "nicu_beds": 0,
                    "incubators_functional": 1,
                    "incubators_total": 2,
                    "radiant_warmers": 2,
                    "phototherapy_units": 1,
                    "cpap_machines": 0,
                    "resuscitation_tables": 1,
                    "kangaroo_care_space": "Yes",
                    "electricity_reliable": "Yes",
                    "backup_generator": "Yes",
                }
            )
        elif table == "governance":
            rows.append(
                {
                    "facility_id": fid,
                    "newborn_protocol_exists": "Yes",
                    "protocol_last_updated": "2023-06",
                    "death_audits_conducted_pct": "80%",
                    "staff_trained_on_protocol_pct": "70%",
                    "quality_improvement_active": "Yes",
                    "supervision_visits_quarterly": 2,
                    "hmis_reporting_completeness": "90%",
                    "bag_mask_ventilation_competency": "75%",
                    "thermal_care_protocol_compliance": "85%",
                    "infection_prevention_score": "88%",
                }
            )
        elif table == "healthcare_workers":
            rows.append(
                {
                    "facility_id": fid,
                    "total_nurses": 20,
                    "neonatal_trained_nurses": 5,
                    "midwives": 10,
                    "obstetricians": 1,
                    "pediatricians": 1,
                    "neonatologists": 0,
                    "anesthetists": 1,
                    "last_neonatal_training_date": "2024-03",
                    "staff_per_delivery_2024": 0.25,
                    "night_shift_coverage": "None" if fid == "RUB006" else "Full",
                }
            )
        else:
            rows.append(
                {
                    "facility_id": fid,
                    "avg_referral_time_hrs": 2.5,
                    "referrals_out_monthly": 5,
                    "referrals_in_monthly": 3,
                    "oxygen_cylinders_available": 4,
                    "oxygen_concentrators": 1,
                    "oxygen_plant": "No",
                    "ambulance_available": "Yes",
                    "kangaroo_care_practiced": "Yes",
                    "essential_drugs_stockouts_days": 3,
                    "antibiotics_available": "Usually",
                    "surfactant_available": "No",
                    "referral_feedback_rate": "60%",
                }
            )
    return rows


def write(folder: Path) -> Path:
    """Write the five made-up exports into folder, with the columns in the schema's order. The lines end the same way on
    every computer, because the page knows these files by their hashes (sources.EXAMPLE_SHA256)."""
    folder.mkdir(parents=True, exist_ok=True)
    for table, cols in SCHEMA.items():
        rows = clinical_rows() if table == "clinical_neonatal" else snapshot_rows(table)
        with (folder / f"{table}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=[c.name for c in cols], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return folder
