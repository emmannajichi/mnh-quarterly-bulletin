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

# Rwanda's extreme points, in decimal degrees (south is negative). Source: Wikipedia,
# "Geography of Rwanda", its extreme points table, https://en.wikipedia.org/wiki/Geography_of_Rwanda
NORTHERNMOST_LAT = -1.04750  # 1 deg 02' 51" S, on the Uganda border
SOUTHERNMOST_LAT = -2.83972  # 2 deg 50' 23" S, on the Burundi border
WESTERNMOST_LON = 28.86167  # 28 deg 51' 42" E, in the Rusizi river
EASTERNMOST_LON = 30.89917  # 30 deg 53' 57" E, in the Kagera river

# Kigali's centre and the City of Kigali's area. Source: Wikipedia, "Kigali", its infobox,
# https://en.wikipedia.org/wiki/Kigali
KIGALI_LAT = -1.95250
KIGALI_LON = 30.11500
KIGALI_AREA_KM2 = 730
# A circle of 730 km2 has a radius of about 15 km. I allow twice that, so only
# clear misplacements fail: the city isn't a circle, and its centre point is
# a convention, not its middle.
KIGALI_RADIUS_KM = 30.0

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
