"""Project an approved Phase 3A snapshot into the static Census release."""

import argparse
import gzip
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from ..phase3a.indicators import INDICATORS
from ..phase3a.inputs import ROOT, WORKSPACE, ensure_cache, load_lock
from ..phase3a.uncertainty import ANNOTATIONS
from ..phase3a.workflow import json_text, verify_snapshot
from ..sources import PipelineError
from .display import collection, load_polygons, simplify

SNAPSHOT = "322a5c8bfd7cb84851f82d47624a264be542bb432960dc067f0fb1750bfcd779"
VERSION = "1.0.0"
PUBLIC = ROOT / "public" / "population"
PIN = ROOT / "src" / "population" / "release-pin.json"
ATTRIBUTION = "Source: U.S. Census Bureau, 2020 Census P.L. 94-171, 2020–2024 ACS 5-year Detailed Tables, and 2024 TIGER/Line."
METHOD = "https://github.com/JustAppTools/hospitalscope/blob/main/docs/COMMUNITY_POPULATION_EXPLORER.md"
SOURCE_IDS = ("pl2020", "acs2024", "tiger2020", "tiger2024")
COUNTS = {"state": 1, "county": 254, "tract": 6896}
GEOID_PATTERNS = {
    "state": r"48",
    "county": r"48[0-9]{3}",
    "tract": r"48[0-9]{9}",
}
PROFILE_FIELDS = {
    "block_code",
    "block_group_code",
    "boundary_reference",
    "census_internal_point",
    "county_fips",
    "geographic_flags",
    "geoid",
    "id",
    "land_m2",
    "level",
    "name",
    "parent_id",
    "population_density_per_land_km2",
    "publication",
    "reference_period",
    "source_id",
    "state_fips",
    "summary_level",
    "tract_code",
    "vintage",
    "water_m2",
}
ACS_FIELDS = PROFILE_FIELDS | {"confidence_level", "estimates"}
DECENNIAL_FIELDS = PROFILE_FIELDS | {
    "group_quarters_population",
    "resident_population",
    "source_logical_record",
}
STATES = {state for state, _ in ANNOTATIONS.values()} | {
    "missing",
    "missing_table_row",
    "unavailable_geography",
    "incomplete_components",
    "invalid_denominator_or_subset",
}
METHODS = {"approximate_subset", "approximate_ratio_fallback", "unavailable"}
LABELS = dict(
    zip(
        (item.key for item in INDICATORS),
        (
            "Total population",
            "Age under 18",
            "Age 18–64",
            "Age 65 and older",
            "Median household income",
            "Below poverty",
            "High school diploma or higher",
            "Civilian employed",
            "Civilian unemployed",
            "Uninsured",
            "Uninsured under age 19",
            "Any disability",
            "Disability at age 65 and older",
            "Households with no vehicle",
            "Householder living alone",
            "Hispanic or Latino, any race",
            "Non-Hispanic White alone",
            "Non-Hispanic Black alone",
            "Non-Hispanic American Indian or Alaska Native alone",
            "Non-Hispanic Asian alone",
            "Non-Hispanic Native Hawaiian or Pacific Islander alone",
            "Non-Hispanic other race alone",
            "Non-Hispanic two or more races",
            "English-only households",
            "Limited English-speaking households",
        ),
        strict=True,
    )
)


def encoded(document: object) -> bytes:
    return (json_text(document) + "\n").encode()


def indicator_catalog() -> list[dict]:
    return [
        item.definition()
        | {
            "artifact": f"acsdt5y2024-{item.table.lower()}.dat",
            "label": LABELS[item.key],
            "denominator_universe": {
                "civilian_employed": "Civilian labor force",
                "civilian_unemployed": "Civilian labor force",
                "uninsured_under_19": "Civilian noninstitutionalized population under age 19",
                "disability_age_65_plus": "Civilian noninstitutionalized population age 65 and older",
            }.get(item.key, item.universe),
        }
        for item in INDICATORS
    ]


