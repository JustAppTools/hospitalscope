"""Extract local, prespecified Census population weights without changing the baseline."""

import csv
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from ..phase3a.inputs import WORKSPACE as CENSUS_WORKSPACE
from ..phase3a.workflow import verify_snapshot
from ..sources import PipelineError
from .hrsa import PROTOCOL
from .proximity import Point, PopulationPoint

BASELINE = "322a5c8bfd7cb84851f82d47624a264be542bb432960dc067f0fb1750bfcd779"


@dataclass(frozen=True)
class Exclusion:
    geoid: str
    reason: str
    weight: int


@dataclass
class StudyPopulation:
    points: list[PopulationPoint]
    exclusions: list[Exclusion]
    counties: dict

    def totals(self) -> dict:
        return {
            "snapshot": BASELINE,
            "reference_date": "2020-04-01",
            "coordinate_operation": "EPSG:4269 to EPSG:4326 via EPSG:1188",
            "coordinate_operation_accuracy_m": 4,
            "counties": self.counties,
            "enumerated": sum(row["enumerated"] for row in self.counties.values()),
            "points": len(self.points),
            "excluded_blocks": len(self.exclusions),
            "represented": sum(point.weight for point in self.points),
            "excluded": sum(row.weight for row in self.exclusions),
            "represented_group_quarters": sum(
                point.group_quarters for point in self.points
            ),
        }


def read_csv(path: Path, expected: tuple[str, ...]):
    with path.open(encoding="utf-8", newline="") as source:
        rows = csv.DictReader(source)
        if tuple(rows.fieldnames or ()) != expected:
            raise PipelineError(f"Unexpected population columns in {path.name}")
        yield from rows


def load_region(snapshot: Path, county_ids: set[str]) -> StudyPopulation:
    counts = Counter()
    group_quarters = Counter()
    excluded_counts = Counter()
    seen = set()
    points, exclusions = [], []
    for filename, fields in (
        ("block-points.csv", ("geoid", "longitude", "latitude", "P1_001N", "P5_001N")),
        ("excluded-positive-block-points.csv", ("geoid", "reason", "P1_001N")),
    ):
        for row in read_csv(snapshot / "geography" / filename, fields):
            geoid = row["geoid"]
            if geoid[:5] not in county_ids:
                continue
            if not re.fullmatch(r"[0-9]{15}", geoid) or geoid in seen:
                raise PipelineError(f"Invalid or repeated study block {geoid}")
            seen.add(geoid)
            weight = int(row["P1_001N"])
            if weight <= 0:
                raise PipelineError(
                    "Study point or exclusion requires positive population"
                )
            if "reason" in row:
                if not row["reason"]:
                    raise PipelineError("Population exclusion has no documented reason")
                exclusions.append(Exclusion(geoid, row["reason"], weight))
                excluded_counts[geoid[:5]] += weight
            else:
                point = PopulationPoint(
                    geoid,
                    Point(float(row["longitude"]), float(row["latitude"])),
                    weight,
                    int(row["P5_001N"]),
                )
                points.append(point)
                counts[geoid[:5]] += point.weight
                group_quarters[geoid[:5]] += point.group_quarters
    counties = {}
    with (snapshot / "normalized/pl2020-county.jsonl").open(encoding="utf-8") as source:
        for line in source:
            record = json.loads(line)
            geoid = record["geoid"]
            if geoid not in county_ids:
                continue
            if (
                geoid in counties
                or record["reference_period"] != ["2020-04-01"] * 2
                or record["resident_population"]
                != counts[geoid] + excluded_counts[geoid]
                or not 0
                <= record["group_quarters_population"] - group_quarters[geoid]
                <= excluded_counts[geoid]
            ):
                raise PipelineError(
                    f"Study population reconciliation failed for {geoid}"
                )
            counties[geoid] = {
                "name": record["name"],
                "enumerated": record["resident_population"],
                "represented": counts[geoid],
                "excluded": excluded_counts[geoid],
                "enumerated_group_quarters": record["group_quarters_population"],
                "represented_group_quarters": group_quarters[geoid],
            }
    if set(counties) != county_ids:
        raise PipelineError("Missing required study county")
    return StudyPopulation(sorted(points, key=lambda p: p.geoid), exclusions, counties)


def study_population() -> StudyPopulation:
    folder = CENSUS_WORKSPACE / "snapshots" / f"snapshot-{BASELINE}"
    verify_snapshot(folder)
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    # EPSG:1188 has zero transformation parameters at published accuracy. Preserve
    # the original longitude/latitude numeric values and record the operation.
    return load_region(folder, set(protocol["study_counties"]))
