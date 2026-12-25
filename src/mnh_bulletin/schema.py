"""This module says what each column of the five files should hold.

I wrote this before trusting any number in the files. Each column gets a
kind (which decides how parse.py reads it), a unit, the answers it may
hold, and my reading of what it means. Where I can't be sure what a
column means, the meaning says so, and says what is missing.

The meaning and the unit are for people, and the kind and the answers are for
the parser. I keep them in one place so that this file is also the project's
data dictionary, and the two can't drift apart.
"""

from __future__ import annotations

from dataclasses import dataclass

# These are the kinds a column can be, and each has exactly one parsing rule in parse.py:
# - An id is a facility's code, which joins the five files.
# - A month is written YYYY-MM. Two columns use the word "Never" where a date is missing, so they have a kind of
#   their own, month_or_never.
# - A count is a whole number, zero or more. A decimal is any number.
# - A percent is text such as "63%", which I turn into 63.0.
# - A category is one of a fixed list of answers.
# - A place is a district or a province, and checks.py holds its name against reference.py.
# - A text is free text, such as a facility's name.
KINDS = ("id", "month", "count", "decimal", "percent", "month_or_never", "category", "place", "text")


@dataclass(frozen=True)
class Column:
    """This describes one column: its name, how to read it, what it means, its unit and the answers it may hold.
    Where a meaning is my own reading, it says "Assumption:", or says that nothing states it."""

    name: str
    kind: str
    meaning: str
    unit: str = ""
    # Only a category lists its allowed answers. When the answers have an order, I list them from lowest to highest.
    allowed: tuple[str, ...] = ()
    ordinal: bool = False

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"{self.name}: unknown kind {self.kind!r}")
        if self.kind == "category" and not self.allowed:
            raise ValueError(f"{self.name}: a category needs its allowed answers")


YES_NO = ("No", "Yes")
NO_PARTIAL_YES = ("No", "Partial", "Yes")

