"""Validate the two Census geography vintages and project browser-safe profiles."""

import argparse
import json
from contextlib import nullcontext
from pathlib import Path

import shapely

from ..phase3a.acs import read_acs
from ..phase3a.decennial import read_decennial
from ..phase3a.geography import read_boundaries, tiger_filename
from ..phase3a.indicators import INDICATORS
from ..phase3b.display import simplify
from ..phase3b.publish import encoded, pack_estimate, package_profiles
from ..sources import PipelineError
from .inputs import WORK, census_inputs, digest, protocol

LEVELS = ("state", "county", "tract")


def read_geography(legacy, raw, fips, vintage):
    boundaries, groups, audits = {}, {}, {}
    parents = {}
    for level in LEVELS:
        metrics = {}
        home = raw if level == "tract" and fips != "48" else legacy
        result = list(
            read_boundaries(
                home / tiger_filename(vintage, fips, level),
                WORK,
                vintage,
                fips,
                level,
                parents,
                metrics,
            )
        )
        boundaries[level] = {
            boundary.identity.geoid: boundary for boundary, _ in result
        }
        groups[level] = parents = {
            boundary.identity.geoid: polygon for boundary, polygon in result
        }
        issues = dict(metrics.get("flag_counts", {}))
        audits[level] = {
            "count": len(result),
            "issues": issues,
            "problem_ids": sorted(metrics.get("issues_by_geoid", {})),
            "valid_coverage": bool(shapely.coverage_is_valid(list(parents.values()))),
        }
    return boundaries, groups, audits


def check_state_borders(legacy: Path, raw: Path, states):
    for vintage in (2020, 2024):
        forms = []
        for fips in states:
            values = list(
                read_boundaries(
                    legacy / tiger_filename(vintage, fips, "state"),
                    WORK,
                    vintage,
                    fips,
                    "state",
                    {},
                    {},
                )
            )
            if len(values) != 1 or values[0][0].flags:
                raise PipelineError(f"Invalid {vintage} state boundary for {fips}")
            forms.append(values[0][1])
        if any(
            boundary.relate_pattern(other, "T********")
            for i, boundary in enumerate(forms)
            for other in forms[i + 1 :]
        ):
            raise PipelineError(f"States have overlapping {vintage} interiors")


def sources_for(scope, fips, common, files):
    additions = {item["filename"]: item for item in files}
    sources = {}
    for name, entry in common.items():
        if name == "pl2020":
            inputs = [additions[f"{scope['postal'].lower()}2020.pl.zip"]]
        elif name.startswith("tiger"):
            inputs = [
                item
                for item in entry["files"]
                if "us_state" in item["filename"] or "us_county" in item["filename"]
            ]
            inputs.append(additions[f"tl_{name[-4:]}_{fips}_tract.zip"])
        else:
            inputs = entry["files"]
        sources[name] = {**entry, "files": inputs}
    return sources


def build_state(fips, scope, legacy, raw, common, files):
    archive = raw / f"{scope['postal'].lower()}2020.pl.zip"
    census, logical_rows = read_decennial(
        archive, vintage=2020, state_fips=fips, abbreviation=scope["postal"]
    )
    past, _, audit_2020 = read_geography(legacy, raw, fips, 2020)
    recent, geometry, audit_2024 = read_geography(legacy, raw, fips, 2024)
    audit = WORK / f"population-audit-{fips}.json"
    audit.write_bytes(encoded({"2020": audit_2020, "2024": audit_2024}))
    for vintage, audits in ((2020, audit_2020), (2024, audit_2024)):
        for level, result in audits.items():
            if result["issues"] or not result["valid_coverage"]:
                raise PipelineError(
                    f"{scope['name']} {vintage} {level} failed: {result}"
                )
    acs, source_qa, _ = read_acs(
        legacy, 2024, fips, lambda _: nullcontext(lambda _row: None)
    )
    if census["state"][fips].total != scope["census_population"]:
        raise PipelineError("P.L. count does not match published resident population")
    if len(recent["county"]) != scope["county_count"]:
        raise PipelineError("Census county-equivalent coverage failed")
    profiles = {}
    for level in LEVELS:
        if not (
            recent[level].keys() == acs[level].keys()
            and past[level].keys() == census[level].keys()
        ):
            raise PipelineError(
                f"{scope['name']} {level} geometry and population keys differ"
            )
        if recent[level].keys() != past[level].keys():
            raise PipelineError(
                f"{scope['name']} {level} has unmatched geography vintages"
            )
        prior_values = census[level].values()
        if (
            sum(count.total for count in prior_values) != scope["census_population"]
            or sum(count.group_quarters for count in prior_values)
            != census["state"][fips].group_quarters
        ):
            raise PipelineError(
                "Decennial population or group quarters do not reconcile"
            )
        rows = {}
        for geoid in sorted(recent[level]):
            now = acs[level][geoid]
            then = census[level][geoid]
            rows[geoid] = [
                geoid,
                now["name"],
                recent[level][geoid].land_m2,
                [
                    then.name,
                    past[level][geoid].land_m2,
                    then.total,
                    then.group_quarters,
                    then.logical_record,
                ],
                [
                    pack_estimate(now["estimates"][item.key], item)
                    for item in INDICATORS
                ],
            ]
        profiles[level] = rows
    if source_qa["geography_exceptions"]["geographies_without_total_population"]:
        raise PipelineError("ACS total population geography coverage failed")
    display, display_audit = {}, {}
    for level in ("county", "tract"):
        display[level], display_audit[level] = simplify(
            geometry[level], level, scope["bounds"]
        )
    sources = sources_for(scope, fips, common, files)
    candidate, _ = package_profiles(
        profiles, display, display_audit, sources, fips, digest(encoded(profiles))
    )
    candidate["state.json"] = encoded(profiles["state"][fips])
    diagnostics = {
        "state": fips,
        "2020": audit_2020,
        "2024": audit_2024,
        "decennial_total": census["state"][fips].total,
        "difference_from_apportionment": 0,
        "decennial_group_quarters": census["state"][fips].group_quarters,
        "acs_total": profiles["state"][fips][4][0][0],
        "legacy_logical_rows": logical_rows,
        "display": display_audit,
        "geography_exceptions": source_qa["geography_exceptions"],
    }
    audit.write_bytes(encoded(diagnostics))
    return candidate


def write_assets(folder, files):
    for name, payload in files.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=("22", "40"))
    parser.add_argument("--acquire", action="store_true")
    arguments = parser.parse_args()
    frozen, _ = protocol()
    legacy, raw, common, files = census_inputs(arguments.acquire)
    check_state_borders(legacy, raw, frozen["states"])
    for fips in (arguments.state,) if arguments.state else ("40", "22"):
        assets = build_state(fips, frozen["states"][fips], legacy, raw, common, files)
        write_assets(WORK / "candidates" / fips / "population", assets)
        info = json.loads(assets["manifest.json"])
        print(
            f"{fips}: approved {info['coverage']['counties']} county-equivalents and "
            f"{info['coverage']['tracts']} tracts",
            flush=True,
        )


if __name__ == "__main__":
    main()
