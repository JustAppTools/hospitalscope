"""Check address estimates using versioned Texas polygons and independent locator output."""

import csv
import io
import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZipFile

from ..records import ccn
from ..sources import PipelineError
from .model import Address, clean_label, normalize_address

NAD83 = 4269
REFERENCE_SOURCE = "texas-dshs-reference"
type Point = tuple[float, float]  # Longitude, latitude.
type BBox = tuple[float, float, float, float]


def texas_envelope(point: Point) -> bool:
    x, y = point
    return -106.70 <= x <= -93.38 and 25.70 <= y <= 36.51


def global_point(x: object, y: object) -> Point | None:
    if isinstance(x, bool) or isinstance(y, bool):
        return None
    try:
        point = float(x), float(y)
    except TypeError, ValueError:
        return None
    lon, lat = point
    if math.isfinite(lon) and math.isfinite(lat) and abs(lon) <= 180 and abs(lat) <= 90:
        return point
    return None


def distance_m(first: Point, second: Point) -> float:
    lon1, lat1, lon2, lat2 = map(math.radians, (*first, *second))
    a = math.sin((lat2 - lat1) / 2) ** 2 + (
        math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 6_371_008.8 * 2 * math.asin(math.sqrt(min(1, a)))


def _bbox(points: tuple[Point, ...]) -> BBox:
    x, y = zip(*points, strict=True)
    return min(x), min(y), max(x), max(y)


def _within(point: Point, bounds: BBox) -> bool:
    x, y = point
    return bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3]


@dataclass(frozen=True)
class Ring:
    vertices: tuple[Point, ...]
    bounds: BBox

    def relation(self, point: Point) -> int:
        if not _within(point, self.bounds):
            return 0
        x, y = point
        inside = False
        previous = self.vertices[-1]
        for px, py in self.vertices:
            ax, ay = previous
            cross = (px - ax) * (y - ay) - (py - ay) * (x - ax)
            if (
                abs(cross) <= 1e-12
                and min(ax, px) <= x <= max(ax, px)
                and min(ay, py) <= y <= max(ay, py)
            ):
                return 2
            if (ay > y) != (py > y) and x < (px - ax) * (y - ay) / (py - ay) + ax:
                inside = not inside
            previous = px, py
        return int(inside)


@dataclass(frozen=True)
class Polygon:
    id: str
    rings: tuple[Ring, ...]
    representatives: tuple[Point, ...]

    def relation(self, point: Point) -> int:
        # Even/odd parity handles islands and holes regardless of ring winding.
        inside = 0
        for ring in self.rings:
            relation = ring.relation(point)
            if relation == 2:
                return 2
            inside ^= relation
        return inside


def make_ring(vertices: list) -> Ring:
    if len(vertices) < 4 or vertices[0] != vertices[-1]:
        raise PipelineError("Expected a closed geographic polygon ring.")
    points = []
    for vertex in vertices:
        if len(vertex) != 2 or (point := global_point(*vertex)) is None:
            raise PipelineError("Invalid boundary coordinate.")
        points.append(point)
    points = tuple(points)
    return Ring(points, _bbox(points))


def _features(path: Path, geometry_type: str, count: int) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if (
        data.get("spatialReference", {}).get("wkid") != NAD83
        or data.get("geometryType") != geometry_type
        or data.get("exceededTransferLimit")
        or len(data.get("features", [])) != count
    ):
        raise PipelineError(
            f"Unexpected ArcGIS schema, CRS, or record count: {path.name}"
        )
    return data["features"]


def read_polygons(path: Path, count: int) -> dict[str, Polygon]:
    polygons = {}
    for feature in _features(path, "esriGeometryPolygon", count):
        attrs = feature["attributes"]
        identifier = str(attrs["GEOID"])
        shapes = tuple(make_ring(ring) for ring in feature["geometry"]["rings"])
        if identifier in polygons or not identifier.startswith("48") or not shapes:
            raise PipelineError(f"Unexpected or duplicate Texas polygon: {identifier}")
        points = tuple(
            point
            for prefix in ("CENT", "INTPT")
            if (point := global_point(attrs[f"{prefix}LON"], attrs[f"{prefix}LAT"]))
            is not None
        )
        polygons[identifier] = Polygon(identifier, shapes, points)
    return polygons


