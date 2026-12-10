"""Read local HIFLD and OpenStreetMap evidence with explicit source boundaries."""

import json
import math
import re
import sqlite3
import struct
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from ..phase2b.geography import Geography, Point, distance_m, global_point, make_ring
from ..phase2b.model import Address, clean_label, normalize_address
from ..phase2b.reconcile import Candidate
from ..sources import PipelineError

WGS84 = 4326
OSM_TAGS = (
    "name",
    "official_name",
    "alt_name",
    "amenity",
    "healthcare",
    "healthcare:speciality",
    "building",
    "addr:housenumber",
    "addr:street",
    "addr:city",
    "addr:postcode",
    "addr:state",
    "source",
    "survey:date",
    "check_date",
)
OSM_LICENSE = "ODbL-1.0"
HIFLD_POLICY = "local_only_underlying_rights_and_recency_unverified"
_MAILBOX = re.compile(r"\b(?:P\s*O\s*)?BOX\s+[0-9]+\b")
_ROUTES = (
    (r"\b(?:FARM[- ]+TO[- ]+MARKET|FM)(?: RD| ROAD)?\s+(?=[0-9])", "FM "),
    (r"\b(?:STATE (?:HIGHWAY|HWY)|SH|TX(?: HWY)?)\s+(?=[0-9])", "TX "),
    (
        r"\b(?:U\s*S(?: HIGHWAY| HWY| ROUTE)?|UNITED STATES (?:HIGHWAY|HWY|ROUTE))\s+(?=[0-9])",
        "US ",
    ),
)


def street_key(street: str) -> str:
    for original, canonical in _ROUTES:
        street = re.sub(original, canonical, street)
    return street


def has_mailbox(address: Address) -> bool:
    return bool(_MAILBOX.search(address.street))


def equivalent(left: Address, right: Address) -> bool:
    return (left.city, left.state, left.zip5, street_key(left.street)) == (
        right.city,
        right.state,
        right.zip5,
        street_key(right.street),
    )


def _name_key(name: str) -> str:
    return " ".join(re.sub(r"[^\w ]", " ", clean_label(name)).split())


@dataclass(frozen=True)
class HifldPlace:
    source_ref: str
    address: Address | None
    names: tuple[str, ...]
    point: Point
    county: str
    source_url: str
    source_date: str
    validation_method: str
    validation_date: str
    status: str
    facility_type: str


def _gpkg_point(raw: bytes) -> Point | None:
    if len(raw) < 29 or raw[:3] != b"GP\x00" or raw[3] & 0b00110000:
        return None
    endian = "<" if raw[3] & 1 else ">"
    envelope = (raw[3] >> 1) & 7
    dimensions = {0: 0, 1: 4, 2: 6, 3: 6, 4: 8}
    if (
        envelope not in dimensions
        or struct.unpack_from(endian + "i", raw, 4)[0] != WGS84
    ):
        return None
    offset = 8 + dimensions[envelope] * 8
    if len(raw) != offset + 21 or raw[offset] not in {0, 1}:
        return None
    wkb_endian = "<" if raw[offset] else ">"
    kind, lon, lat = struct.unpack_from(wkb_endian + "Idd", raw, offset + 1)
    return global_point(lon, lat) if kind == 1 else None


def read_hifld(path: Path, digest: str, record_count: int) -> list[HifldPlace]:
    uri = path.resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True, autocommit=True)) as data:
        data.row_factory = sqlite3.Row
        geometry = [
            tuple(row)
            for row in data.execute(
                "SELECT table_name, column_name, geometry_type_name, srs_id, z, m FROM gpkg_geometry_columns"
            )
        ]
        if geometry != [("hospitals-3", "geom", "POINT", WGS84, 0, 0)]:
            raise PipelineError("Unexpected HIFLD GeoPackage geometry or CRS.")
        if (
            data.execute('SELECT COUNT(*) FROM "hospitals-3"').fetchone()[0]
            != record_count
        ):
            raise PipelineError("Unexpected HIFLD source row count.")
        rows = data.execute("""
            SELECT fid, geom, source_ID, NAME, ALT_NAME, ADDRESS, CITY, STATE, ZIP, COUNTYFIPS, LONGITUDE,
                   LATITUDE, SOURCE, SOURCEDATE, VAL_METHOD, VAL_DATE, STATUS, TYPE
            FROM "hospitals-3" WHERE STATE = 'TX' ORDER BY fid
        """).fetchall()
    report = []
    for row in rows:
        point = _gpkg_point(row["geom"])
        attribute = global_point(row["LONGITUDE"], row["LATITUDE"])
        if point is None or attribute is None or distance_m(point, attribute) > 1:
            raise PipelineError(
                "HIFLD point geometry disagrees with its coordinate fields."
            )
        names = tuple(
            name
            for name in (row["NAME"], row["ALT_NAME"])
            if name and clean_label(name) != "NOT AVAILABLE"
        )
        report.append(
            HifldPlace(
                f"hifld-next:{digest}:{row['fid']}:{row['source_ID']}",
                normalize_address(
                    row["ADDRESS"], row["CITY"], row["STATE"], row["ZIP"]
                ),
                names,
                point,
                row["COUNTYFIPS"],
                row["SOURCE"],
                row["SOURCEDATE"],
                row["VAL_METHOD"],
                row["VAL_DATE"],
                row["STATUS"],
                row["TYPE"],
            )
        )
    return report


