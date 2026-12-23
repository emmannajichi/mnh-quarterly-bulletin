"""Facts about Rwanda that the checks hold the data against.

Each fact names its source, all of them public. Nothing
here comes from the five CSVs: a check is only worth something if its
yardstick is independent of the data it measures.
"""

from __future__ import annotations

# Four provinces plus the City of Kigali, and 30 districts, since 2006.
# Source: Wikipedia, "Districts of Rwanda", https://en.wikipedia.org/wiki/Districts_of_Rwanda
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

# The tiers in facilities.csv, read as Rwanda's levels of care.
# Assumption: the match is my reading of the labels. They match the levels named in
# Wikipedia's "Healthcare in Rwanda" (https://en.wikipedia.org/wiki/Healthcare_in_Rwanda)
# and in the news report below; the HMIS unit's facility list would confirm it.
TIER_TO_LEVEL: dict[str, str] = {
    "Health Center": "Health centre",
    "District": "District hospital",
    "Provincial": "Provincial hospital",
    "Referral": "National referral and teaching hospital",
}
TIER_ORDER: tuple[str, ...] = ("Health Center", "District", "Provincial", "Referral")
HOSPITAL_TIERS = frozenset({"District", "Provincial", "Referral"})

# How many of each level Rwanda has, from a July 2024 news report: The New Times,
# "Kwibohora 30", https://www.newtimes.co.rw/article/18168/news/health/kwibohora-30-thirty-years-of-rebuilding-rwandas-healthcare-from-scratch/amp
# I only saw it as a search extract, so I use it for scale, never as a target.
# The Ministry's own facility list would settle it.
NATIONAL_COUNTS_2024: dict[str, int] = {
    "Health post": 1252,
    "Health centre": 510,
    "District hospital": 40,
    "Provincial hospital": 4,
    "National referral and teaching hospital": 8,
}
