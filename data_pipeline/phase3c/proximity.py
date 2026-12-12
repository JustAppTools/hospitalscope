"""Deterministic, service-specific spherical proximity with conservative coverage."""

import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

import numpy as np

EARTH_RADIUS_KM = 6371.0088
TIE_KM = 1e-9
SERVICES = ("acute_inpatient", "general_emergency")
Service = Literal["acute_inpatient", "general_emergency"]
Status = Literal["assigned", "unresolved", "unassigned"]


def nonnegative(value: float) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


@dataclass(frozen=True)
class Point:
    lon: float
    lat: float

    def __post_init__(self):
        if (
            type(self.lon) not in (int, float)
            or not -180 <= self.lon <= 180
            or type(self.lat) not in (int, float)
            or not -90 <= self.lat <= 90
        ):
            raise ValueError(
                "Expected finite EPSG:4326 longitude and latitude in decimal degrees"
            )


@dataclass(frozen=True)
class PopulationPoint:
    geoid: str
    point: Point
    weight: int
    group_quarters: int = 0

    def __post_init__(self):
        if not re.fullmatch(r"[0-9]{5}(?:[0-9]{6}(?:[0-9]{1}|[0-9]{4})?)?", self.geoid):
            raise ValueError("Expected a county, tract, block-group or block GEOID")
        if (
            type(self.weight) is not int
            or self.weight <= 0
            or type(self.group_quarters) is not int
            or not 0 <= self.group_quarters <= self.weight
        ):
            raise ValueError(
                "Expected positive integer population and valid group-quarters component"
            )


@dataclass(frozen=True)
class Campus:
    campus_id: str
    point: Point
    uncertainty_km: float
    services: frozenset[Service]

    def __post_init__(self):
        if (
            not self.campus_id.strip()
            or not nonnegative(self.uncertainty_km)
            or not self.services
            or not self.services <= set(SERVICES)
        ):
            raise ValueError(
                "Expected a stable campus ID, uncertainty in km and approved services"
            )


@dataclass(frozen=True)
class UnresolvedCampus:
    campus_id: str
    services: frozenset[Service]
    point: Point | None = None
    uncertainty_km: float | None = None

    def __post_init__(self):
        if (
            not self.campus_id.strip()
            or not self.services
            or not self.services <= set(SERVICES)
            or (self.point is None) != (self.uncertainty_km is None)
            or (
                self.uncertainty_km is not None and not nonnegative(self.uncertainty_km)
            )
        ):
            raise ValueError(
                "Expected an unresolved campus with either a bounded disc or no position"
            )


@dataclass(frozen=True)
class Coverage:
    inventory_reviewed: bool
    outside_lower_bounds_km: dict[str, float] | None = None
    exhaustive: bool = False

    def __post_init__(self):
        if (
            type(self.inventory_reviewed) is not bool
            or type(self.exhaustive) is not bool
        ):
            raise ValueError(
                "Inventory review and exhaustive coverage require explicit decisions"
            )
        if self.exhaustive and (
            not self.inventory_reviewed or self.outside_lower_bounds_km is not None
        ):
            raise ValueError(
                "Exhaustive coverage requires a reviewed inventory with no omitted search area"
            )
        if self.outside_lower_bounds_km is not None and any(
            not nonnegative(value) for value in self.outside_lower_bounds_km.values()
        ):
            raise ValueError(
                "Expected finite nonnegative outside-search distance bounds in km"
            )

    def bound(self, geoid: str) -> float:
        if not self.inventory_reviewed:
            return 0.0
        if self.exhaustive:
            return math.inf
        return (self.outside_lower_bounds_km or {}).get(geoid, 0.0)


@dataclass(frozen=True)
class Assignment:
    geoid: str
    weight: int
    status: Status
    campus_id: str | None = None
    distance_km: float | None = None
    lower_km: float | None = None
    upper_km: float | None = None
    reason: str | None = None


