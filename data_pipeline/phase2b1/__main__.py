"""Build the federal provider export or run the local Texas recovery protocol."""

import argparse
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import BadZipFile

from ..phase2b.__main__ import (
    DEFAULT_WORKSPACE,
    REPOSITORY,
    _geocode_addresses,
    _save_bundle,
)
from ..phase2b.geocode import BENCHMARK, ENDPOINT, VINTAGE
from ..phase2b.geography import Geography, read_polygons, read_representatives
from ..phase2b.reconcile import reconcile
from ..phase2b.sources import BASELINE, read_federal, read_pins, verify_pin
from ..sources import PipelineError, file_digest, safe_directory, write_json
from .directory import SCHEMA_VERSION, build_directory, verify_directory
from .locations import (
    OSM_LICENSE,
    has_mailbox,
    hifld_coverage,
    osm_coverage,
    parse_osm,
    read_hifld,
    write_osm_extract,
)
from .pilot import (
    ORIGINAL_PLAN,
    ORIGINAL_SNAPSHOT,
    PROTOCOL,
    assess,
    original_failure_totals,
    select_holdout,
    summarize,
)
from .readiness import evaluate_levels, public_locations
from .usgs import diagnostics as usgs_diagnostics

PINS = Path(__file__).with_name("pins.json")


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _snapshot(directory: Path) -> Path:
    if not directory.is_dir() or directory.is_symlink():
        raise PipelineError(f"Missing or unsafe recorded snapshot {directory.name}.")
    if any(not path.is_file() or path.is_symlink() for path in directory.iterdir()):
        raise PipelineError(f"Unexpected file in recorded snapshot {directory.name}.")
    manifest = {path.name: file_digest(path) for path in sorted(directory.iterdir())}
    digest = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    if directory.name != f"snapshot-{digest}":
        raise PipelineError(
            f"Checksum mismatch for recorded snapshot {directory.name}."
        )
    return directory