def hifld_coverage(places: list[HifldPlace]) -> dict:
    def extent(field: str) -> list:
        dates = [
            getattr(place, field)[:10] for place in places if getattr(place, field)
        ]
        return [min(dates), max(dates)] if dates else []

    return {
        "texas_observations": len(places),
        "supported_addresses": sum(place.address is not None for place in places),
        "state_source_observations": sum(
            "texas.gov" in place.source_url or "state.tx.us" in place.source_url
            for place in places
        ),
        "validation_methods": dict(
            Counter(place.validation_method for place in places)
        ),
        "historical_reported_statuses": dict(Counter(place.status for place in places)),
        "facility_types": dict(Counter(place.facility_type for place in places)),
        "source_dates": extent("source_date"),
        "validation_dates": extent("validation_date"),
        "publication": HIFLD_POLICY,
    }


@dataclass(frozen=True)
class MappedPlace:
    source_ref: str
    tags: dict[str, str]
    geometry: dict
    edited_at: str | None

    @property
    def kind(self) -> str:
        if self.geometry["type"] == "Point":
            return "point"
        if self.tags.get("building") not in {None, "no"}:
            return "building_footprint"
        return "mapped_hospital_area"

    @property
    def polygons(self) -> list:
        return self.geometry["coordinates"] if self.kind != "point" else []

    @property
    def anchor(self) -> Point:
        if self.kind == "point":
            lon, lat = self.geometry["coordinates"]
            return lon, lat
        outer = max(
            (polygon[0] for polygon in self.polygons), key=lambda ring: len(ring)
        )
        west, south, east, north = make_ring(outer).bounds
        middle = ((west + east) / 2, (south + north) / 2)
        return middle if self.offset_m(middle) == 0 else tuple(outer[0])

    def offset_m(self, point: Point) -> float:
        if self.kind == "point":
            return distance_m(point, self.anchor)
        for polygon in self.polygons:
            rings = [make_ring(ring) for ring in polygon]
            relations = [ring.relation(point) for ring in rings]
            if any(relation == 2 for relation in relations) or (
                relations[0] == 1 and 1 not in relations[1:]
            ):
                return 0.0
        # Local tangent plane for segment distances. This is an offset from a mapped feature, not a survey error.
        x_scale = 111_195.08 * math.cos(math.radians(point[1]))
        distance = math.inf
        for polygon in self.polygons:
            for ring in polygon:
                projected = [
                    ((x - point[0]) * x_scale, (y - point[1]) * 111_195.08)
                    for x, y in ring
                ]
                for (x1, y1), (x2, y2) in zip(projected, projected[1:], strict=False):
                    dx, dy = x2 - x1, y2 - y1
                    length = dx**2 + dy**2
                    position = (
                        min(1, max(0, -(x1 * dx + y1 * dy) / length)) if length else 0
                    )
                    distance = min(
                        distance, math.hypot(x1 + dx * position, y1 + dy * position)
                    )
        return distance


def parse_osm(payload: dict) -> list[MappedPlace]:
    if payload.get("crs") != WGS84 or payload.get("license") != OSM_LICENSE:
        raise PipelineError(
            "OpenStreetMap evidence needs a WGS84 and ODbL declaration."
        )
    places, identifiers = [], set()
    for feature in payload["features"]:
        ref, tags, shape = (feature[key] for key in ("id", "tags", "geometry"))
        if (
            ref in identifiers
            or not re.fullmatch(r"[nwr][1-9][0-9]*", ref)
            or set(tags) - set(OSM_TAGS)
        ):
            raise PipelineError(
                "Malformed or duplicate OpenStreetMap feature ID or tag set."
            )
        identifiers.add(ref)
        if tags.get("amenity") != "hospital" and tags.get("healthcare") != "hospital":
            raise PipelineError("Unexpected non-hospital OpenStreetMap feature.")
        if (
            shape["type"] == "Point"
            and len(shape["coordinates"]) == 2
            and global_point(*shape["coordinates"])
        ):
            pass
        elif (
            shape["type"] == "MultiPolygon"
            and shape["coordinates"]
            and all(shape["coordinates"])
        ):
            for polygon in shape["coordinates"]:
                for ring in polygon:
                    make_ring(ring)
        else:
            raise PipelineError(
                "Unexpected OpenStreetMap geometry type or coordinate data."
            )
        places.append(MappedPlace(ref, tags, shape, feature.get("edited_at")))
    return places