def _number(value: object, *, signed=False) -> bool:
    return (
        type(value) in {int, float} and math.isfinite(value) and (signed or value >= 0)
    )


def _cell(cell: object, *, signed=False, maximum=None) -> bool:
    if _number(cell, signed=signed):
        return maximum is None or cell <= maximum
    if not isinstance(cell, list) or len(cell) != 4:
        return False
    state, value, annotation, token = cell
    if not isinstance(state, str) or state not in STATES:
        return False
    if isinstance(token, str) and token in ANNOTATIONS:
        return value is None and (state, annotation) == ANNOTATIONS[token]
    if token is None:
        return (
            value is None
            and annotation is None
            and state not in {"controlled", "open_ended_median", "suppressed"}
        )
    return (
        signed
        and state == "open_ended_median"
        and isinstance(token, str)
        and token == annotation
        and bool(re.fullmatch(r"[0-9]+[+-]", token))
        and value == int(token[:-1])
    )


def _pair(pair: object, *, signed=False, percent=False) -> bool:
    return (
        isinstance(pair, list)
        and len(pair) == 2
        and _cell(pair[0], signed=signed, maximum=100 if percent else None)
        and _cell(pair[1])
    )


def pack_estimate(entry: dict, item) -> list:
    base = {"value", "value_method"}
    fields = (
        base | {"denominator", "percentage", "percentage_moe_method"}
        if item.denominator
        else base
    )
    if not isinstance(entry, dict) or entry.keys() != fields:
        raise PipelineError(f"Unexpected fields in {item.key}")
    if (
        entry["value_method"]
        != ("published" if len(item.numerator) == 1 else "approximate_sum")
        or not _pair(entry["value"], signed=item.unit == "2024_usd")
        or (
            item.denominator
            and (
                not _pair(entry["denominator"])
                or not _pair(entry["percentage"], percent=True)
                or entry["percentage_moe_method"] not in METHODS
            )
        )
    ):
        raise PipelineError(f"Invalid source values for {item.key}")
    return [
        entry.get(key)
        for key in ("value", "denominator", "percentage", "percentage_moe_method")
    ]


def read_level(path, source, level, reference):
    expected = ACS_FIELDS if source == "acs2024" else DECENNIAL_FIELDS
    result = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            key = row["geoid"]
            period = [reference["period_start"], reference["period_end"]]
            vintage = reference["geography_vintage"]
            shape_suffix = {"state": "state", "county": "county", "tract": "tract"}[
                level
            ]
            archive = (
                f"tl_{vintage}_{'48' if level == 'tract' else 'us'}_{shape_suffix}.zip"
            )
            if (
                row.keys() != expected
                or key in result
                or not re.fullmatch(GEOID_PATTERNS[level], key)
                or row["source_id"] != source
                or row["reference_period"] != period
                or row["vintage"] != vintage
                or row["level"] != level
                or row["publication"] != "local_research_candidate"
                or row["geographic_flags"]
                or row["id"] != f"census:{vintage}:{key}"
                or row["boundary_reference"] != {"artifact": archive, "geoid": key}
                or type(row["land_m2"]) is not int
                or row["land_m2"] < 0
                or not isinstance(row["name"], str)
                or not row["name"].strip()
            ):
                raise PipelineError(
                    f"Unexpected publishable {source} {level} row {key}"
                )
            result[key] = row
    if len(result) != COUNTS[level]:
        raise PipelineError(f"Unexpected published {level} coverage")
    return result