def _acquire_reference(inputs: Path, pin: dict, host: str) -> None:
    destination = inputs / pin["filename"]
    if destination.exists() or destination.is_symlink():
        verify_pin(destination, pin)
        return
    url = urlsplit(pin["url"])
    if url.scheme != "https" or url.netloc != host:
        raise PipelineError("Unapproved geographic reference origin.")
    fetch = REPOSITORY / "data_pipeline" / "phase2b" / "fetch.mjs"
    with tempfile.TemporaryDirectory(prefix=".download-", dir=inputs) as staging:
        temporary = Path(staging) / destination.name
        response = subprocess.run(
            ["node", str(fetch), pin["url"], str(temporary), str(pin["bytes"])],
            capture_output=True,
            check=False,
            text=True,
            timeout=105,
        )
        if response.returncode:
            raise PipelineError(
                f"Reference download failed for {destination.name}. {response.stderr.strip()}"
            )
        verify_pin(temporary, pin)
        receipts = safe_directory(inputs.parent, "input-receipts")
        write_json(
            receipts / f"{destination.name}.json",
            {
                "url": pin["url"],
                "sha256": pin["sha256"],
                "retrieved_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            },
        )
        temporary.replace(destination)


def _extract_osm(inputs: Path, pins: dict) -> Path:
    extract = pins["osm_extract"]
    pbf = pins["osm_pbf"]
    source, destination = (inputs / item["filename"] for item in (pbf, extract))
    verify_pin(source, pbf)
    if destination.exists() or destination.is_symlink():
        verify_pin(destination, extract)
        return destination
    with tempfile.TemporaryDirectory(prefix=".osm-", dir=inputs) as staging:
        target = Path(staging) / destination.name
        write_osm_extract(source, target, pbf["sha256"])
        verify_pin(target, extract)
        target.replace(destination)
    return destination


def _plan(workspace: Path, home: Path, policy: dict, pins: dict) -> tuple:
    previous = _snapshot(workspace / "campus" / "plans" / ORIGINAL_PLAN)
    before = _json(previous / "pilot-plan.json")
    federal, inventory = read_federal(workspace)
    network = reconcile(federal)
    selected = select_holdout(
        network.candidates, inventory, set(before["selection"]), policy
    )
    by_key = {candidate.key: candidate for candidate in network.candidates}
    submitted = [
        by_key[key].address for key in selected if not has_mailbox(by_key[key].address)
    ]
    plan = {
        "protocol": policy,
        "prior_plan": ORIGINAL_PLAN,
        "phase2a_snapshot": BASELINE,
        "pinned_reference_sha256": {
            name: pins[name]["sha256"] for name in ("hifld", "osm_pbf", "osm_extract")
        },
        "census": {"endpoint": ENDPOINT, "benchmark": BENCHMARK, "vintage": VINTAGE},
        "selection": selected,
        "eligible_frame_addresses": len(network.candidates),
        "submission_addresses": [asdict(address) for address in submitted],
    }
    frozen = _save_bundle(safe_directory(home, "plans"), {"heldout-plan.json": plan})
    return frozen, network, selected, submitted


def _text_report(summary: dict) -> str:
    pilot = summary["heldout_pilot"]
    lines = [
        "# Phase 2B.1 geographic recovery",
        "",
        "## Publication readiness",
        "",
        "| Evidence level | Records |",
        "| --- | ---: |",
    ]
    lines.extend(
        f"| {name.replace('_', ' ')} | {count} |"
        for name, count in summary["readiness_counts"].items()
    )
    lines.extend(
        ["", "## Held-out comparison", "", "| Measure | Count |", "| --- | ---: |"]
    )
    lines.extend(
        f"| {name.replace('_', ' ')} | {count} |"
        for name, count in pilot["totals"].items()
    )
    lines.extend(
        [
            "",
            "| Paired comparison | Pairs | Median metres | P95 metres | Within 500 m |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for name in (
        "census_to_osm_footprint_accepted",
        "census_to_osm_footprint_all",
        "hifld_to_osm_footprint",
        "hifld_to_census",
    ):
        stats = pilot[name]
        med = stats["median_m"] if stats["median_m"] is not None else "—"
        tail = stats["p95_m"] if stats["p95_m"] is not None else "—"
        lines.append(
            f"| {name.replace('_', ' ')} | {stats['pairs']} | {med} | {tail} | {stats['within_500m']} |"
        )
    lines.extend(
        [
            "",
            "These comparisons measure disagreement with mapped features or other points. Survey accuracy is unavailable.",
            "",
        ]
    )
    if pilot["blockers"]:
        lines.extend(["The held-out pilot fell short of its publication criteria.", ""])
        lines.extend(f"- {reason.replace('_', ' ')}" for reason in pilot["blockers"])
    return "\n".join([*lines, ""])


def _run(
    workspace: Path,
    home: Path,
    policy: dict,
    pins: dict,
    expected_plan: Path | None,
    online: bool,
    reviewed_evidence: dict | None = None,
) -> Path:
    plan, network, selection, addresses = _plan(workspace, home, policy, pins)
    if expected_plan is not None and expected_plan.name != plan.name:
        raise PipelineError("The held-out plan differs from the prespecified snapshot.")
    original = _snapshot(workspace / "campus" / "normalized" / ORIGINAL_SNAPSHOT)
    geo_cache = safe_directory(home, "geocoding")
    geocodes, receipts = _geocode_addresses(geo_cache, addresses, online)
    original_geo = _json(original / "pilot_geographic_checks.json")
    initial_rows = _json(original / "candidate_campuses.json")["records"]
    recovery_inputs = safe_directory(home, "inputs")
    hifld_pin, osm_pin = (pins[key] for key in ("hifld", "osm_extract"))
    hifld_path, osm_path = (
        recovery_inputs / pin["filename"] for pin in (hifld_pin, osm_pin)
    )
    verify_pin(hifld_path, hifld_pin)
    verify_pin(osm_path, osm_pin)
    archive = read_hifld(hifld_path, hifld_pin["sha256"], hifld_pin["records"])
    mapped_payload = _json(osm_path)
    if mapped_payload["pbf_sha256"] != pins["osm_pbf"]["sha256"]:
        raise PipelineError(
            "OpenStreetMap extraction differs from the reviewed input release."
        )
    mapped = parse_osm(mapped_payload)
    legacy_pins = read_pins()["artifacts"]
    inputs = workspace / "campus" / "inputs"
    for filename in (
        "texas-state.json",
        "texas-counties.json",
        "places.txt",
        "zctas.zip",
    ):
        verify_pin(inputs / filename, legacy_pins[filename])
    geography = Geography(
        read_polygons(inputs / "texas-state.json", 1)["48"],
        read_polygons(inputs / "texas-counties.json", 254),
        *read_representatives(inputs / "places.txt", inputs / "zctas.zip"),
    )
    assessments = assess(
        network.candidates, selection, geocodes, geography, mapped, archive, policy
    )
    heldout = summarize(assessments, policy)
    usgs_pin = pins["usgs"]
    usgs_path = recovery_inputs / usgs_pin["filename"]
    verify_pin(usgs_path, usgs_pin)
    usgs_summary, supplemental = usgs_diagnostics(
        usgs_path,
        usgs_pin["sha256"],
        usgs_pin["records"],
        [candidate for candidate in network.candidates if candidate.key in selection],
        assessments,
        geography,
    )
    directory, provider_holds = build_directory(workspace)
    publication = public_locations(
        assessments, receipts, heldout["location_pilot_accepted"]
    )
    by_key = {candidate.key: candidate for candidate in network.candidates}
    reviewed = reviewed_evidence or {}
    if set(reviewed) - selection.keys():
        raise PipelineError("Reviewed evidence must identify a held-out candidate.")
    levels = [
        evaluate_levels(
            by_key[record["candidate_key"]],
            record,
            geography=geography,
            verification=reviewed.get(record["candidate_key"], {}).get("premises"),
            operation=reviewed.get(record["candidate_key"], {}).get("operation"),
        )
        for record in assessments
    ]
    campus = [row for row in levels if row["independently_corroborated"]]
    eligible = [row for row in campus if row["eligible_services"]]
    unresolved = [row for row in levels if not row["independently_corroborated"]]
    located_research = []
    by_map_id = {place.source_ref: place for place in mapped}
    for row in assessments:
        if row["revised_census_passed"]:
            point = row["census"]["point"]
            located_research.append(
                {
                    "candidate_key": row["candidate_key"],
                    "coordinate": point,
                    "crs": 4269,
                    "confidence": "screened_census_street_interpolation",
                    "evidence": row["census"]["request_id"],
                }
            )
        elif row["osm_recovery_candidate"]:
            feature = by_map_id[row["osm_footprint"]]
            located_research.append(
                {
                    "candidate_key": row["candidate_key"],
                    "coordinate": feature.anchor,
                    "crs": 4326,
                    "confidence": "local_mapped_hospital_area",
                    "evidence": feature.source_ref,
                    "license": OSM_LICENSE,
                    "attribution": osm_pin["attribution"],
                }
            )
    extras = {
        "schema_version": SCHEMA_VERSION,
        "readiness_counts": {
            "publishable_provider_observations": len(directory["observations"]),
            "distinct_cms_provider_ids": directory["distinct_provider_ids"],
            "publishable_geographically_located_records": len(publication),
            "local_geographic_candidates_with_confidence": len(located_research),
            "independently_corroborated_campuses": len(campus),
            "service_eligible_campuses": len(eligible),
            "unresolved_heldout_locations": len(unresolved),
            "unresolved_provider_observations": len(provider_holds),
        },
        "original_pilot": original_geo["summary"],
        "original_failure_modes": original_failure_totals(
            original_geo["assessments"], initial_rows
        ),
        "heldout_pilot": heldout,
        "hifld_coverage": hifld_coverage(archive),
        "usgs_supplemental_coverage": usgs_summary,
        "osm_coverage": {
            **osm_coverage(mapped),
            "invalid_geometry_excluded": len(
                mapped_payload["excluded_invalid_geometry"]
            ),
        },
    }
    public_snapshot = _save_bundle(
        safe_directory(home, "public-candidates"),
        {
            "provider_directory.json": directory,
            "geographically_located.json": {
                "schema_version": SCHEMA_VERSION,
                "records": publication,
            },
        },
    )
    research = {
        "geographic_evidence.json": assessments,
        "usgs_supplemental_review.json": supplemental,
        "corroborated_campuses.json": campus,
        "local_geographically_located.json": located_research,
        "service_eligible_campuses.json": eligible,
        "restricted_hifld.json": {
            "policy": hifld_pin["publication_policy"],
            "crs": hifld_pin["crs"],
            "records": [asdict(row) for row in archive],
        },
        "separate_osm_source.json": {
            "license": OSM_LICENSE,
            "attribution": osm_pin["attribution"],
            "artifact": osm_path.name,
            "sha256": osm_pin["sha256"],
        },
        "unresolved_evidence.json": {
            "provider_holds": provider_holds,
            "campus_holds": unresolved,
        },
        "quality.json": extras,
        "provenance.json": {
            "schema_version": SCHEMA_VERSION,
            "pilot_plan": plan.name,
            "phase2b_comparison": original.name,
            "source_pins": pins,
            "census_receipts": receipts,
            "public_candidate_snapshot": public_snapshot.name,
        },
    }
    return _save_bundle(
        safe_directory(home, "research"), research, _text_report(extras)
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=DEFAULT_WORKSPACE)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "directory", help="Build the federal-only candidate directory offline."
    )
    verify = commands.add_parser(
        "verify-directory",
        help="Compare a directory JSON projection against the pinned CMS rows.",
    )
    verify.add_argument("file", type=Path)
    commands.add_parser(
        "acquire-hifld", help="Verify or download the pinned PEDP archive."
    )
    commands.add_parser(
        "acquire-usgs",
        help="Verify or download the pinned National Map query snapshot.",
    )
    commands.add_parser(
        "extract-osm", help="Verify and locally extract the pinned Texas OSM PBF."
    )
    commands.add_parser("prepare", help="Freeze the held-out sample.")
    run = commands.add_parser(
        "run", help="Run or replay the geographic holdout and write local outputs."
    )
    run.add_argument(
        "--online",
        action="store_true",
        help="Send public CMS street addresses for uncached Census batches.",
    )
    run.add_argument(
        "--pilot-plan", type=Path, help="Prepared held-out plan snapshot ID."
    )
    run.add_argument(
        "--reviewed-sites",
        type=Path,
        help="Local reviewed premises and operating evidence indexed by candidate key.",
    )
    args = parser.parse_args(argv)
    if args.command == "run" and args.online and not args.pilot_plan:
        parser.error("Online Census submission requires --pilot-plan from prepare.")
    try:
        root = args.workspace.resolve()
        if args.workspace.is_symlink() or (
            root.is_relative_to(REPOSITORY)
            and not root.is_relative_to(DEFAULT_WORKSPACE)
        ):
            raise PipelineError(
                "Use an ignored .hospital-data workspace or a separate local directory."
            )
        home = safe_directory(root, "geographic-recovery")
        if args.command == "verify-directory":
            verify_directory(_json(args.file), root)
            print("Verified every provider field against the pinned federal sources")
            return 0
        if args.command == "directory":
            data, holds = build_directory(root)
            destination = _save_bundle(
                safe_directory(home, "directory"), {"provider_directory.json": data}
            )
            _save_bundle(
                safe_directory(home, "directory-review"), {"unresolved.json": holds}
            )
            print(
                f"Wrote {len(data['observations']):,} provider observations to {destination}"
            )
            return 0
        pins = _json(PINS)
        inputs = safe_directory(home, "inputs")
        if args.command == "acquire-hifld":
            _acquire_reference(inputs, pins["hifld"], "hifld.publicenvirodata.org")
            print("Verified HIFLD research input")
        elif args.command == "acquire-usgs":
            _acquire_reference(inputs, pins["usgs"], "carto.nationalmap.gov")
            print("Verified USGS research input")
        elif args.command == "extract-osm":
            print(f"Verified ODbL hospital extract {_extract_osm(inputs, pins)}")
        elif args.command == "prepare":
            frozen, _, selected, submitted = _plan(root, home, _json(PROTOCOL), pins)
            print(
                f"Frozen holdout with {len(selected)} selected and {len(submitted)} proposed submissions in {frozen}"
            )
        else:
            evidence = _json(args.reviewed_sites) if args.reviewed_sites else None
            print(
                f"Phase 2B.1 research snapshot {_run(root, home, _json(PROTOCOL), pins, args.pilot_plan, args.online, evidence)}"
            )
        return 0
    except (
        PipelineError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        sqlite3.Error,
        subprocess.SubprocessError,
        BadZipFile,
    ) as error:
        print(f"HospitalScope Phase 2B.1: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