SCHEMA: dict[str, tuple[Column, ...]] = {
    # This file should have one row per facility per month. The sample breaks that: every facility's
    # January and March appear twice.
    "clinical_neonatal": (
        Column("facility_id", "id", "Facility code; joins to facilities.csv"),
        Column("reporting_month", "month", "The month the counts cover"),
        Column(
            "total_deliveries",
            "count",
            "Deliveries in the month. Always equals live births plus stillbirths. "
            "Assumption: it counts babies, not mothers, so twins count twice",
            "deliveries",
        ),
        Column("live_births", "count", "Babies born alive", "births"),
        Column(
            "neonatal_deaths_0_7d",
            "count",
            "Newborn deaths in the first week of life, as the facility recorded them (where day 7 falls isn't stated)",
            "deaths",
        ),
        Column(
            "neonatal_deaths_8_28d",
            "count",
            "Newborn deaths from day 8 to day 28. How a facility learns of a death after discharge isn't stated",
            "deaths",
        ),
        Column("stillbirths", "count", "Babies born dead (the threshold for counting one isn't stated)", "births"),
        Column("death_birth_asphyxia", "count", "Newborn deaths with birth asphyxia as the cause", "deaths"),
        Column("death_prematurity", "count", "Newborn deaths with prematurity as the cause", "deaths"),
        Column("death_sepsis", "count", "Newborn deaths with sepsis as the cause", "deaths"),
        Column("death_congenital", "count", "Newborn deaths with a congenital condition as the cause", "deaths"),
        Column(
            "death_other",
            "count",
            "Newborn deaths from any other cause. The five causes add up to all newborn deaths",
            "deaths",
        ),
        Column(
            "avg_gestational_age",
            "decimal",
            "Average weeks of pregnancy at birth (which births it averages over isn't stated)",
            "weeks",
        ),
        Column(
            "preterm_births_28_32w",
            "count",
            "Births at 28 to 32 weeks (the form doesn't say whether 32 weeks belongs here or in the next band)",
            "births",
        ),
        Column(
            "preterm_births_32_37w",
            "count",
            "Births at 32 to 37 weeks. There is no band for births before 28 weeks",
            "births",
        ),
        Column("apgar_less_7_at_5min", "count", "Babies scoring under 7 on the Apgar test at 5 minutes", "babies"),
        Column("birth_weight_less_2500g", "count", "Babies born under 2,500 g (low birth weight)", "babies"),
    ),
    # This file has one row per facility and no date or period column, so I read it as a snapshot.
    "facilities": (
        Column("facility_id", "id", "Facility code, unique in each snapshot file"),
        Column(
            "facility_name", "text", "Facility name. In the sample it contradicts tier_level for 62 of 117 facilities"
        ),
        Column("district", "place", "One of Rwanda's 30 districts"),
        Column("province", "place", "Province; 'Kigali City' means the City of Kigali"),
        Column(
            "tier_level",
            "category",
            "Level of care. Assumption: the four tiers are Rwanda's levels of care (reference.py)",
            "",
            ("Health Center", "District", "Provincial", "Referral"),
            True,
        ),
        Column(
            "gps_lat",
            "decimal",
            "Latitude, decimal degrees, south negative. In the sample, points don't fit their districts",
            "degrees",
        ),
        Column("gps_lon", "decimal", "Longitude, decimal degrees", "degrees"),
        Column(
            "nicu_available",
            "category",
            "Whether the facility has a newborn intensive care unit ('Partial' isn't defined)",
            "",
            NO_PARTIAL_YES,
            True,
        ),
        Column("nicu_beds", "count", "Newborn intensive care beds", "beds"),
        Column("incubators_functional", "count", "Incubators that work", "incubators"),
        Column("incubators_total", "count", "All incubators, working or not", "incubators"),
        Column("radiant_warmers", "count", "Radiant warmers (overhead heaters for newborns)", "warmers"),
        Column("phototherapy_units", "count", "Phototherapy units (light treatment for jaundice)", "units"),
        Column("cpap_machines", "count", "CPAP machines (breathing support)", "machines"),
        Column("resuscitation_tables", "count", "Newborn resuscitation tables", "tables"),
        Column(
            "kangaroo_care_space",
            "category",
            "Whether there is space for kangaroo mother care",
            "",
            NO_PARTIAL_YES,
            True,
        ),
        Column("electricity_reliable", "category", "Whether mains power is reliable", "", YES_NO, True),
        Column("backup_generator", "category", "Whether there is a backup generator", "", YES_NO, True),
    ),
    # This file has one row per facility and no date or period column, so I read it as a snapshot.
    "governance": (
        Column("facility_id", "id", "Facility code"),
        Column(
            "newborn_protocol_exists",
            "category",
            "Whether a newborn care protocol exists ('Outdated' isn't defined; in the sample it splits at a date)",
            "",
            ("No", "Outdated", "Yes"),
            True,
        ),
        Column("protocol_last_updated", "month_or_never", "When the protocol was last updated, or 'Never'", "month"),
        Column(
            "death_audits_conducted_pct",
            "percent",
            "Share of newborn deaths audited (my reading; the denominator isn't stated)",
            "%",
        ),
        Column("staff_trained_on_protocol_pct", "percent", "Share of staff trained on the protocol", "%"),
        Column(
            "quality_improvement_active",
            "category",
            "Whether a quality improvement project is running",
            "",
            YES_NO,
            True,
        ),
        Column("supervision_visits_quarterly", "count", "Supervision visits per quarter", "visits"),
        Column(
            "hmis_reporting_completeness",
            "percent",
            "Reporting completeness in the HMIS. Which reports and which period it covers isn't stated",
            "%",
        ),
        Column("bag_mask_ventilation_competency", "percent", "Share of staff competent in bag-mask ventilation", "%"),
        Column("thermal_care_protocol_compliance", "percent", "Compliance with the thermal care protocol", "%"),
        Column("infection_prevention_score", "percent", "Infection prevention score", "%"),
    ),
    # This file has one row per facility and no date or period column, so I read it as a snapshot.
    "healthcare_workers": (
        Column("facility_id", "id", "Facility code"),
        Column("total_nurses", "count", "All nurses (headcount or full-time equivalent: not stated)", "staff"),
        Column(
            "neonatal_trained_nurses",
            "count",
            "Nurses with newborn care training; never more than total_nurses",
            "staff",
        ),
        Column("midwives", "count", "Midwives", "staff"),
        Column("obstetricians", "count", "Obstetricians", "staff"),
        Column("pediatricians", "count", "Paediatricians", "staff"),
        Column("neonatologists", "count", "Neonatologists (newborn specialists)", "staff"),
        Column("anesthetists", "count", "Anaesthetists", "staff"),
        Column(
            "last_neonatal_training_date",
            "month_or_never",
            "When newborn care training last happened, or 'Never' (yet 36 'Never' facilities have trained nurses)",
            "month",
        ),
        Column(
            "staff_per_delivery_2024",
            "decimal",
            "A staffing ratio for 2024 that I can't rebuild from the files, and whose formula nobody states",
            "ratio",
        ),
        Column(
            "night_shift_coverage",
            "category",
            "Night-shift cover. 'None' is an answer, not a blank",
            "",
            ("None", "Partial", "Full"),
            True,
        ),
    ),
    # This file has one row per facility and no date or period column, so I read it as a snapshot.
    "operations": (
        Column("facility_id", "id", "Facility code"),
        Column("avg_referral_time_hrs", "decimal", "Average time to complete a referral", "hours"),
        Column("referrals_out_monthly", "count", "Referrals sent out per month", "referrals"),
        Column("referrals_in_monthly", "count", "Referrals received per month", "referrals"),
        Column("oxygen_cylinders_available", "count", "Oxygen cylinders on hand", "cylinders"),
        Column("oxygen_concentrators", "count", "Oxygen concentrators", "machines"),
        Column("oxygen_plant", "category", "Whether the facility has an oxygen plant", "", YES_NO, True),
        Column("ambulance_available", "category", "Whether an ambulance is available", "", YES_NO, True),
        Column(
            "kangaroo_care_practiced", "category", "Whether kangaroo mother care is practised", "", NO_PARTIAL_YES, True
        ),
        Column(
            "essential_drugs_stockouts_days",
            "count",
            "Days out of stock of essential drugs, over a period nobody states",
            "days",
        ),
        Column(
            "antibiotics_available",
            "category",
            "How often antibiotics are available",
            "",
            ("Rarely", "Sometimes", "Usually", "Always"),
            True,
        ),
        Column(
            "surfactant_available",
            "category",
            "Whether surfactant (for premature lungs) is available",
            "",
            YES_NO,
            True,
        ),
        Column("referral_feedback_rate", "percent", "Share of referrals that get feedback", "%"),
    ),
}

# These four files have one row per facility and no date. Assumption: they describe the facilities at about the end of
# October 2025, which is the latest date in them. That is a year after the clinical file's months, so I never use one
# to explain the other.
SNAPSHOT_TABLES = ("facilities", "governance", "healthcare_workers", "operations")

# The bulletin's figures are built from these columns. When one of them arrives in a new format, the run stops. A fault
# in any other column is only reported by the checks, because no figure depends on it.
FIGURES_USE: dict[str, frozenset[str]] = {
    "clinical_neonatal": frozenset(col.name for col in SCHEMA["clinical_neonatal"]),
    "facilities": frozenset({"facility_id", "facility_name", "district", "province", "tier_level"}),
    "governance": frozenset({"facility_id", "hmis_reporting_completeness"}),
}