def project(snapshot: Path, sources: dict) -> dict:
    schema = json.loads((snapshot / "schema.json").read_text(encoding="utf-8"))
    if (
        schema["sources"] != sources
        or schema["state_fips"] != "48"
        or schema["version"] != "1.0.0"
    ):
        raise PipelineError("Research schema differs from the approved Census sources")
    evidence = [item for table in schema["acs"] for item in table["indicators"]]
    if {item["key"]: item for item in evidence} != {
        item.key: item.definition() for item in INDICATORS
    }:
        raise PipelineError(
            "Research indicator definitions differ from the approved catalog"
        )

    results = {}
    for level in COUNTS:
        acs, census = [
            read_level(
                snapshot / "normalized" / f"{source}-{level}.jsonl",
                source,
                level,
                sources[source],
            )
            for source in ("acs2024", "pl2020")
        ]
        if acs.keys() != census.keys():
            raise PipelineError(f"Incomplete two-vintage profile coverage at {level}")
        rows = {}
        for geoid, recent in sorted(acs.items()):
            prior = census[geoid]
            expected_parent = (
                None if level == "state" else geoid[: 2 if level == "county" else 5]
            )
            if any(
                row["parent_id"]
                != (
                    f"census:{row['vintage']}:{expected_parent}"
                    if expected_parent
                    else None
                )
                for row in (recent, prior)
            ):
                raise PipelineError(f"Profile hierarchy mismatch for {geoid}")
            if (
                recent["confidence_level"] != 0.9
                or recent["estimates"].keys() != LABELS.keys()
                or type(prior["resident_population"]) is not int
                or type(prior["group_quarters_population"]) is not int
                or not 0
                <= prior["group_quarters_population"]
                <= prior["resident_population"]
                or not re.fullmatch(r"[0-9]{7}", prior["source_logical_record"])
            ):
                raise PipelineError(f"Invalid population row {geoid}")
            rows[geoid] = [
                geoid,
                recent["name"],
                recent["land_m2"],
                [
                    prior["name"],
                    prior["land_m2"],
                    prior["resident_population"],
                    prior["group_quarters_population"],
                    prior["source_logical_record"],
                ],
                [
                    pack_estimate(recent["estimates"][item.key], item)
                    for item in INDICATORS
                ],
            ]
        results[level] = rows
    if any(geoid[:5] not in results["county"] for geoid in results["tract"]):
        raise PipelineError("A tract lacks its parent county")
    return results


def breaks(rows):
    result = {}
    values = [[] for _ in INDICATORS]
    density = []
    for row in rows.values():
        for index, cell in enumerate(row[4]):
            estimate, margin = cell[2] or cell[0]
            if _number(estimate) and not (
                isinstance(margin, list) and margin[0] == "open_ended_median"
            ):
                values[index].append(estimate)
        population = row[4][0][0][0]
        if row[2] and _number(population):
            density.append(1_000_000 * population / row[2])

    for key, numbers in zip([*LABELS, "density"], [*values, density], strict=True):
        numbers.sort()
        if numbers:
            precision = (
                1
                if key == "density"
                or any(item.key == key and item.denominator for item in INDICATORS)
                else 0
            )
            result[key] = sorted(
                {
                    round(
                        numbers[max(0, math.ceil(len(numbers) * index / 5) - 1)],
                        precision,
                    )
                    for index in range(1, 5)
                }
                - {numbers[-1]}
            )
        else:
            result[key] = []
    return result


def build(snapshot: Path, raw: Path, sources: dict) -> tuple[dict[str, bytes], bytes]:
    profiles = project(snapshot, sources)
    geometry = {}
    audit = {}
    for level, archive in (
        ("county", "tl_2024_us_county.zip"),
        ("tract", "tl_2024_48_tract.zip"),
    ):
        polygons = load_polygons(raw / archive, level)
        if polygons.keys() != profiles[level].keys():
            raise PipelineError(f"Profiles and {level} TIGER polygons differ")
        geometry[level], audit[level] = simplify(polygons, level)
    return package_profiles(profiles, geometry, audit, sources, "48", SNAPSHOT)


