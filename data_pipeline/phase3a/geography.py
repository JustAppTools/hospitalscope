"""Read full TIGER/Line polygons and audit representative points in native NAD83."""

import hashlib
import math
import shutil
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import shapefile
from shapely import Point, normalize, prepare, to_wkb
from shapely.errors import GEOSException
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from ..sources import PipelineError
from .identity import Geography, Level, qualified_geoid, require_components
from .inputs import archive

NAD83_WKT = 'GEOGCS["GCS_North_American_1983",DATUM["D_North_American_1983",SPHEROID["GRS_1980",6378137,298.257222101]],PRIMEM["Greenwich",0],UNIT["Degree",0.017453292519943295]]'
CRS = "EPSG:4269"


@dataclass(frozen=True, slots=True)
class Boundary:
    identity: Geography
    source: str
    name: str
    land_m2: int | None
    water_m2: int | None
    longitude: float | None
    latitude: float | None
    population20: int | None
    flags: tuple[str, ...]

    def record(self) -> dict:
        return {
            "boundary_reference": {
                "artifact": self.source,
                "geoid": self.identity.geoid,
            },
            "land_m2": self.land_m2,
            "water_m2": self.water_m2,
            "census_internal_point": (
                {
                    "longitude": self.longitude,
                    "latitude": self.latitude,
                    "crs": CRS,
                    "method": "tiger_line_internal_point",
                }
                if self.longitude is not None
                else None
            ),
            "geographic_flags": list(self.flags),
        }


def coordinates(longitude: object, latitude: object) -> tuple[float, float]:
    if type(longitude) not in {int, float, str} or type(latitude) not in {
        int,
        float,
        str,
    }:
        raise ValueError("Coordinates must be numbers or numeric source strings")
    x, y = float(longitude), float(latitude)
    if not (
        math.isfinite(x) and math.isfinite(y) and -180 <= x <= 180 and -90 <= y <= 90
    ):
        raise ValueError("Coordinates outside finite geographic ranges")
    return x, y


def geographic_flags(
    polygon: BaseGeometry,
    internal_point: Point | None,
    parent: BaseGeometry | None,
    *,
    parent_required: bool,
    test_polygon_nesting: bool,
) -> list[str]:
    if (
        polygon.geom_type not in {"Polygon", "MultiPolygon"}
        or polygon.is_empty
        or not polygon.is_valid
        or not all(math.isfinite(value) for value in polygon.bounds)
        or not (
            -180 <= polygon.bounds[0] <= polygon.bounds[2] <= 180
            and -90 <= polygon.bounds[1] <= polygon.bounds[3] <= 90
        )
    ):
        return ["invalid_polygon"]
    flags = []
    if internal_point is not None and not polygon.covers(internal_point):
        flags.append("internal_point_outside_boundary")
    if parent_required:
        if parent is None:
            flags.append("missing_or_invalid_parent_boundary")
        else:
            if internal_point is not None and not parent.covers(internal_point):
                flags.append("internal_point_outside_parent")
            if test_polygon_nesting and not parent.covers(polygon):
                flags.append("polygon_not_fully_covered_by_parent")
    return flags