def _gaz_rows(data: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(data), delimiter="|")
    if not {"GEOID", "INTPTLAT", "INTPTLONG"} <= set(reader.fieldnames or ()):
        raise PipelineError("Unexpected 2026 Gazetteer headers.")
    return list(reader)


def read_representatives(
    places: Path, zctas: Path
) -> tuple[dict[str, list[Point]], dict[str, Point]]:
    names = defaultdict(list)
    for row in _gaz_rows(places.read_text(encoding="utf-8-sig")):
        if point := global_point(row["INTPTLONG"], row["INTPTLAT"]):
            label = re.sub(r" (CITY|TOWN|VILLAGE|CDP)$", "", clean_label(row["NAME"]))
            names[label].append(point)
    with ZipFile(zctas) as archive:
        members = archive.infolist()
        if (
            len(members) != 1
            or not members[0].filename.lower().endswith(".txt")
            or members[0].file_size > 10_000_000
        ):
            raise PipelineError("Unexpected Gazetteer archive.")
        zcta_rows = _gaz_rows(archive.read(members[0]).decode("utf-8-sig"))
    zip_points = {
        row["GEOID"]: point
        for row in zcta_rows
        if (point := global_point(row["INTPTLONG"], row["INTPTLAT"])) is not None
        and texas_envelope(point)
    }
    return dict(names), zip_points


@dataclass(frozen=True)
class ReferencePoint:
    ref: str
    ccn: str | None
    address: Address
    point: Point
    locator_type: str
    geocoded_on: str
    reported_accuracy: str


def read_references(path: Path, source_hash: str, count: int) -> list[ReferencePoint]:
    references = []
    ids = set()
    for feature in _features(path, "esriGeometryPoint", count):
        attrs = feature["attributes"]
        id_ = attrs["OBJECTID"]
        if id_ in ids:
            raise PipelineError("Duplicate DSHS reference object ID.")
        ids.add(id_)
        geometry = feature.get("geometry") or {}
        pos = global_point(geometry.get("x"), geometry.get("y"))
        address = normalize_address(
            *(
                attrs[key] or ""
                for key in ("PHY_ADDRESS_LINE_1", "PHY_CITY", "PHY_STATE", "PHY_ZIP")
            )
        )
        if address is None or pos is None or not texas_envelope(pos):
            continue
        identifier = ccn(attrs.get("CMS_CERTIFICATION_NUMBER") or "")
        references.append(
            ReferencePoint(
                ref=f"{REFERENCE_SOURCE}:{source_hash}:{id_}",
                ccn=identifier["value"] if identifier["state"] == "known" else None,
                address=address,
                point=pos,
                locator_type=attrs.get("gcd_adrs_type") or "",
                geocoded_on=attrs.get("gcd_date") or "",
                reported_accuracy=attrs.get("gcd_accuracy") or "",
            )
        )
    return references


def reference_lookup(
    references: list[ReferencePoint],
) -> dict[Address, list[ReferencePoint]]:
    by_address = defaultdict(list)
    for item in references:
        if item.locator_type == "POINTADDRESS":
            by_address[item.address].append(item)
    return dict(by_address)


@dataclass(frozen=True)
class Geography:
    state: Polygon
    counties: dict[str, Polygon]
    places: dict[str, list[Point]]
    zctas: dict[str, Point]

    def validate(
        self,
        address: Address,
        point: Point,
        county_ids: set[str],
        response_county: str | None,
    ) -> tuple[list[str], list[str]]:
        flags = []
        relation = self.state.relation(point)
        if not relation:
            flags.append("outside_texas_polygon")
        elif relation == 2:
            flags.append("on_state_boundary_review")
        county_matches = [
            key for key, polygon in self.counties.items() if polygon.relation(point)
        ]
        if len(county_matches) != 1:
            flags.append("county_polygon_missing_or_ambiguous")
        if county_ids and set(county_matches) != county_ids:
            flags.append("source_county_disagreement")
        if response_county and response_county not in county_matches:
            flags.append("response_county_disagreement")
        county_points = [
            p for key in county_matches for p in self.counties[key].representatives
        ]
        place_points = self.places.get(address.city, [])
        zip_points = [self.zctas[address.zip5]] if address.zip5 in self.zctas else []
        for area, points in (
            ("county", county_points),
            ("place", place_points),
            ("zcta", zip_points),
        ):
            if any(distance_m(point, center) <= 15 for center in points):
                flags.append(f"near_{area}_representative_point")
        return flags, county_matches