def package_profiles(profiles, geometry, audit, sources, state, snapshot):
    files = {
        "counties.json": encoded(
            {
                "level": "county",
                "parent": state,
                "records": [profiles["state"][state], *profiles["county"].values()],
            }
        ),
        "counties.geojson": encoded(collection(geometry["county"].values())),
    }
    regional = {geoid: [] for geoid in profiles["county"]}
    for geoid, row in profiles["tract"].items():
        regional[geoid[:5]].append(row)
    for key, rows in regional.items():
        files[f"tracts/{key}.json"] = encoded(
            {"level": "tract", "parent": key, "records": rows}
        )
        files[f"tracts/{key}.geojson"] = encoded(
            collection(geometry["tract"][row[0]] for row in rows)
        )
    artifacts = {
        name: {
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "gzip_bytes": len(gzip.compress(data, compresslevel=6, mtime=0)),
        }
        for name, data in sorted(files.items())
    }
    metadata = {
        "version": VERSION,
        "snapshot_sha256": snapshot,
        "attribution": ATTRIBUTION,
        "methodology": METHOD,
        "sources": {
            key: {
                field: sources[key][field]
                for field in (
                    "organization",
                    "title",
                    "release",
                    "geography_vintage",
                    "period_start",
                    "period_end",
                    "published_on",
                    "terms_url",
                    "documentation_url",
                    "files",
                )
            }
            for key in SOURCE_IDS
        },
        "confidence_level": 0.9,
        "indicators": indicator_catalog(),
        "geometry": {
            "vintage": 2024,
            "crs": "EPSG:4326",
            "operation": "EPSG:1188",
            "quality": audit,
        },
        "classification": {
            level: breaks(profiles[level]) for level in ("county", "tract")
        },
        "coverage": {
            "counties": len(regional),
            "tracts": sum(map(len, regional.values())),
            "partitions": {key: len(rows) for key, rows in regional.items()},
        },
        "artifacts": artifacts,
    }
    files["manifest.json"] = encoded(metadata)
    initial = (
        artifacts["counties.json"]["bytes"]
        + artifacts["counties.geojson"]["bytes"]
        + len(files["manifest.json"])
    )
    if initial > 1_100_000 or any(
        artifacts[f"tracts/{key}.json"]["bytes"]
        + artifacts[f"tracts/{key}.geojson"]["bytes"]
        > 5_000_000
        for key in regional
    ):
        raise PipelineError(
            "Population release exceeds initial or single-county payload budget"
        )
    pin = encoded(
        {
            "sha256": hashlib.sha256(files["manifest.json"]).hexdigest(),
            "bytes": len(files["manifest.json"]),
        }
    )
    return files, pin


def publish(files: dict[str, bytes], pin: bytes, check: bool) -> None:
    entries = list(PUBLIC.rglob("*"))
    if any(
        entry.is_symlink()
        or (entry.is_file() and entry.relative_to(PUBLIC).as_posix() not in files)
        for entry in entries
    ):
        raise PipelineError("Unexpected artifact in the public population directory")
    outputs = [(PUBLIC / name, data) for name, data in files.items()] + [(PIN, pin)]
    with TemporaryDirectory(dir=ROOT) as stage:
        for ordinal, (path, data) in enumerate(outputs):
            if check:
                if not path.is_file() or path.read_bytes() != data:
                    raise PipelineError(
                        f"Population release differs at {path.relative_to(ROOT)}"
                    )
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                candidate = Path(stage) / str(ordinal)
                candidate.write_bytes(data)
                candidate.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        snapshot = WORKSPACE / "snapshots" / f"snapshot-{SNAPSHOT}"
        verify_snapshot(snapshot)
        lock, pins = load_lock()
        raw = ensure_cache(WORKSPACE, pins)
        files, pin = build(snapshot, raw, lock["sources"])
        publish(files, pin, args.check)
        print(
            f"Verified {len(files)} population assets ({sum(map(len, files.values())):,} bytes)"
        )
        return 0
    except (PipelineError, OSError, ValueError, TypeError, KeyError) as error:
        print(f"HospitalScope population release: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
