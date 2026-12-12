"""Compute a conservative distance bound to the edge of a regional search."""

import math

from shapely import contains, distance, points
from shapely.geometry.base import BaseGeometry

from .proximity import EARTH_RADIUS_KM, PopulationPoint


def search_edge_bounds(
    population: list[PopulationPoint], search_area: BaseGeometry
) -> dict[str, float]:
    if (
        search_area.is_empty
        or not search_area.is_valid
        or search_area.geom_type not in {"Polygon", "MultiPolygon"}
    ):
        raise ValueError("Expected a valid regional search polygon")
    west, south, east, north = search_area.bounds
    span = math.radians(max(east - west, north - south)) / 2
    if not 0 < span < math.pi / 2 or not -90 < south < north < 90:
        raise ValueError(
            "Search bounds must avoid poles and span less than 180 degrees"
        )
    if not population:
        return {}
    origins = points(
        [p.point.lon for p in population], [p.point.lat for p in population]
    )
    inside = contains(search_area, origins)
    # On this bounded longitude/latitude window chord length is at least the
    # Euclidean angular separation scaled by cos(max latitude) and sinc(span).
    # The shorter spherical arc to any omitted point must cross this boundary.
    scale = (
        EARTH_RADIUS_KM
        * math.pi
        / 180
        * math.cos(math.radians(max(abs(south), abs(north))))
        * math.sin(span)
        / span
    )
    distances = distance(origins, search_area.boundary)
    return {
        point.geoid: max(0.0, float(gap) * scale - 1e-8) if covered else 0.0
        for point, gap, covered in zip(population, distances, inside, strict=True)
    }
