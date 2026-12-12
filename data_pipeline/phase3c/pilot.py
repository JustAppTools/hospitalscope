"""Summarize a locally reviewed regional candidate register and Census weights."""

import json
from collections import Counter
from datetime import date
from pathlib import Path

from shapely import union_all

from ..sources import PipelineError, file_digest, write_json
from .coverage import search_edge_bounds
from .evidence import Claim, evaluate, publication_gate
from .hrsa import PROTOCOL, canonical, digest, workspace
from .population import study_population
from .proximity import Coverage, assign, summarize
from .reconcile import census_counties


def source_scope(rows: list[dict]) -> dict:
    groups = {row["ccn"] for row in rows if row["ccn"]}
    historical = {
        row["ccn"]
        for row in rows
        if row["source"] == "pos" and row["status"] == "terminated_provider_code"
    }
    current_signals = {
        row["ccn"]
        for row in rows
        if row["source"] != "pos" or row["status"] == "active_provider_code"
    }
    return {
        "provider_ids": len(groups),
        "historical_only_provider_ids": len(historical - current_signals),
        "provider_ids_with_current_or_undated_signals": len(current_signals - {None}),
        "current_or_undated_signals_by_state": dict(
            Counter(
                next(row["state"] for row in rows if row["ccn"] == provider)
                for provider in current_signals - {None}
            )
        ),
        "provider_ids_with_multiple_normalized_addresses": sum(
            len(
                {
                    json.dumps(row["address"], sort_keys=True)
                    for row in rows
                    if row["ccn"] == provider and row["address"]
                }
            )
            > 1
            for provider in groups
        ),
    }


def reviewed_claims(
    register: Path,
    observations_file: Path,
) -> tuple[list[dict], dict]:
    review = json.loads(register.read_text(encoding="utf-8"))
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    if review.get("observations_sha256") != file_digest(
        observations_file
    ) or review.get("protocol_sha256") != digest(canonical(protocol)):
        raise PipelineError(
            "Campus reviews require their exact source observations and frozen protocol"
        )
    observations = json.loads(observations_file.read_text(encoding="utf-8"))
    receipts = review["sources"]
    expected = {row["ref"]: row for row in observations}
    adjudicated = set()
    decisions = []
    for row in sorted(review["candidates"], key=lambda item: item["campus_ref"]):
        references = row["observations"]
        identifier = row.get("ccn")
        if (
            len(references) != len(set(references))
            or adjudicated.intersection(references)
            or any(
                ref not in expected or expected[ref]["ccn"] != identifier
                for ref in references
            )
            or (
                row["provider_level_1"]
                and not any(
                    expected[ref]["source"] in {"pos", "care"}
                    and expected[ref]["name"].strip()
                    for ref in references
                )
            )
        ):
            raise PipelineError(
                "Campus review observation provenance differs from the source inventory"
            )
        adjudicated.update(references)
        claims = []
        for entry in row["claims"]:
            source = receipts[entry["source"]]
            if source.get("filename"):
                filename = source["filename"]
                if (
                    Path(filename).name != filename
                    or file_digest(register.parent / filename) != source["sha256"]
                ):
                    raise PipelineError(
                        "Candidate evidence source differs from the local receipt"
                    )
            claims.append(
                Claim(
                    kind=entry["kind"],
                    campus_ref=row["campus_ref"],
                    url=source["url"],
                    organization=source["organization"],
                    lineage=source["lineage"],
                    effective=date.fromisoformat(entry["effective"])
                    if entry.get("effective")
                    else None,
                    retrieved=date.fromisoformat(source["retrieved"]),
                    rights=source["rights"],
                    supports=entry.get("supports", True),
                    service=entry.get("service"),
                    subject=entry.get("subject"),
                    authority=entry.get("authority", "other"),
                    through=date.fromisoformat(entry["through"])
                    if entry.get("through")
                    else None,
                )
            )
        decision, campus = evaluate(
            row["campus_ref"],
            row.get("ccn"),
            row["provider_level_1"],
            None,
            claims,
        )
        if campus is not None:
            raise PipelineError(
                "This regional screening workflow expects no accepted position evidence"
            )
        decisions.append(
            {
                "campus_ref": row["campus_ref"],
                "disposition": row["disposition"],
                **decision,
            }
        )
    if (
        len(decisions) != len({row["campus_ref"] for row in decisions})
        or adjudicated != expected.keys()
    ):
        raise PipelineError("Repeated campus decision or untreated source observation")
    return decisions, dict(Counter(row["disposition"] for row in decisions))


def main() -> None:
    folder = workspace()
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    candidate_file = folder / "regional-candidate-observations.json"
    review = folder / "evidence" / "regional-review.json"
    decisions, dispositions = reviewed_claims(review, candidate_file)
    candidates = json.loads(candidate_file.read_text(encoding="utf-8"))
    population = study_population()
    excluded = sum(row.weight for row in population.exclusions)
    county_shapes, _, _ = census_counties(folder)
    thresholds = protocol["distance_thresholds_km"]
    edge_by_scope = {
        scope: search_edge_bounds(
            population.points,
            union_all([county_shapes[geoid] for geoid in counties]),
        )
        for scope, counties in {
            "study_counties_only": protocol["study_counties"],
            "texas_search_counties": [
                code for code in protocol["search_counties"] if code.startswith("48")
            ],
            "texas_and_oklahoma_search_counties": protocol["search_counties"],
        }.items()
    }
    geometry_only = {
        scope: {
            limit: sum(p.weight for p in population.points if edge[p.geoid] > limit)
            for limit in thresholds
        }
        for scope, edge in edge_by_scope.items()
    }
    results = {
        service: summarize(
            assign(
                population.points,
                [],
                service,
                Coverage(False, edge_by_scope["texas_and_oklahoma_search_counties"]),
            ),
            excluded,
            thresholds,
        )
        for service in ("acute_inpatient", "general_emergency")
    }
    gate = publication_gate(
        observed=True,
        facility_evidence_approved=False,
        population_evidence_approved=True,
        field_provenance_complete=False,
        versions_frozen=False,
        rights_and_attribution_cleared=False,
        coverage_validated=False,
        calculations_validated=False,
        reproducible=False,
        content_digests_verified=False,
    )
    write_json(
        folder / "regional-validation.json",
        {
            "population": population.totals(),
            "sources": source_scope(candidates),
            "local_review_sha256": file_digest(review),
            "reviewed": decisions,
            "dispositions": dispositions,
            "weight_with_geometry_bound_above_km": geometry_only,
            "coverage": results,
            "publication": gate,
        },
    )
    print(
        json.dumps(
            {
                "population": population.totals(),
                "sources": source_scope(candidates),
                "dispositions": dispositions,
                "weight_with_geometry_bound_above_km": geometry_only,
                "publication": gate,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
