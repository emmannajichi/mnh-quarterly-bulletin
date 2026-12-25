"""This module holds the facts about Rwanda that the checks hold the data against.

Each fact names its source, all of them public. Nothing
here comes from the five CSVs: a check is only worth something if its
yardstick is independent of the data it measures.
"""

from __future__ import annotations

# Since 2006 Rwanda has had four provinces, the City of Kigali and 30 districts. I took the list from Wikipedia's
# article "Districts of Rwanda" (https://en.wikipedia.org/wiki/Districts_of_Rwanda).
DISTRICTS_BY_PROVINCE: dict[str, tuple[str, ...]] = {
    "City of Kigali": ("Gasabo", "Kicukiro", "Nyarugenge"),
    "Eastern": ("Bugesera", "Gatsibo", "Kayonza", "Kirehe", "Ngoma", "Nyagatare", "Rwamagana"),
    "Northern": ("Burera", "Gakenke", "Gicumbi", "Musanze", "Rulindo"),
    "Southern": ("Gisagara", "Huye", "Kamonyi", "Muhanga", "Nyamagabe", "Nyanza", "Nyaruguru", "Ruhango"),
    "Western": ("Karongi", "Ngororero", "Nyabihu", "Nyamasheke", "Rubavu", "Rusizi", "Rutsiro"),
}
PROVINCE_OF: dict[str, str] = {
    district: province for province, districts in DISTRICTS_BY_PROVINCE.items() for district in districts
}

# The data writes "Kigali City" for the City of Kigali. I map the label instead
# of calling it an error: it's the same place under a common name.
PROVINCE_LABEL_IN_DATA: dict[str, str] = {
    "Kigali City": "City of Kigali",
    "Eastern": "Eastern",
    "Northern": "Northern",
    "Southern": "Southern",
    "Western": "Western",
}

# These are the tiers in facilities.csv, from the lowest level of care to the highest. Assumption: they are Rwanda's
# health centres, district hospitals, provincial hospitals, and national referral and teaching hospitals. That is my
# reading of the labels. They match the levels named in Wikipedia's article "Healthcare in Rwanda"
# (https://en.wikipedia.org/wiki/Healthcare_in_Rwanda), and the HMIS unit's facility list would confirm it.
TIER_ORDER: tuple[str, ...] = ("Health Center", "District", "Provincial", "Referral")
# A facility whose level is blank or misspelled still counts. It goes under this label, so the levels always add up
# to the total and nobody drops out of a figure unseen.
UNKNOWN_LEVEL = "Level not known"
HOSPITAL_TIERS = frozenset({"District", "Provincial", "Referral"})
