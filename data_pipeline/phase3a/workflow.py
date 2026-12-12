"""Build and verify a content-addressed Texas population research snapshot."""

import csv
import hashlib
import json
import os
import time
import zlib
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from ..sources import PipelineError, file_digest, safe_directory, write_json
from .acs import read_acs, state_of
from .decennial import conservation, read_decennial
from .geography import CRS, Boundary, keep_parent, read_boundaries, tiger_filename
from .identity import WIDTHS, Geography
from .uncertainty import CONFIDENCE

SCHEMA = "1.0.0"
STATUS = "local_research_candidate"
POINT_REJECT_FLAGS = {
    "invalid_area_attributes",
    "zero_total_area",
    "invalid_internal_point",
    "invalid_polygon",
    "internal_point_outside_boundary",
    "internal_point_outside_parent",
    "missing_or_invalid_parent_boundary",
    "duplicate_geometry",
}


def json_text(data: object) -> str:
    return json.dumps(
        data, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":")
    )


@contextmanager
def json_lines(path: Path):
    with path.open("w", encoding="utf-8", newline="\n") as stream:

        def write(value):
            stream.write(json_text(value) + "\n")

        yield write


def block_point(boundary: Boundary, weight: int) -> tuple[str, list | None]:
    if boundary.identity.level != "block" or boundary.identity.vintage != 2020:
        raise PipelineError("Population points require 2020 tabulation blocks")
    if type(weight) is not int or weight < 0:
        raise PipelineError(
            "Population point weight must be a nonnegative Census count"
        )
    if weight == 0:
        return "zero_population", None
    if POINT_REJECT_FLAGS.intersection(boundary.flags) or boundary.longitude is None:
        return "geographic_validation_failed", None
    if boundary.land_m2 == 0:
        return "water_only_with_population", None
    if boundary.population20 != weight:
        return "tiger_population_disagrees", None
    return "retained", [
        boundary.identity.geoid,
        boundary.longitude,
        boundary.latitude,
        weight,
    ]


def land_density(value: float | None, land_m2: int | None) -> float | None:
    return 1_000_000 * value / land_m2 if land_m2 and value is not None else None


def _envelope(
    identity: Geography, source_id: str, reference: dict, boundary: Boundary | None
) -> dict:
    if boundary is not None and identity != boundary.identity:
        raise PipelineError(
            f"Geographic join identity and vintage disagree for {identity.geoid}"
        )
    return {
        **identity.record(),
        "source_id": source_id,
        "reference_period": [reference["period_start"], reference["period_end"]],
        "publication": STATUS,
        **(
            boundary.record()
            if boundary
            else {
                "boundary_reference": None,
                "land_m2": None,
                "water_m2": None,
                "census_internal_point": None,
                "geographic_flags": ["missing_boundary"],
            }
        ),
    }


def population_row(
    identity: Geography,
    source_id: str,
    reference: dict,
    observation,
    boundary: Boundary | None,
) -> dict:
    result = _envelope(identity, source_id, reference, boundary)
    land = result["land_m2"]
    if source_id == "pl2020":
        return result | {
            "name": observation.name,
            "resident_population": observation.total,
            "group_quarters_population": observation.group_quarters,
            "source_logical_record": observation.logical_record,
            "population_density_per_land_km2": land_density(observation.total, land),
        }
    published_population, margin = observation["estimates"]["population"]["value"]
    return (
        result
        | observation
        | {
            "confidence_level": CONFIDENCE,
            "population_density_per_land_km2": {
                "estimate": land_density(published_population, land)
                if state_of(published_population) == "known"
                else None,
                "moe": land_density(margin, land)
                if state_of(margin) == "known"
                else None,
                "population_estimate_state": state_of(published_population),
                "population_moe_state": state_of(margin),
            },
        }
    )