def osm_name_index(places: list[MappedPlace]) -> dict[str, list[MappedPlace]]:
    index = defaultdict(list)
    for place in places:
        for name in {
            _name_key(place.tags.get(tag, ""))
            for tag in ("name", "official_name", "alt_name")
        } - {""}:
            index[name].append(place)
    return dict(index)


def nearby_named_osm(
    candidate: Candidate, index: dict[str, list[MappedPlace]], geography: Geography
) -> list[MappedPlace]:
    names = {_name_key(item.name) for item in candidate.evidence} - {""}
    places = {
        place.source_ref: place for name in names for place in index.get(name, ())
    }
    matched = []
    for place in places.values():
        tags = place.tags
        tagged_address = normalize_address(
            f"{tags.get('addr:housenumber', '')} {tags.get('addr:street', '')}",
            tags.get("addr:city", candidate.address.city),
            tags.get("addr:state", "TX"),
            tags.get("addr:postcode", candidate.address.zip5),
        )
        if tagged_address is None or not equivalent(candidate.address, tagged_address):
            continue
        flags, _counties = geography.validate(
            candidate.address, place.anchor, candidate.county_ids, None
        )
        if not flags:
            matched.append(place)
    return sorted(matched, key=lambda place: place.source_ref)


def osm_coverage(places: list[MappedPlace]) -> dict:
    areas = [place for place in places if place.kind == "mapped_hospital_area"]
    points = [place for place in places if place.kind == "point"]
    by_name = osm_name_index(areas)
    duplicates = sum(
        any(
            area.offset_m(place.anchor) == 0
            for area in by_name.get(_name_key(place.tags.get("name", "")), ())
        )
        for place in points
    )
    return {
        "features": len(places),
        "representations": dict(Counter(place.kind for place in places)),
        "named": sum(bool(place.tags.get("name")) for place in places),
        "with_street_and_number": sum(
            bool(place.tags.get("addr:street") and place.tags.get("addr:housenumber"))
            for place in places
        ),
        "classification_tagged": sum(
            bool(place.tags.get("healthcare:speciality")) for place in places
        ),
        "explicit_survey_or_check_date": sum(
            bool(place.tags.get("survey:date") or place.tags.get("check_date"))
            for place in places
        ),
        "retained_edit_timestamps": sum(bool(place.edited_at) for place in places),
        "same_name_point_inside_area": duplicates,
        "license": OSM_LICENSE,
        "attribution": "© OpenStreetMap contributors, https://www.openstreetmap.org/copyright",
    }


def write_osm_extract(pbf: Path, destination: Path, digest: str) -> None:
    try:
        import osmium
    except ImportError as error:
        raise PipelineError(
            "Install the pinned optional Osmium extraction tools."
        ) from error

    features = []
    bad_geometry = []
    factory = osmium.geom.GeoJSONFactory()
    tags = (("amenity", "hospital"), ("healthcare", "hospital"))
    processor = (
        osmium.FileProcessor(pbf)
        .with_locations("flex_mem")
        .with_areas(osmium.filter.TagFilter(*tags))
    )
    processor.with_filter(osmium.filter.TagFilter(*tags))
    for item in processor:
        match item.type_str():
            case "n":
                if not item.location.valid():
                    bad_geometry.append(f"n{item.id}")
                    continue
                identity = f"n{item.id}"
                shape = {"type": "Point", "coordinates": [item.lon, item.lat]}
            case "a":
                identity = f"{'w' if item.from_way() else 'r'}{item.orig_id()}"
                try:
                    shape = json.loads(factory.create_multipolygon(item))
                    shape["type"] = "MultiPolygon"
                except osmium.InvalidLocationError, RuntimeError:
                    bad_geometry.append(identity)
                    continue
            case _:
                continue
        timestamp = item.timestamp
        features.append(
            {
                "id": identity,
                "geometry": shape,
                "tags": {key: item.tags[key] for key in OSM_TAGS if key in item.tags},
                "edited_at": timestamp.isoformat()
                if timestamp and timestamp.year > 1970
                else None,
            }
        )
    payload = {
        "schema_version": "1.0.0",
        "crs": WGS84,
        "license": OSM_LICENSE,
        "pbf_sha256": digest,
        "excluded_invalid_geometry": sorted(bad_geometry),
        "features": sorted(features, key=lambda feature: feature["id"]),
    }
    parse_osm(payload)
    destination.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