def distances(origins: list[Point], sites: list[Point]) -> np.ndarray:
    origin = np.radians(np.array([(p.lon, p.lat) for p in origins]).reshape(-1, 2))
    site = np.radians(np.array([(p.lon, p.lat) for p in sites]).reshape(-1, 2))
    lat = origin[:, 1, None]
    site_lat = site[None, :, 1]
    half_longitude_difference = (site[None, :, 0] - origin[:, 0, None]) / 2
    latitude_factor = np.cos(lat) * np.cos(site_lat)
    haversine = np.sin((site_lat - lat) / 2) ** 2
    haversine += latitude_factor * np.sin(half_longitude_difference) ** 2
    np.clip(haversine, 0, 1, out=haversine)
    angle = 2 * np.arcsin(np.sqrt(haversine))
    # Complementary angle keeps near-antipodal separations away from asin(1).
    far = haversine > 0.5
    if np.any(far):
        complement = np.sin((site_lat + lat) / 2) ** 2
        complement += latitude_factor * np.cos(half_longitude_difference) ** 2
        angle[far] = np.pi - 2 * np.arcsin(np.sqrt(np.clip(complement[far], 0, 1)))
    return EARTH_RADIUS_KM * angle


def bounds_from_reviewed_cap(
    points: list[PopulationPoint],
    center: Point,
    radius_km: float,
) -> dict[str, float]:
    """Lower bounds where a complete spherical cap lies inside the search area."""
    if not nonnegative(radius_km) or radius_km > math.pi * EARTH_RADIUS_KM:
        raise ValueError("Expected a valid reviewed spherical cap radius in km")
    offsets = distances([p.point for p in points], [center])[:, 0]
    return {
        point.geoid: max(0.0, radius_km - float(offset))
        for point, offset in zip(points, offsets, strict=True)
    }


def assign(
    population: Iterable[PopulationPoint],
    campuses: Iterable[Campus],
    service: Service,
    coverage: Coverage,
    unresolved: Iterable[UnresolvedCampus] = (),
    *,
    chunk_size: int = 4096,
) -> list[Assignment]:
    if service not in SERVICES or type(chunk_size) is not int or chunk_size <= 0:
        raise ValueError("Expected a supported service and positive integer chunk size")
    points = sorted(population, key=lambda item: item.geoid)
    network = sorted(campuses, key=lambda site: site.campus_id)
    uncertain = list(unresolved)
    identifiers = [site.campus_id for site in [*network, *uncertain]]
    if len(set(identifiers)) != len(identifiers) or len(
        {p.geoid for p in points}
    ) != len(points):
        raise ValueError("Duplicate campus ID or population GEOID")
    sites = [site for site in network if service in site.services]
    possible = [site for site in uncertain if service in site.services]
    bounded = [site for site in possible if site.point is not None]
    if not sites:
        if coverage.exhaustive and not possible:
            return [
                Assignment(
                    p.geoid, p.weight, "unassigned", reason="verified_empty_network"
                )
                for p in points
            ]
        return [
            Assignment(
                p.geoid, p.weight, "unresolved", reason="missing_eligible_network"
            )
            for p in points
        ]
    radii = np.array([site.uncertainty_km for site in sites])
    result = []
    for offset in range(0, len(points), chunk_size):
        chunk = points[offset : offset + chunk_size]
        origins = [p.point for p in chunk]
        matrix = distances(origins, [site.point for site in sites])
        minimum = matrix.min(axis=1)
        indices = np.argmax(matrix <= minimum[:, None] + TIE_KM, axis=1)
        lower = np.maximum(0, matrix - radii)
        bounded_minimum = (
            np.maximum(
                0,
                distances(origins, [site.point for site in bounded])
                - np.array([site.uncertainty_km for site in bounded]),
            ).min(axis=1)
            if bounded
            else np.full(len(chunk), np.inf)
        )
        for index, (p, winner) in enumerate(zip(chunk, indices, strict=True)):
            nominal = float(matrix[index, winner])
            upper = min(math.pi * EARTH_RADIUS_KM, nominal + radii[winner])
            competitor = lower[index] <= upper + TIE_KM
            competitor[winner] = False
            if radii[winner] == 0:
                competitor &= radii > 0
            reason = None
            if coverage.bound(p.geoid) <= upper + TIE_KM:
                reason = "outside_search_or_unverified_inventory"
            elif (
                len(bounded) != len(possible)
                or bounded_minimum[index] <= upper + TIE_KM
            ):
                reason = "unresolved_candidate"
            elif np.any(competitor):
                reason = "coordinate_uncertainty"
            if reason is None:
                result.append(
                    Assignment(
                        p.geoid,
                        p.weight,
                        "assigned",
                        sites[winner].campus_id,
                        float(minimum[index]),
                        max(0.0, float(minimum[index] - radii[winner])),
                        float(upper),
                    )
                )
            else:
                result.append(
                    Assignment(p.geoid, p.weight, "unresolved", reason=reason)
                )
    return result


