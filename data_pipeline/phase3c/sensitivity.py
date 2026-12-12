"""Population aggregation and explicitly hypothetical removal analysis."""

import math
from collections import Counter, defaultdict

from .proximity import Assignment, Point, PopulationPoint

LEVELS = {"county": 5, "tract": 11, "block_group": 12}


def coarsen(
    points: list[PopulationPoint],
    level: str,
    representatives: dict[str, Point] | None = None,
) -> list[PopulationPoint]:
    width = LEVELS[level]
    groups = defaultdict(list)
    if any(len(point.geoid) < width for point in points):
        raise ValueError("Cannot infer a finer geography from a coarser point")
    for point in points:
        groups[point.geoid[:width]].append(point)
    if representatives is not None and not groups.keys() <= representatives.keys():
        raise ValueError("Missing coarse geography representative")
    return [
        PopulationPoint(
            geoid,
            center(rows) if representatives is None else representatives[geoid],
            sum(row.weight for row in rows),
            sum(row.group_quarters for row in rows),
        )
        for geoid, rows in sorted(groups.items())
    ]


def center(points: list[PopulationPoint]) -> Point:
    radians = [
        (math.radians(row.point.lon), math.radians(row.point.lat), row.weight)
        for row in points
    ]
    x = math.fsum(w * math.cos(lat) * math.cos(lon) for lon, lat, w in radians)
    y = math.fsum(w * math.cos(lat) * math.sin(lon) for lon, lat, w in radians)
    z = math.fsum(w * math.sin(lat) for _, lat, w in radians)
    horizontal = math.hypot(x, y)
    if math.hypot(horizontal, z) <= math.fsum(w for _, _, w in radians) * 1e-12:
        raise ValueError("Unstable spherical population center")
    return Point(
        math.degrees(math.atan2(y, x)), math.degrees(math.atan2(z, horizontal))
    )


def changes(baseline: dict, variant: dict) -> dict:
    result = {}
    for key in ("assigned_weighted_mean_km", "assigned_weighted_median_km", "assigned"):
        first, second = baseline[key], variant[key]
        absolute = None if first is None or second is None else second - first
        result[key] = {
            "absolute": absolute,
            "relative_pct": 100 * absolute / first
            if absolute is not None and first
            else None,
        }
    return result


def removal(
    baseline: list[Assignment],
    variant: list[Assignment],
    removed_id: str,
) -> dict:
    first = {row.geoid: row for row in baseline}
    second = {row.geoid: row for row in variant}
    if (
        len(first) != len(baseline)
        or len(second) != len(variant)
        or first.keys() != second.keys()
        or any(row.campus_id == removed_id for row in variant)
    ):
        raise ValueError(
            "Removal requires unchanged population and absence of the selected campus"
        )
    transitions = Counter()
    for geoid, row in first.items():
        after = second[geoid]
        if row.weight != after.weight:
            raise ValueError("Facility removal changed population weights")
        if row.status == "assigned" and after.status == "assigned":
            if after.distance_km < row.distance_km:
                raise ValueError("Removing a facility improved a modeled minimum")
            if after.distance_km > row.distance_km:
                transitions["distance_increased"] += row.weight
            if row.campus_id != after.campus_id:
                transitions["campus_changed"] += row.weight
        if row.status == "assigned" and after.status != "assigned":
            transitions[f"lost_assignment_to_{after.status}"] += row.weight
    return {
        key: transitions[key]
        for key in (
            "distance_increased",
            "campus_changed",
            "lost_assignment_to_unassigned",
            "lost_assignment_to_unresolved",
        )
    }