def link_source(
    raw: Path,
    work: Path,
    source_id: str,
    reference: dict,
    state: str,
    observations: dict,
    points,
    point_issues,
) -> tuple[dict, dict]:
    vintage = reference["geography_vintage"]
    parents = {}
    boundary_areas = {}
    child_areas: dict[str, Counter] = {}
    tract_block_areas: dict[str, Counter] = {}
    records_by_level = {}
    points_summary: Counter = Counter()
    point_weights: Counter = Counter()
    for level, records in observations.items():
        boundary_file = tiger_filename(vintage, state, level)
        stats: dict = {
            "population_rows": len(records),
            "population_duplicate_geoids": 0,
            "boundaries_without_population": [],
            "indicators_without_population": [],
            "tiger_population_disagreement": {},
        }
        joined = 0
        found: set[str] = set()
        path = work / "normalized" / f"{source_id}-{level}.jsonl"
        with json_lines(path) as write:
            for boundary, geom in read_boundaries(
                raw / boundary_file, work, vintage, state, level, parents, stats
            ):
                identity = boundary.identity
                geoid = identity.geoid
                parent = identity.parent
                if level != "block":
                    keep_parent(geom, boundary, parents)
                    boundary_areas[geoid] = [boundary.land_m2, boundary.water_m2]
                if (
                    parent
                    and boundary.land_m2 is not None
                    and boundary.water_m2 is not None
                ):
                    areas = {"land": boundary.land_m2, "water": boundary.water_m2}
                    child_areas.setdefault(parent.geoid, Counter()).update(areas)
                    if level == "block":
                        tract_block_areas.setdefault(
                            geoid[: WIDTHS["tract"]], Counter()
                        ).update(areas)
                if geoid not in records:
                    stats["boundaries_without_population"].append(geoid)
                    continue
                found.add(geoid)
                joined += 1
                observation = records[geoid]
                if (
                    source_id == "acs2024"
                    and state_of(observation["estimates"]["population"]["value"][0])
                    != "known"
                ):
                    stats["indicators_without_population"].append(geoid)
                write(
                    population_row(
                        identity, source_id, reference, observation, boundary
                    )
                )
                if level == "block":
                    if boundary.population20 != observation.total:
                        stats["tiger_population_disagreement"][geoid] = {
                            "P1": observation.total,
                            "POP20": boundary.population20,
                        }
                    status, row = block_point(boundary, observation.total)
                    points_summary[status] += 1
                    point_weights[status] += observation.total
                    if row:
                        points.writerow([*row, observation.group_quarters])
                    elif status != "zero_population":
                        point_issues.writerow([geoid, status, observation.total])
            missing = sorted(records.keys() - found)
            for geoid in missing:
                write(
                    population_row(
                        Geography(vintage, level, geoid),
                        source_id,
                        reference,
                        records[geoid],
                        None,
                    )
                )
                if level == "block":
                    points_summary["missing_boundary"] += 1
                    point_weights["missing_boundary"] += records[geoid].total
                    point_issues.writerow(
                        [geoid, "missing_boundary", records[geoid].total]
                    )
        stats["joined_rows"] = joined
        stats["population_without_boundaries"] = missing
        stats["boundaries_without_population"].sort()
        stats["indicators_without_population"].sort()
        records_by_level[level] = stats
    area_report = {}
    for level in observations:
        if level != "block":
            area_report[level] = _compare_areas(
                boundary_areas, child_areas, WIDTHS[level]
            )
    if tract_block_areas:
        area_report["tract_vs_blocks"] = _compare_areas(
            boundary_areas, tract_block_areas, WIDTHS["tract"]
        )
    return {"levels": records_by_level, "parent_child_area": area_report}, {
        "counts": points_summary,
        "population_weights": point_weights,
    }


def _compare_areas(parent_areas: dict, child_areas: dict, width: int) -> dict:
    assessed = mismatches = max_land = max_water = 0
    for geoid, (land, water) in parent_areas.items():
        if (
            len(geoid) != width
            or geoid not in child_areas
            or land is None
            or water is None
        ):
            continue
        assessed += 1
        child = child_areas[geoid]
        land_gap, water_gap = abs(child["land"] - land), abs(child["water"] - water)
        mismatches += int(bool(land_gap or water_gap))
        max_land, max_water = max(max_land, land_gap), max(max_water, water_gap)
    return {
        "parents_with_child_area_comparison": assessed,
        "parents_with_any_area_difference": mismatches,
        "max_absolute_land_difference_m2": max_land,
        "max_absolute_water_difference_m2": max_water,
    }