def area(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def tiger_filename(vintage: int, state: str, level: Level) -> str:
    region, suffix = {
        "state": ("us", "state"),
        "county": ("us", "county"),
        "tract": (state, "tract"),
        "block_group": (state, "bg"),
        "block": (state, "tabblock20"),
    }[level]
    return f"tl_{vintage}_{region}_{suffix}.zip"


def read_boundaries(
    path: Path,
    stage: Path,
    vintage: int,
    state: str,
    level: Level,
    parents: dict[str, BaseGeometry],
    metrics: dict,
) -> Iterator[tuple[Boundary, BaseGeometry | None]]:
    if path.name != tiger_filename(vintage, state, level) or (
        level == "block" and vintage != 2020
    ):
        raise PipelineError("TIGER/Line file name and geography vintage disagree")
    stem = path.stem
    required = {f"{stem}.{ext}" for ext in ("dbf", "shp", "shx", "prj")}
    allowed = required | {
        f"{stem}.{ext}" for ext in ("cpg", "shp.iso.xml", "shp.ea.iso.xml")
    }
    suffix = "20" if level == "block" else ""
    component_names = ["STATEFP", "COUNTYFP", "TRACTCE"]
    component_names += ["BLOCKCE" if level == "block" else "BLKGRPCE"]
    component_names = component_names[
        : {"state": 1, "county": 2, "tract": 3, "block_group": 4, "block": 4}[level]
    ]
    name_field = (
        "NAME20" if level == "block" else "NAME" if level == "state" else "NAMELSAD"
    )
    seen: set[str] = set()
    geometry_keys: dict[bytes, str] = {}
    issues: dict = metrics.setdefault("issues_by_geoid", {})
    counts: Counter = metrics.setdefault("flag_counts", Counter())
    with (
        archive(path, required, allowed) as bundle,
        TemporaryDirectory(dir=stage) as work,
    ):
        if bundle.read(f"{stem}.prj").decode("ascii").strip() != NAD83_WKT:
            raise PipelineError(
                f"{path.name}: unsupported projection; expected native NAD83"
            )
        for ext in ("dbf", "shp", "shx"):
            name = f"{stem}.{ext}"
            with bundle.open(name) as source, (Path(work) / name).open("wb") as target:
                shutil.copyfileobj(source, target, length=1024 * 1024)
        with shapefile.Reader(str(Path(work) / stem), encoding="utf-8") as reader:
            fields = {item[0] for item in reader.fields}
            required_fields = {
                name_field,
                *(
                    field + suffix
                    for field in (
                        *component_names,
                        "GEOID",
                        "ALAND",
                        "AWATER",
                        "INTPTLON",
                        "INTPTLAT",
                    )
                ),
            }
            if level == "block":
                required_fields.add("POP20")
            if vintage == 2024:
                required_fields.add("GEOIDFQ")
            if not required_fields <= fields or reader.numRecords != reader.numShapes:
                raise PipelineError(
                    f"{path.name}: missing fields or shape/DBF counts disagree"
                )
            metrics["source_records"] = reader.numRecords
            for record in reader.iterRecords():
                if record["STATEFP" + suffix] != state:
                    continue
                identity = Geography(vintage, level, record["GEOID" + suffix])
                require_components(
                    identity, [record[key + suffix] for key in component_names]
                )
                if (
                    vintage == 2024
                    and qualified_geoid(record["GEOIDFQ"], vintage) != identity
                ):
                    raise PipelineError(
                        f"{path.name}: qualified GEOID disagrees with components"
                    )
                if identity.geoid in seen:
                    raise PipelineError(
                        f"{path.name}: duplicate TIGER GEOID {identity.geoid}"
                    )
                seen.add(identity.geoid)
                flags = []
                land = area(record["ALAND" + suffix])
                water = area(record["AWATER" + suffix])
                if land is None or water is None:
                    flags.append("invalid_area_attributes")
                elif land + water == 0:
                    flags.append("zero_total_area")
                try:
                    lon, lat = coordinates(
                        record["INTPTLON" + suffix], record["INTPTLAT" + suffix]
                    )
                    point = Point(lon, lat)
                except ValueError, OverflowError:
                    lon = lat = point = None
                    flags.append("invalid_internal_point")
                parent = identity.parent
                # 0 as the leading block digit identifies water-only blocks. TIGER
                # can omit block group 0 polygons, so use the corresponding tract.
                if (
                    level == "block"
                    and parent.geoid.endswith("0")
                    and parent.geoid not in parents
                ):
                    parent = parent.parent
                try:
                    geom = shape(reader.shape(record.oid).__geo_interface__)
                    flags += geographic_flags(
                        geom,
                        point,
                        parents.get(parent.geoid) if parent else None,
                        parent_required=parent is not None,
                        test_polygon_nesting=level != "block",
                    )
                    if "invalid_polygon" not in flags:
                        key = hashlib.blake2b(
                            to_wkb(normalize(geom), byte_order=1), digest_size=16
                        ).digest()
                        previous = geometry_keys.setdefault(key, identity.geoid)
                        if previous != identity.geoid:
                            flags.append("duplicate_geometry")
                            issues.setdefault(previous, {}).setdefault(
                                "same_geometry_as", []
                            ).append(identity.geoid)
                except ValueError, GEOSException:
                    geom = None
                    flags.append("invalid_polygon")
                if flags:
                    counts.update(flags)
                    issues.setdefault(identity.geoid, {})["flags"] = flags
                population = area(record["POP20"]) if level == "block" else None
                if level == "block" and population is None:
                    raise PipelineError(
                        f"{path.name}: invalid POP20 for {identity.geoid}"
                    )
                yield (
                    Boundary(
                        identity,
                        path.name,
                        record[name_field],
                        land,
                        water,
                        lon,
                        lat,
                        population,
                        tuple(flags),
                    ),
                    geom,
                )
    metrics["texas_unique_geoids"] = len(seen)
    metrics["duplicate_geoids"] = 0


def keep_parent(
    geometry: BaseGeometry | None, boundary: Boundary, parents: dict
) -> None:
    if geometry is not None and "invalid_polygon" not in boundary.flags:
        prepare(geometry)
        parents[boundary.identity.geoid] = geometry
