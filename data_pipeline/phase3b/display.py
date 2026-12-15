"""Produce topology-checked display boundaries from the pinned TIGER coverage."""

import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import shapefile
import shapely
from shapely.geometry import mapping, shape

from ..phase3a.geography import NAD83_WKT
from ..phase3a.identity import Geography, qualified_geoid
from ..phase3a.inputs import archive
from ..sources import PipelineError

# Degrees in native NAD83. EPSG:1188 applies zero geocentric translations
# within its published accuracy for the contiguous US display use.
RULES = {
    "county": {"tolerance": 0.015, "max_area_change": 0.03, "max_displacement": 0.065},
    "tract": {"tolerance": 0.001, "max_area_change": 0.15, "max_displacement": 0.012},
}
GRID = 0.000001


def load_polygons(path: Path, level: str) -> dict:
    stem = path.stem
    components = {f"{stem}.{ext}" for ext in ("dbf", "shp", "shx", "prj")}
    optional = {f"{stem}.{ext}" for ext in ("cpg", "shp.iso.xml", "shp.ea.iso.xml")}
    records = {}
    with (
        archive(path, components, components | optional) as bundle,
        TemporaryDirectory() as temp,
    ):
        if bundle.read(f"{stem}.prj").decode("ascii").strip() != NAD83_WKT:
            raise PipelineError("Unexpected TIGER display boundary CRS")
        for ext in ("dbf", "shp", "shx"):
            filename = f"{stem}.{ext}"
            with (
                bundle.open(filename) as stream,
                (Path(temp) / filename).open("wb") as out,
            ):
                shutil.copyfileobj(stream, out)
        with shapefile.Reader(str(Path(temp) / stem), encoding="utf-8") as reader:
            if reader.numRecords != reader.numShapes:
                raise PipelineError("TIGER shape counts disagree")
            for row in reader.iterRecords():
                if row["STATEFP"] != "48":
                    continue
                geoid = row["GEOID"]
                if geoid in records or qualified_geoid(
                    row["GEOIDFQ"], 2024
                ) != Geography(2024, level, geoid):
                    raise PipelineError(f"Invalid or duplicate display GEOID {geoid}")
                records[geoid] = shape(reader.shape(row.oid).__geo_interface__)
    return records


def simplify(
    polygons: dict, level: str, bounds=(-107, 25, -93, 37)
) -> tuple[dict, dict]:
    ids = sorted(polygons)
    original = [polygons[geoid] for geoid in ids]
    if not original or any(
        g.geom_type not in {"Polygon", "MultiPolygon"} or g.is_empty or not g.is_valid
        for g in original
    ):
        raise PipelineError(f"Invalid input polygons for {level}")
    if not shapely.coverage_is_valid(original):
        raise PipelineError(f"Invalid shared edges in authoritative {level} coverage")

    rule = RULES[level]
    simplified = shapely.coverage_simplify(original, rule["tolerance"])
    # Pointwise rounding applies the same grid to each end of every shared arc.
    simplified = shapely.set_precision(simplified, GRID, mode="pointwise")
    if not shapely.coverage_is_valid(simplified):
        raise PipelineError(f"Simplified {level} shared edges failed validation")
    features = {}
    max_area = max_shift = 0.0
    for geoid, raw, output in zip(ids, original, simplified, strict=True):
        if (
            output.is_empty
            or not output.is_valid
            or shapely.get_num_geometries(raw) != shapely.get_num_geometries(output)
        ):
            raise PipelineError(
                f"Display geometry changed polygon parts or became invalid for {geoid}"
            )
        west, south, east, north = output.bounds
        w, s, e, n = bounds
        if not (w <= west <= east <= e and s <= south <= north <= n):
            raise PipelineError(f"Display geometry outside approved bounds for {geoid}")
        area = abs(output.area / raw.area - 1)
        shift = float(shapely.hausdorff_distance(raw, output))
        if area > rule["max_area_change"] or shift > rule["max_displacement"]:
            raise PipelineError(
                f"Display error exceeds {level} limits for {geoid}: area {area:.4f}, distance {shift:.5f}"
            )
        max_area, max_shift = max(max_area, area), max(max_shift, shift)
        geometry = mapping(output)
        features[geoid] = {
            "type": "Feature",
            "properties": {"geoid": geoid},
            "geometry": geometry,
        }
    return features, {
        **rule,
        "precision_grid": GRID,
        "features": len(ids),
        "valid_coverage": True,
        "source_vertices": int(sum(shapely.get_num_coordinates(original))),
        "display_vertices": int(sum(shapely.get_num_coordinates(simplified))),
        "observed_max_area_change": round(max_area, 8),
        "observed_max_displacement": round(max_shift, 8),
    }


def collection(features):
    return {"type": "FeatureCollection", "features": list(features)}