def exclude_earlier_duplicates(folder: Path, joins: dict, weights: dict) -> None:
    # A later polygon can duplicate a point candidate already written in source order.
    issues = joins["levels"]["block"]["issues_by_geoid"]
    earlier = {
        geoid for geoid, finding in issues.items() if "same_geometry_as" in finding
    }
    if not earlier:
        return
    points_path = folder / "block-points.csv"
    clean_path = folder / "checked-block-points.csv"
    with (
        points_path.open(newline="", encoding="utf-8") as points,
        clean_path.open("w", newline="", encoding="utf-8") as clean,
        (folder / "excluded-positive-block-points.csv").open(
            "a", newline="", encoding="utf-8"
        ) as exclusions,
    ):
        writer = csv.writer(clean, lineterminator="\n")
        rejected = csv.writer(exclusions, lineterminator="\n")
        for row in csv.reader(points):
            if row[0] not in earlier:
                writer.writerow(row)
                continue
            reason = "geographic_validation_failed"
            weight = int(row[3])
            weights["counts"]["retained"] -= 1
            weights["counts"][reason] += 1
            weights["population_weights"]["retained"] -= weight
            weights["population_weights"][reason] += weight
            rejected.writerow([row[0], "duplicate_geometry", weight])
    clean_path.replace(points_path)


def _sizes(path: Path) -> dict:
    compressor = zlib.compressobj(level=6, wbits=31)
    digest = hashlib.sha256()
    compressed = 0
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            compressed += len(compressor.compress(chunk))
    return {
        "bytes": path.stat().st_size,
        "gzip_bytes": compressed + len(compressor.flush()),
        "sha256": digest.hexdigest(),
    }


def _quality_markdown(report: dict) -> str:
    lines = [
        "# Texas population validation",
        "",
        f"Candidate status **{STATUS}**. The snapshot is local to the ignored workspace.",
        "",
        "| Source | Level | Population rows | Unique boundaries | Joined | No boundary | No population row |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for source, join in report["joins"].items():
        for level, stats in join["levels"].items():
            lines.append(
                f"| {source} | {level} | {stats['population_rows']:,} | {stats['texas_unique_geoids']:,} | "
                f"{stats['joined_rows']:,} | {len(stats['population_without_boundaries']):,} | "
                f"{len(stats['boundaries_without_population']):,} |"
            )
    lines += [
        "",
        f"- P1 block sum {report['decennial']['block_total']:,}. Independent 2020 resident total "
        f"{report['decennial']['independent_state_total']:,}.",
        f"- ACS statewide B01003 {report['acs_statewide_population']['value'][0]:,} (period estimate).",
        "",
        "## Block representative points",
        "",
    ]
    for status, count in sorted(report["block_points"]["counts"].items()):
        weight = report["block_points"]["population_weights"][status]
        lines.append(f"- {status} covers {count:,} blocks and {weight:,} residents.")
    lines += [
        "",
        "The JSON report lists area and containment findings, independent count comparisons, "
        "source/level missingness, and published uncertainty annotations. Full boundaries remain in the pinned archives.",
        "",
        "## Generated files",
        "",
        "| File | Bytes | Gzip bytes |",
        "| --- | ---: | ---: |",
    ]
    for name, size in report["files"].items():
        lines.append(f"| {name} | {size['bytes']:,} | {size['gzip_bytes']:,} |")
    return "\n".join(lines) + "\n"


def acs_level_totals(observations: dict) -> dict:
    summaries = {}
    for level, units in observations.items():
        estimates = [
            unit["estimates"]["population"]["value"][0] for unit in units.values()
        ]
        numeric = [value for value in estimates if state_of(value) == "known"]
        summaries[level] = {
            "geographies": len(estimates),
            "known_population_estimates": len(numeric),
            "sum_of_known_period_estimates": sum(numeric),
        }
    return summaries


def county_candidate(path: Path, observations: dict, reference: dict) -> None:
    """Pack a local size prototype for a tabular county release."""
    county = observations["county"]
    indicators = sorted(next(iter(county.values()))["estimates"])
    cell_fields = ("value", "denominator", "percentage", "percentage_moe_method")
    rows = []
    for geoid, item in sorted(county.items()):
        estimates = item["estimates"]
        cells = [
            [estimates[key].get(field) for field in cell_fields] for key in indicators
        ]
        rows.append([geoid, item["name"], *cells])
    document = {
        "schema_version": SCHEMA,
        "publication": STATUS,
        "source": "acs2024",
        "period": [reference["period_start"], reference["period_end"]],
        "vintage": reference["geography_vintage"],
        "confidence_level": CONFIDENCE,
        "columns": ["geoid", "name", *indicators],
        "indicator_cell": cell_fields,
        "records": rows,
    }
    path.write_text(json_text(document) + "\n", encoding="utf-8", newline="\n")


def _peak_mib() -> float:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class ProcessMemory(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("faults", wintypes.DWORD),
                ("peak_working_set", ctypes.c_size_t),
                ("remaining", ctypes.c_size_t * 7),
            ]

        memory = ProcessMemory()
        memory.cb = ctypes.sizeof(memory)
        get_memory = ctypes.windll.psapi.GetProcessMemoryInfo
        current = ctypes.windll.kernel32.GetCurrentProcess
        current.restype = wintypes.HANDLE
        if not get_memory(wintypes.HANDLE(current()), ctypes.byref(memory), memory.cb):
            raise OSError("Cannot measure peak process working set")
        return memory.peak_working_set / 1024**2
    import resource
    import sys

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024**2 if sys.platform == "darwin" else 1024)


