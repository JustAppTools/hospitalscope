"""Acquire, plan, and produce a local Phase 2B campus snapshot."""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from zipfile import BadZipFile

from ..sources import PipelineError, file_digest, safe_directory, write_json
from .geocode import BENCHMARK, ENDPOINT, MAX_BATCH, VINTAGE, cached_geocode, request_id
from .geography import (
    Geography,
    read_polygons,
    read_references,
    read_representatives,
    reference_lookup,
)
from .model import (
    CARE_SOURCE,
    FEDERAL,
    HHSC_SOURCE,
    POS_SOURCE,
    SCHEMA_VERSION,
    Address,
    Observation,
)
from .pilot import classify, duplicate_points, measure, select
from .reconcile import (
    Candidate,
    counts,
    index_by,
    phase2a_review,
    reconcile,
    registered_id,
)
from .services import evaluate, publication_reasons
from .sources import (
    BASELINE,
    acquire,
    input_directory,
    read_federal,
    read_hhsc,
    read_pins,
    verify_pin,
)

REPOSITORY = Path(__file__).resolve().parents[2]
DEFAULT_WORKSPACE = REPOSITORY / ".hospital-data"
PROTOCOL_VERSION = "tx-address-pilot-1.0"


def _json(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    raise TypeError(f"Cannot serialize {type(value).__name__}.")


def _normalized(value):
    return json.loads(json.dumps(value, default=_json, allow_nan=False))


def _save_bundle(directory: Path, payloads: dict, markdown: str | None = None) -> Path:
    with tempfile.TemporaryDirectory(prefix=".staged-", dir=directory) as temporary:
        staging = Path(temporary)
        for name, payload in payloads.items():
            write_json(staging / name, _normalized(payload))
        if markdown is not None:
            (staging / "quality.md").write_text(
                markdown, encoding="utf-8", newline="\n"
            )
        checksums = {path.name: file_digest(path) for path in sorted(staging.iterdir())}
        token = hashlib.sha256(
            json.dumps(checksums, sort_keys=True).encode()
        ).hexdigest()
        destination = directory / f"snapshot-{token}"
        if (
            destination.is_symlink()
            or destination.resolve() != directory.resolve() / destination.name
        ):
            raise PipelineError("Unsafe existing Phase 2B snapshot path.")
        if not destination.exists():
            try:
                staging.rename(destination)
                return destination
            except OSError:
                if not destination.is_dir():
                    raise
        if {path.name for path in destination.iterdir()} != checksums.keys() or any(
            not (path := destination / name).is_file()
            or path.is_symlink()
            or file_digest(path) != digest
            for name, digest in checksums.items()
        ):
            raise PipelineError(
                "Existing Phase 2B snapshot is missing data or has changed bytes."
            )
        return destination


def _plan(
    campus: Path,
    candidates: list[Candidate],
    unsupported,
    inventory: list[dict],
    pins: dict,
) -> tuple[dict, list, Path]:
    flagged_ccns = {
        record["ccn"]["value"]
        for record in inventory
        if record["ccn"]["state"] == "known"
        and "cross_source_address_difference" in record["flags"]
    }
    selection, malformed = select(candidates, unsupported, flagged_ccns)
    selected = [candidate for candidate in candidates if candidate.key in selection]
    evidence = {
        "protocol": PROTOCOL_VERSION,
        "phase2a_snapshot": BASELINE,
        "pinned_inputs": {
            name: source["sha256"] for name, source in pins["artifacts"].items()
        },
        "benchmark": BENCHMARK,
        "vintage": VINTAGE,
        "endpoint": ENDPOINT,
        "selection": selection,
        "submitted": [
            {
                "request_id": request_id(candidate.address),
                "address": asdict(candidate.address),
                "federal_refs": [
                    item.ref for item in candidate.evidence if item.source in FEDERAL
                ],
            }
            for candidate in selected
        ],
        "withheld_refs": malformed,
    }
    frozen = _save_bundle(
        safe_directory(campus, "plans"), {"pilot-plan.json": evidence}
    )
    return selection, malformed, frozen


def _geocode_addresses(
    cache: Path, addresses: list[Address], online: bool
) -> tuple[dict, list[dict]]:
    addresses = sorted(set(addresses), key=lambda address: address.work_key)
    results, receipts = {}, []
    for start in range(0, len(addresses), MAX_BATCH):
        batch, receipt = cached_geocode(
            cache, addresses[start : start + MAX_BATCH], online=online
        )
        results.update(batch)
        receipts.append(receipt)
    return results, receipts


def _as_candidate(
    candidate: Candidate,
    geo: dict,
    scope: str,
    registry: dict[str, str],
) -> dict:
    flags = list(candidate.flags)
    campus_id = None
    identity = candidate.identity
    if (
        candidate.campus_anchor is not None
        and geo["quality"] == "suitable_address_level_estimate"
    ):
        campus_id = registered_id(candidate.campus_anchor, registry)
        identity = "verified_campus"
    if geo["quality"] in {"conflicting_geographic_evidence", "invalid_coordinates"}:
        flags.append("requires_geographic_review")
    coordinate = geo["census"]["point"] if geo["spatial_screen_passed"] else None
    names = sorted({item.name for item in candidate.evidence if item.name.strip()})
    federal_names = [
        item.name
        for item in candidate.evidence
        if item.source in FEDERAL and item.name.strip()
    ]
    dates = {item.ref: item.as_of.isoformat() for item in candidate.evidence}
    return {
        "schema_version": SCHEMA_VERSION,
        "scope": scope,
        "candidate_key": candidate.key,
        "campus_id": campus_id,
        "campus_anchor": candidate.campus_anchor if campus_id else None,
        "provider_ids": candidate.ccn_ids,
        "state_license_ids": candidate.license_ids,
        "name": federal_names[0] if federal_names else (names[0] if names else None),
        "other_reported_names": names if campus_id else [],
        "address": asdict(candidate.address),
        "coordinate": coordinate,
        "coordinate_crs": 4269 if coordinate else None,
        "geography": geo,
        "source_ids": sorted(candidate.sources | set(geo["source_ids"])),
        "evidence_refs": [item.ref for item in candidate.evidence],
        "reporting_dates": dates,
        "identity": identity,
        "flags": flags,
        "classification_values": sorted(candidate.classes),
        "care_compare_type_values": sorted(
            {
                item.service_class
                for item in candidate.evidence
                if item.source in FEDERAL and item.service_class
            }
        ),
        "certification_evidence": [
            {"ref": item.ref, "status": item.program_status, "as_of": dates[item.ref]}
            for item in candidate.evidence
            if item.source == POS_SOURCE
        ],
        "licensure_evidence": [
            {
                "ref": item.ref,
                "reported_effective_on": item.effective,
                "reported_expires_on": item.expires,
                "directory_as_of": dates[item.ref],
                "classification": item.service_class,
                "status": "listed_within_reported_term",
            }
            for item in candidate.evidence
            if item.source == HHSC_SOURCE
        ],
    }


def _candidate_rows(
    candidates: list[Candidate],
    geography: dict[str, dict],
    scope: str,
    registry: dict[str, str],
    accepted: bool,
) -> list[dict]:
    records = [
        _as_candidate(candidate, geography[candidate.key], scope, registry)
        for candidate in candidates
    ]
    identifiers = Counter(item["campus_id"] for item in records if item["campus_id"])
    for candidate, record in zip(candidates, records, strict=True):
        identifier = record["campus_id"]
        if identifiers[identifier] > 1:
            record["campus_id"] = record["campus_anchor"] = None
            record["identity"] = "registry_conflict"
            record["flags"].append("registry_id_at_multiple_addresses")
        resolved = record["identity"] == "verified_campus"
        record["geographic_accessibility_eligible"] = record["geography"][
            "verified_campus_coordinates"
        ]
        record["local_research_map_eligible"] = bool(
            resolved
            and record["coordinate"]
            and record["geography"]["quality"] == "suitable_address_level_estimate"
        )
        record["services"] = evaluate(
            candidate,
            campus_verified=resolved,
            geographic_eligible=record["geographic_accessibility_eligible"],
        )
        reasons = publication_reasons(record, pilot_accepted=accepted)
        record["publication"] = {"eligible": not reasons, "reasons": reasons}
    return records


def _report(quality: dict) -> str:
    pilot = quality["pilot"]
    mixed, federal = quality["federal_plus_state"], quality["federal_only"]
    lines = [
        "# Phase 2B geographic reconciliation",
        "",
        "POS, Care Compare, and HHSC observation dates are "
        f"{quality['observation_dates'][POS_SOURCE][0]}, {quality['observation_dates'][CARE_SOURCE][0]}, "
        f"and {quality['observation_dates'][HHSC_SOURCE][0]}, respectively. The POS date marks "
        "the reporting period end. The other two dates identify the respective published listings.",
        "",
        "| Measure | Result |",
        "| --- | ---: |",
    ]
    measures = {
        "POS observations preserved": quality["pos_observations_preserved"],
        "POS termination codes preserved as program history": quality[
            "pos_terminated_program_observations"
        ],
        "Other noncontemporary POS observations": quality[
            "pos_other_noncontemporary_observations"
        ],
        "HHSC license observations": quality["hhsc_observations"],
        "Distinct HHSC licenses across the workbook": quality["hhsc_distinct_licenses"],
        "Repeated HHSC license groups": quality["hhsc_repeated_license_groups"],
        "Valid HHSC CCNs absent from Texas POS": quality["hhsc_only_ccns"],
        "Contemporary federal-only address candidates": federal["address_candidates"],
        "Contemporary federal-plus-state address candidates": mixed[
            "address_candidates"
        ],
        "Verified mixed campus identities": mixed["verified_campuses"],
        "Unresolved mixed address candidates": mixed["unresolved_address_candidates"],
        "Verified provider-to-campus edges": mixed["verified_provider_to_campus_edges"],
        "Verified license-to-campus edges": mixed["verified_license_to_campus_edges"],
        "Exact contemporary federal–state provider links": mixed[
            "exact_federal_state_provider_links"
        ],
        "Providers at multiple candidate addresses": mixed[
            "provider_keys_with_multiple_candidate_addresses"
        ],
        "Licenses at multiple candidate addresses": mixed[
            "license_keys_with_multiple_candidate_addresses"
        ],
        "Contemporary observations with unsupported addresses": mixed[
            "unsupported_contemporary_address_observations"
        ],
        "Phase 2A observations selected for review": quality[
            "phase2a_review_observations"
        ],
        "Pilot submitted addresses": pilot["submitted"],
        "Pilot addresses withheld during screening": pilot[
            "withheld_at_address_screen"
        ],
        "Pilot address matches": f"{pilot['matched']} / {pilot['submitted']}",
        "Exact Census matches": f"{pilot['exact_matches']} / {pilot['submitted']}",
        "Unmatched or tied results": f"{pilot['not_matched_or_tied']} / {pilot['submitted']}",
        "Pilot spatial screen passes": f"{pilot['spatial_screen_passed']} / {pilot['submitted']}",
        "Independent locator comparisons": f"{pilot['reference_pairs']} / {pilot['submitted']}",
        "Locator pairs within 500 m": f"{pilot['within_500m']} / {pilot['reference_pairs']}",
        "Locator median disagreement (m)": pilot["median_locator_disagreement_m"],
        "Locator P95 disagreement (m)": pilot["p95_locator_disagreement_m"],
        "Public review export rows": quality["public_review_candidates"],
    }
    lines.extend(
        f"| {name} | {value if value is not None else 'unavailable'} |"
        for name, value in measures.items()
    )
    lines.extend(
        [
            "",
            "## Pilot strata",
            "",
            "| Stratum | Submitted | Matched | Spatial screen | Reference pairs |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for label, results in pilot["strata"].items():
        lines.append(
            f"| {label} | {results['submitted']} | {results['matched']} | {results['spatial_screen_passed']} | {results['reference_pairs']} |"
        )
    lines.extend(
        [
            "",
            "The pilot met its expansion criteria."
            if pilot["accepted_for_address_level_expansion"]
            else "The pilot fell short of its expansion criteria.",
        ]
    )
    lines.extend(f"- {reason}" for reason in pilot["review_reasons"])
    for label in (
        "contemporary_evidence_by_source",
        "identity_outcomes",
        "geographic_quality",
        "geographic_flags",
        "inpatient_evidence",
        "emergency_evidence",
        "inpatient_eligibility",
        "emergency_eligibility",
        "publication_restrictions",
    ):
        lines.extend(["", f"## {label.replace('_', ' ').capitalize()}", ""])
        lines.extend(
            f"- {key.replace('_', ' ')} — {value}"
            for key, value in sorted(mixed[label].items())
        )
    lines.extend(
        [
            "",
            "The disagreement statistics compare address-locator estimates. The pilot provides no survey-based point accuracy estimate.",
            "Texas-only coverage leaves gaps at state and international borders. Source participation can omit sites within Texas.",
            "The mixed view uses HHSC and DSHS evidence whose transformed record redistribution terms remain unconfirmed.",
            "",
        ]
    )
    return "\n".join(lines)


def _summarize(observations: list[Observation], network, records: list[dict]) -> dict:
    resolved = [record for record in records if record["campus_id"]]
    providers = defaultdict(set)
    licenses = defaultdict(set)
    for item in resolved:
        for key in item["provider_ids"]:
            providers[key].add(item["campus_id"])
        for key in item["state_license_ids"]:
            licenses[key].add(item["campus_id"])
    return {
        **counts(observations, network),
        "verified_campuses": len(resolved),
        "unresolved_address_candidates": len(records) - len(resolved),
        "verified_provider_to_campus_edges": sum(map(len, providers.values())),
        "verified_license_to_campus_edges": sum(map(len, licenses.values())),
        "verified_providers_spanning_multiple_campuses": sum(
            len(group) > 1 for group in providers.values()
        ),
        "verified_licenses_spanning_multiple_campuses": sum(
            len(group) > 1 for group in licenses.values()
        ),
        "geographic_quality": dict(
            Counter(record["geography"]["quality"] for record in records)
        ),
        "geographic_flags": dict(
            Counter(flag for record in records for flag in record["geography"]["flags"])
        ),
        "inpatient_evidence": dict(
            Counter(
                record["services"]["acute_inpatient"]["evidence"] for record in records
            )
        ),
        "emergency_evidence": dict(
            Counter(record["services"]["emergency"]["evidence"] for record in records)
        ),
        "inpatient_eligibility": dict(
            Counter(
                record["services"]["acute_inpatient"]["eligibility"]
                for record in records
            )
        ),
        "emergency_eligibility": dict(
            Counter(
                record["services"]["emergency"]["eligibility"] for record in records
            )
        ),
        "publication_restrictions": dict(
            Counter(flag for row in records for flag in row["publication"]["reasons"])
        ),
    }


def run(
    campus: Path,
    inputs: Path,
    pins: dict,
    federal: list[Observation],
    state: list[Observation],
    inventory: list[dict],
    *,
    online: bool,
    registry: dict[str, str],
    verified_pilot_plan: Path | None = None,
) -> Path:
    combined = [*federal, *state]
    mixed = reconcile(combined)
    federal_only = reconcile(federal)
    selection, malformed, frozen = _plan(
        campus, mixed.candidates, mixed.unsupported_addresses, inventory, pins
    )
    if verified_pilot_plan is not None and frozen.name != verified_pilot_plan.name:
        raise PipelineError(
            "The independently reviewed pilot plan differs from the generated selection."
        )
    state_outline = read_polygons(inputs / "texas-state.json", 1)["48"]
    counties = read_polygons(inputs / "texas-counties.json", 254)
    places, zctas = read_representatives(inputs / "places.txt", inputs / "zctas.zip")
    geography = Geography(state_outline, counties, places, zctas)
    references = []
    for name in ("dshs-general.json", "dshs-psychiatric.json"):
        pin = pins["artifacts"][name]
        references.extend(read_references(inputs / name, pin["sha256"], pin["records"]))
    reference_by_address = reference_lookup(references)
    cache = safe_directory(campus, "geocoding")
    pilot_addresses = [
        candidate.address
        for candidate in mixed.candidates
        if candidate.key in selection
    ]
    geocodes, receipts = _geocode_addresses(cache, pilot_addresses, online)
    repeated = duplicate_points(geocodes)
    pilot_assessments = {
        candidate.key: classify(
            candidate, geocodes, geography, reference_by_address, repeated
        )
        for candidate in mixed.candidates
        if candidate.key in selection
    }
    pilot = measure(selection, malformed, pilot_assessments)
    accepted = pilot["accepted_for_address_level_expansion"]
    if accepted:
        remaining = [
            candidate.address
            for candidate in mixed.candidates
            if candidate.federal_address
            and request_id(candidate.address) not in geocodes
        ]
        extra_results, extra_receipts = _geocode_addresses(cache, remaining, online)
        geocodes.update(extra_results)
        receipts.extend(extra_receipts)
        repeated = duplicate_points(geocodes)
    adjudicated = {
        candidate.key: classify(
            candidate, geocodes, geography, reference_by_address, repeated
        )
        for candidate in mixed.candidates
    }
    federal_geography = {
        candidate.key: classify(candidate, geocodes, geography, {}, repeated)
        for candidate in federal_only.candidates
    }
    mixed_rows = _candidate_rows(
        mixed.candidates, adjudicated, "federal_plus_state", registry, accepted
    )
    federal_rows = _candidate_rows(
        federal_only.candidates, federal_geography, "federal_only", registry, accepted
    )
    resolved = [row for row in mixed_rows if row["identity"] == "verified_campus"]
    unresolved = [row for row in mixed_rows if row["identity"] != "verified_campus"]
    public = [
        {
            key: row[key]
            for key in (
                "campus_id",
                "name",
                "address",
                "coordinate",
                "coordinate_crs",
                "classification_values",
                "reporting_dates",
                "source_ids",
            )
        }
        for row in federal_rows
        if row["publication"]["eligible"]
    ]
    historical = [
        row
        for row in inventory
        if row["certification_status"]["value"] != "active_provider_code"
    ]
    state_ids = index_by(state, "license_id")
    state_ccns = index_by(state, "ccn")
    pos_ids = {
        item.ccn
        for item in federal
        if item.source == POS_SOURCE and item.ccn is not None
    }
    reviews = phase2a_review(inventory, combined, mixed)
    mixed_by_key = {row["candidate_key"]: row for row in mixed_rows}
    for review in reviews:
        row = mixed_by_key.get(review["candidate_key"])
        review["post_geocoding_identity"] = row["identity"] if row else None
        review["geographic_quality"] = row["geography"]["quality"] if row else None
    historical_events = [
        {
            "source_ref": item.ref,
            "provider_id": item.ccn,
            "type": "cms_program_termination_reported"
            if item.program_status == "terminated_provider_code"
            else "cms_program_status_requires_review",
            "effective_on": item.effective,
            "source_as_of": item.as_of,
            "physical_closure_or_conversion_status": "unverified",
        }
        for item in federal
        if item.source == POS_SOURCE and not item.contemporary
    ]
    summary = {
        "schema_version": SCHEMA_VERSION,
        "observation_dates": {
            source: sorted({item.as_of for item in combined if item.source == source})
            for source in sorted({item.source for item in combined})
        },
        "pos_observations_preserved": len(inventory),
        "pos_terminated_program_observations": sum(
            row["certification_status"]["value"] == "terminated_provider_code"
            for row in historical
        ),
        "pos_other_noncontemporary_observations": sum(
            row["certification_status"]["value"] != "terminated_provider_code"
            for row in historical
        ),
        "hhsc_observations": len(state),
        "hhsc_distinct_licenses": len(state_ids),
        "hhsc_repeated_license_groups": sum(
            len(group) > 1 for group in state_ids.values()
        ),
        "hhsc_distinct_valid_ccns": len(state_ccns),
        "hhsc_repeated_valid_ccns": sum(
            len(group) > 1 for group in state_ccns.values()
        ),
        "hhsc_pos_overlap_ccns": len(state_ccns.keys() & pos_ids),
        "hhsc_only_ccns": len(state_ccns.keys() - pos_ids),
        "phase2a_review_observations": len(reviews),
        "phase2a_review_reasons": dict(
            Counter(reason for item in reviews for reason in item["reasons"])
        ),
        "phase2a_review_outcomes": dict(Counter(item["outcome"] for item in reviews)),
        "phase2a_targets_by_reason": {
            reason: dict(
                Counter(
                    item["post_geocoding_identity"] or item["outcome"]
                    for item in reviews
                    if reason in item["reasons"]
                )
            )
            for reason in sorted(
                {reason for item in reviews for reason in item["reasons"]}
            )
        },
        "federal_only": _summarize(federal, federal_only, federal_rows),
        "federal_plus_state": _summarize(combined, mixed, mixed_rows),
        "pilot": pilot,
        "reference_positions_structurally_valid": len(references),
        "distinct_federal_addresses_submitted": len(geocodes),
        "public_review_candidates": len(public),
    }
    ledger = mixed.decisions + [
        {
            "candidate_key": row["candidate_key"],
            "method": "post_geocoding_adjudication",
            "identity": row["identity"],
            "campus_id": row["campus_id"],
            "evidence_refs": row["evidence_refs"],
            "as_of_by_ref": row["reporting_dates"],
            "geographic_flags": row["geography"]["flags"],
            "review": "campus_site_supported_operational_status_pending"
            if row["campus_id"]
            else "resolve_remaining_evidence",
        }
        for row in mixed_rows
        if row["geography"]["census"] is not None
    ]
    anchors = {
        **registry,
        **{row["campus_anchor"]: row["campus_id"] for row in resolved},
    }
    payloads = {
        "candidate_campuses.json": {
            "schema_version": SCHEMA_VERSION,
            "classification": "restricted_local",
            "records": mixed_rows,
        },
        "resolved_campuses.json": resolved,
        "unresolved_identities.json": unresolved,
        "unsupported_addresses.json": [
            asdict(item) for item in mixed.unsupported_addresses
        ],
        "federal_only_candidates.json": federal_rows,
        "historical_provider_observations.json": historical,
        "historical_events.json": historical_events,
        "source_observations.json": [asdict(item) for item in combined],
        "reconciliation_ledger.json": ledger,
        "phase2a_review_cases.json": reviews,
        "rejected_geography.json": [
            row
            for row in mixed_rows
            if row["geography"]["census"]
            and not row["geography"]["spatial_screen_passed"]
        ],
        "service_eligibility_exclusions.json": [
            {
                "candidate_key": row["candidate_key"],
                "campus_id": row["campus_id"],
                "services": row["services"],
            }
            for row in mixed_rows
            if any(
                row["services"][service]["eligibility"] != "eligible"
                for service in ("acute_inpatient", "emergency")
            )
        ],
        "publication_restrictions.json": [
            {
                "candidate_key": row["candidate_key"],
                "scope": row["scope"],
                **row["publication"],
            }
            for row in [*mixed_rows, *federal_rows]
            if not row["publication"]["eligible"]
        ],
        "public_review_export.json": {
            "schema_version": SCHEMA_VERSION,
            "records": public,
        },
        "campus_registry.json": {"schema_version": SCHEMA_VERSION, "anchors": anchors},
        "pilot_geographic_checks.json": {
            "summary": pilot,
            "assessments": pilot_assessments,
        },
        "provenance.json": {
            "schema_version": SCHEMA_VERSION,
            "phase2a_snapshot": BASELINE,
            "protocol": PROTOCOL_VERSION,
            "pilot_plan": frozen.name,
            "inputs": pins["artifacts"],
            "census_batches": receipts,
        },
        "quality.json": summary,
    }
    return _save_bundle(
        safe_directory(campus, "normalized"), payloads, _report(summary)
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=DEFAULT_WORKSPACE)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("acquire", help="Download and verify locked Phase 2B inputs.")
    commands.add_parser(
        "prepare", help="Generate the frozen sampling plan without sending addresses."
    )
    analyze = commands.add_parser(
        "run", help="Reconcile, geocode, validate and write the local campus inventory."
    )
    analyze.add_argument(
        "--online",
        action="store_true",
        help="Submit unmatched cached batches to the Census API.",
    )
    analyze.add_argument(
        "--pilot-plan", type=Path, help="Require the reviewed pilot plan snapshot ID."
    )
    analyze.add_argument(
        "--registry",
        type=Path,
        help="Load prior, manually reviewed persistent campus anchors.",
    )
    args = parser.parse_args(argv)
    if args.command == "run" and args.online and args.pilot_plan is None:
        parser.error(
            "Online geocoding requires --pilot-plan. Run prepare first to freeze the sample."
        )
    try:
        workspace = args.workspace.resolve()
        if args.workspace.is_symlink() or (
            workspace.is_relative_to(REPOSITORY)
            and not workspace.is_relative_to(DEFAULT_WORKSPACE)
        ):
            raise PipelineError(
                "Use .hospital-data inside the checkout, or an external local workspace."
            )
        pins = read_pins()
        inputs = input_directory(workspace)
        campus = inputs.parent
        if args.command == "acquire":
            acquire(inputs, pins)
            print(f"Verified all Phase 2B input pins in {inputs}")
            return 0
        for name, pin in pins["artifacts"].items():
            verify_pin(inputs / name, pin)
        federal, inventory = read_federal(workspace)
        state = read_hhsc(
            inputs / "hhsc-nov16.xlsx", pins["artifacts"]["hhsc-nov16.xlsx"]
        )
        if args.command == "prepare":
            candidates = reconcile([*federal, *state])
            selected, malformed, frozen = _plan(
                campus,
                candidates.candidates,
                candidates.unsupported_addresses,
                inventory,
                pins,
            )
            print(
                f"Frozen pilot: {len(selected)} proposed submissions, {len(malformed)} withheld address cases in {frozen}"
            )
            return 0
        prior = (
            json.loads(args.registry.read_text(encoding="utf-8"))["anchors"]
            if args.registry
            else {}
        )
        destination = run(
            campus,
            inputs,
            pins,
            federal,
            state,
            inventory,
            online=args.online,
            registry=prior,
            verified_pilot_plan=args.pilot_plan,
        )
        print(f"Phase 2B snapshot: {destination}")
        return 0
    except (
        PipelineError,
        OSError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
        BadZipFile,
    ) as error:
        print(f"HospitalScope Phase 2B: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
