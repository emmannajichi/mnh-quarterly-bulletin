"""This module says which province a GPS point falls in, and how far outside Rwanda it is.

My first check only knew the country's northernmost, southernmost, westernmost
and easternmost points. The box they make also covers parts of four neighbours,
so it passed most of the points that are really abroad. Drawing the points over
the provinces showed it, and this module is the fix.

The outlines come from geoBoundaries (assets/README.md has the source and the
licence). I thinned them until no point of the border moved by more than about
300 metres, which keeps the file small. Assumption: that and the original
drawing leave the border good to about a kilometre, so a point is only called
outside when it's more than that away.
"""

from __future__ import annotations

import json
import math
from importlib.resources import files

# A ring is one closed outline, as a list of points. Each point is a longitude and then a latitude.
Ring = list[tuple[float, float]]

# Assumption: the outlines are good to about a kilometre, for the reasons at the top of this file. A point has to be
# further out than that before I call it outside.
MARGIN_KM = 1.0
# One degree of latitude is about 111.2 km everywhere. A degree of longitude gets shorter away from the equator, so
# I multiply this by the cosine of the latitude.
KM_PER_DEGREE = 111.2

_RAW = json.loads((files("mnh_bulletin") / "assets" / "provinces.json").read_text(encoding="utf-8"))
PROVINCES: dict[str, Ring] = {name: [(p[0], p[1]) for p in ring] for name, ring in _RAW["provinces"].items()}


def _inside(lon: float, lat: float, ring: Ring) -> bool:
    """Say whether the point is inside the outline. I use ray casting: a line drawn from the point crosses the
    border an odd number of times if it starts inside."""
    odd = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1], strict=True):
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            odd = not odd
    return odd


def _km_to_edge(lon: float, lat: float, ring: Ring) -> float:
    """Return the shortest distance to the border in km, measured on a flat map. Assumption: Rwanda is small enough
    for a flat map to be right to well within the margin."""
    kx, ky = KM_PER_DEGREE * math.cos(math.radians(lat)), KM_PER_DEGREE
    best = math.inf
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1], strict=True):
        ax, ay, dx, dy = (x1 - lon) * kx, (y1 - lat) * ky, (x2 - x1) * kx, (y2 - y1) * ky
        length = dx * dx + dy * dy
        t = 0.0 if length == 0 else min(1.0, max(0.0, -(ax * dx + ay * dy) / length))
        best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def km_outside(lat: float, lon: float, province: str | None = None) -> float:
    """Return how far the point lies outside one province, or outside Rwanda if none is named. Zero means inside."""
    rings = [PROVINCES[province]] if province else list(PROVINCES.values())
    if any(_inside(lon, lat, ring) for ring in rings):
        return 0.0
    return min(_km_to_edge(lon, lat, ring) for ring in rings)


def province_at(lat: float, lon: float) -> str | None:
    """Return the province the point falls in, or the nearest one if it's within the margin of a border."""
    name, away = min(((p, km_outside(lat, lon, p)) for p in PROVINCES), key=lambda pair: pair[1])
    return name if away <= MARGIN_KM else None
