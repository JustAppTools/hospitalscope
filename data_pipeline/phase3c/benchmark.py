"""Benchmark only fictional population and hospital locations."""

import argparse
import json
import math
import random
from dataclasses import asdict
from time import perf_counter

from ..phase3a.workflow import _peak_mib
from .hrsa import canonical, digest
from .proximity import (
    EARTH_RADIUS_KM,
    Campus,
    Coverage,
    Point,
    PopulationPoint,
    assign,
    summarize,
)
from .sensitivity import changes, coarsen, removal

THRESHOLDS = (10, 25, 50)
SERVICE = "acute_inpatient"


def synthetic_network(n: int) -> tuple[list[PopulationPoint], list[Campus]]:
    rng = random.Random(20261211)
    sites = [
        Campus(
            f"synthetic-{index:02d}",
            Point(rng.uniform(-100, -97), rng.uniform(33, 35.6)),
            0,
            frozenset({SERVICE}),
        )
        for index in range(24)
    ]
    points = []
    counties = max(2, math.ceil(n / 9000))
    grid = math.ceil(math.sqrt(counties))
    for index in range(n):
        block, group = divmod(index, counties * 32)
        county, group = divmod(group, 32)
        tract, block_group = divmod(group, 4)
        x, y = divmod(county, grid)
        longitude = -99.35 + 1.4 * y / grid + 0.06 * (tract % 4)
        latitude = 33.35 + 1.4 * x / grid + 0.1 * (tract // 4)
        geoid = f"99{county + 1:03d}{tract + 1:06d}{block_group + 1}{block:03d}"
        points.append(
            PopulationPoint(
                geoid,
                Point(longitude + rng.uniform(0, 0.06), latitude + rng.uniform(0, 0.1)),
                rng.randint(1, 125),
            )
        )
    return points, sites


def reference(first: Point, second: Point) -> float:
    """Independent scalar spherical calculation via unit-vector cross/dot."""

    def unit(point):
        lon, lat = math.radians(point.lon), math.radians(point.lat)
        return (
            math.cos(lat) * math.cos(lon),
            math.cos(lat) * math.sin(lon),
            math.sin(lat),
        )

    a, b, c = unit(first)
    x, y, z = unit(second)
    return EARTH_RADIUS_KM * math.atan2(
        math.hypot(b * z - c * y, c * x - a * z, a * y - b * x), a * x + b * y + c * z
    )


def benchmark(size: int) -> dict:
    points, campuses = synthetic_network(size)
    coverage = Coverage(True, exhaustive=True)
    started = perf_counter()
    rows = assign(points, campuses, SERVICE, coverage)
    summary = summarize(rows, 17, THRESHOLDS)
    elapsed = perf_counter() - started
    sample = points[:: max(1, size // 300)]
    assigned = {row.geoid: row for row in rows}
    differences = []
    mismatches = 0
    for point in sample:
        distance, name = min(
            (reference(point.point, campus.point), campus.campus_id)
            for campus in campuses
        )
        differences.append(abs(distance - assigned[point.geoid].distance_km))
        mismatches += name != assigned[point.geoid].campus_id
    summary_bytes = canonical(summary)
    report = {
        "fictional": True,
        "population_points": size,
        "facilities": len(campuses),
        "reference_points": len(sample),
        "reference_facility_id_mismatches": mismatches,
        "max_reference_difference_km": max(differences),
        "wall_seconds_assignment_and_summary": round(elapsed, 3),
        "summary_bytes": len(summary_bytes),
        "summary_sha256": digest(summary_bytes),
        "assignment_jsonl_bytes": sum(len(canonical(asdict(row))) + 1 for row in rows),
        "peak_process_mib": round(_peak_mib(), 1),
    }
    if size <= 10000:
        coarse = {}
        for level in ("block_group", "tract", "county"):
            representation = coarsen(points, level)
            alternative = summarize(
                assign(representation, campuses, SERVICE, coverage), 17, THRESHOLDS
            )
            coarse[level] = {
                "points": len(representation),
                **changes(summary, alternative),
            }
        shifted = [
            PopulationPoint(
                row.geoid, Point(row.point.lon + 0.01, row.point.lat), row.weight
            )
            for row in points
        ]
        shifted_summary = summarize(
            assign(shifted, campuses, SERVICE, coverage), 17, THRESHOLDS
        )
        approximate = [
            Campus(campus.campus_id, campus.point, 0.25, campus.services)
            for campus in campuses
        ]
        bounded = summarize(
            assign(points, approximate, SERVICE, coverage), 17, THRESHOLDS
        )
        removed = max(
            summary["campus_assigned_weights"],
            key=summary["campus_assigned_weights"].get,
        )
        remaining = [site for site in campuses if site.campus_id != removed]
        scenario = assign(points, remaining, SERVICE, coverage)
        after = summarize(scenario, 17, THRESHOLDS)
        bounded_area = Coverage(True, {p.geoid: 25 for p in points})
        partial_before = assign(points, campuses, SERVICE, bounded_area)
        partial_after = assign(points, remaining, SERVICE, bounded_area)
        report["sensitivity"] = {
            "baseline": summary,
            "population_centers": coarse,
            "representative_point_shift_0_01_degrees_east": changes(
                summary, shifted_summary
            ),
            "campus_radius_250_m": bounded,
            "hypothetical_removal": {
                "campus": removed,
                "effects": removal(rows, scenario, removed),
                "metrics": changes(summary, after),
                "thresholds": after["thresholds"],
                "recheck_with_hypothetical_25km_outside_bound": removal(
                    partial_before, partial_after, removed
                ),
            },
        }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("size", type=int, choices=(2500, 449044))
    args = parser.parse_args()
    print(json.dumps(benchmark(args.size), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