def summarize(
    rows: Iterable[Assignment], excluded: int, thresholds_km: Iterable[float]
) -> dict:
    if type(excluded) is not int or excluded < 0:
        raise ValueError("Expected a nonnegative excluded population weight")
    thresholds = list(thresholds_km)
    if not all(nonnegative(limit) for limit in thresholds) or len(thresholds) != len(
        set(thresholds)
    ):
        raise ValueError("Thresholds must be finite, nonnegative and distinct")
    rows = list(rows)
    status = Counter()
    campuses = Counter()
    thresholds_weights = {limit: Counter() for limit in sorted(thresholds)}
    for row in rows:
        status[row.status] += row.weight
        if row.status == "assigned":
            campuses[row.campus_id] += row.weight
        for limit, weights in thresholds_weights.items():
            category = row.status
            if row.status == "assigned":
                category = (
                    "within"
                    if row.upper_km <= limit
                    else "beyond"
                    if row.lower_km > limit
                    else "unresolved"
                )
            weights[category] += row.weight
    ordered = sorted(
        (row.distance_km, row.weight) for row in rows if row.status == "assigned"
    )
    assigned = status["assigned"]
    represented = status.total()
    total = represented + excluded
    percentiles = dict.fromkeys((10, 25, 50, 75, 90, 95))
    cumulative = 0
    for distance, weight in ordered:
        cumulative += weight
        for percent, value in percentiles.items():
            if value is None and cumulative * 100 >= percent * assigned:
                percentiles[percent] = distance
    return {
        "enumerated": total,
        "represented": represented,
        "excluded": excluded,
        "assigned": assigned,
        "unassigned": status["unassigned"],
        "unresolved": status["unresolved"],
        "distance_summary_status": "available" if assigned else "unavailable",
        "assigned_weighted_mean_km": math.fsum(d * w for d, w in ordered) / assigned
        if assigned
        else None,
        "assigned_weighted_median_km": percentiles[50],
        "assigned_weighted_percentiles_km": percentiles,
        "thresholds": {
            limit: {
                "denominator": total,
                "excluded": excluded,
                **{
                    key: weights[key]
                    for key in ("within", "beyond", "unassigned", "unresolved")
                },
            }
            for limit, weights in thresholds_weights.items()
        },
        "campus_assigned_weights": dict(sorted(campuses.items())),
        "unresolved_by_reason": dict(sorted(_reasons(rows).items())),
    }


def _reasons(rows: list[Assignment]) -> Counter:
    counts = Counter()
    for row in rows:
        if row.status == "unresolved":
            counts[row.reason] += row.weight
    return counts


def geographic_summaries(
    rows: Iterable[Assignment],
    excluded_by_geoid: dict[str, int],
    thresholds_km: Iterable[float],
) -> dict:
    result = {}
    rows = list(rows)
    thresholds_km = tuple(thresholds_km)
    for level, length in (("county", 5), ("tract", 11)):
        grouped = defaultdict(list)
        excluded = Counter()
        for row in rows:
            if len(row.geoid) >= length:
                grouped[row.geoid[:length]].append(row)
        for geoid, weight in excluded_by_geoid.items():
            if len(geoid) >= length:
                excluded[geoid[:length]] += weight
        result[level] = {
            geoid: summarize(grouped[geoid], excluded[geoid], thresholds_km)
            for geoid in sorted(grouped.keys() | excluded.keys())
        }
    return result