def build_snapshot(workspace: Path, raw: Path, lock: dict) -> str:
    start = time.perf_counter()
    snapshots = safe_directory(workspace, "snapshots")
    with TemporaryDirectory(dir=workspace) as staging:
        work = Path(staging) / "snapshot"
        work.mkdir()
        for folder in ("normalized", "published_acs", "geography", "format_trials"):
            (work / folder).mkdir()
        state = lock["state_fips"]
        sources = lock["sources"]
        dec_source = sources["pl2020"]
        dec, segment_rows = read_decennial(
            raw / dec_source["files"][0]["filename"],
            vintage=dec_source["geography_vintage"],
            state_fips=state,
            abbreviation=lock["state_abbreviation"],
        )
        replay = conservation(dec, lock["independent_decennial"])
        dec_seconds = time.perf_counter() - start
        acs_source = sources["acs2024"]
        acs, acs_quality, definitions = read_acs(
            raw,
            acs_source["geography_vintage"],
            state,
            lambda table: json_lines(work / "published_acs" / f"{table}.jsonl"),
        )
        county_candidate(
            work / "format_trials" / "acs-county-profiles.json", acs, acs_source
        )
        acs_seconds = time.perf_counter() - start - dec_seconds
        with (
            (work / "geography" / "block-points.csv").open(
                "w", newline="", encoding="utf-8"
            ) as point_file,
            (work / "geography" / "excluded-positive-block-points.csv").open(
                "w", newline="", encoding="utf-8"
            ) as issue_file,
        ):
            points = csv.writer(point_file, lineterminator="\n")
            points.writerow(["geoid", "longitude", "latitude", "P1_001N", "P5_001N"])
            point_issues = csv.writer(issue_file, lineterminator="\n")
            point_issues.writerow(["geoid", "reason", "P1_001N"])
            joins, weights = link_source(
                raw, work, "pl2020", dec_source, state, dec, points, point_issues
            )
        exclude_earlier_duplicates(work / "geography", joins, weights)
        acs_joins, _ = link_source(
            raw, work, "acs2024", acs_source, state, acs, None, None
        )
        geo_seconds = time.perf_counter() - start - dec_seconds - acs_seconds
        write_json(
            work / "schema.json",
            {
                "version": SCHEMA,
                "state_fips": state,
                "status": STATUS,
                "sources": sources,
                "acs_confidence_level": CONFIDENCE,
                "acs": definitions,
                "decennial_variables": {
                    "P1_001N": "Total population",
                    "P5_001N": "Group quarters population",
                },
                "population_point_method": {
                    "crs": CRS,
                    "method": "census_block_internal_point",
                    "weight": "P1_001N",
                },
            },
        )
        files = {
            path.relative_to(work).as_posix(): _sizes(path)
            for path in sorted(work.rglob("*"))
            if path.is_file()
        }
        report = {
            "schema_version": SCHEMA,
            "status": STATUS,
            "source_releases": sources,
            "decennial": replay
            | {
                "texas_legacy_rows_all_summary_levels": segment_rows,
                "state_group_quarters_population": dec["state"][state].group_quarters,
            },
            "acs": acs_quality,
            "acs_statewide_population": acs["state"][state]["estimates"]["population"],
            "acs_population_by_level": acs_level_totals(acs),
            "joins": {"pl2020": joins, "acs2024": acs_joins},
            "block_points": weights,
            "files": files,
            "limitations": [
                "P.L. 94-171 uses disclosure avoidance; ACS is a period estimate with sampling and nonsampling error.",
                "TIGER internal points are representative locations; they do not locate any household.",
                "Parent point containment and area comparisons are not formal proofs of planar topology.",
                "Local research only. No data are approved for the browser or hospital accessibility modeling.",
            ],
        }
        write_json(work / "quality.json", report)
        (work / "quality.md").write_text(
            _quality_markdown(report), encoding="utf-8", newline="\n"
        )
        digests = {
            path.relative_to(work).as_posix(): file_digest(path)
            for path in sorted(work.rglob("*"))
            if path.is_file()
        }
        snapshot = hashlib.sha256(json_text(digests).encode()).hexdigest()
        write_json(work / "manifest.json", {"sha256": snapshot, "files": digests})
        target = snapshots / f"snapshot-{snapshot}"
        if target.exists():
            verify_snapshot(target)
        else:
            try:
                work.rename(target)
            except OSError:
                if not target.exists():
                    raise
                verify_snapshot(target)
        elapsed = time.perf_counter() - start
        metrics = {
            "snapshot_sha256": snapshot,
            "seconds": round(elapsed, 3),
            "decennial_seconds": round(dec_seconds, 3),
            "acs_seconds": round(acs_seconds, 3),
            "geographic_join_seconds": round(geo_seconds, 3),
            "peak_process_mib": round(_peak_mib(), 1),
        }
        performance = safe_directory(workspace, "performance")
        with TemporaryDirectory(dir=performance) as temporary:
            path = Path(temporary) / "latest.json"
            write_json(path, metrics)
            path.replace(performance / "latest.json")
        with (performance / "latest.md").open(
            "w", encoding="utf-8", newline="\n"
        ) as stream:
            stream.write("# Texas population processing measurements\n\n")
            for key, value in metrics.items():
                stream.write(f"- {key} {value}\n")
        return snapshot


def verify_snapshot(path: Path) -> None:
    if not path.is_dir() or path.is_symlink():
        raise PipelineError("Missing or unsafe population snapshot")
    entries = list(path.rglob("*"))
    if any(item.is_symlink() for item in entries):
        raise PipelineError("Population snapshot contains a symbolic link")
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    files = {
        item.relative_to(path).as_posix(): item
        for item in entries
        if item.is_file() and item != path / "manifest.json"
    }
    if files.keys() != manifest["files"].keys():
        raise PipelineError("Population snapshot paths differ from manifest")
    digests = {name: file_digest(item) for name, item in files.items()}
    sha256 = hashlib.sha256(json_text(digests).encode()).hexdigest()
    if (
        digests != manifest["files"]
        or sha256 != manifest["sha256"]
        or path.name != f"snapshot-{sha256}"
    ):
        raise PipelineError("Population snapshot content differs from manifest")
