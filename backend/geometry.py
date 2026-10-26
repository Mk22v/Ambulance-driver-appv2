"""Distance and bearing helpers (WGS84 sphere)."""

from __future__ import annotations

from math import atan2, cos, degrees, radians, sin, sqrt

EARTH_RADIUS_M = 6_371_000.0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1 = radians(lat1)
    p2 = radians(lat2)
    dphi = radians(lat2 - lat1)
    dlmb = radians(lon2 - lon1)
    a = sin(dphi / 2) ** 2 + cos(p1) * cos(p2) * sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_M * atan2(sqrt(a), sqrt(1 - a))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Forward azimuth from point 1 to point 2, degrees [0, 360)."""
    p1 = radians(lat1)
    p2 = radians(lat2)
    dlmb = radians(lon2 - lon1)
    x = sin(dlmb) * cos(p2)
    y = cos(p1) * sin(p2) - sin(p1) * cos(p2) * cos(dlmb)
    return (degrees(atan2(x, y)) + 360.0) % 360.0


def angular_diff_deg(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def heading_in_range(heading: float, start: float, end: float) -> bool:
    """True if heading is inside [start, end] degrees, including wrap-around."""
    h = heading % 360.0
    s = start % 360.0
    e = end % 360.0
    if s <= e:
        return s <= h <= e
    return h >= s or h <= e


def matched_arm_index(heading: float, ranges: list[list[float]]) -> int | None:
    """1-based index of the first approach range that contains heading."""
    for i, pair in enumerate(ranges, start=1):
        if len(pair) < 2:
            continue
        if heading_in_range(heading, pair[0], pair[1]):
            return i
    return None


def offset_latlon(lat: float, lon: float, east_m: float, north_m: float) -> tuple[float, float]:
    lat2 = lat + north_m / 111_320.0
    denom = 111_320.0 * cos(radians(lat))
    lon2 = lon if abs(denom) < 1e-9 else lon + east_m / denom
    return lat2, lon2
