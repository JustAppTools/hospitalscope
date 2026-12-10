"""Enforce distinct provider, location, campus and service evidence levels."""

from datetime import date
from urllib.parse import urlsplit

from ..phase2b.geocode import BENCHMARK, ENDPOINT, VINTAGE, request_id
from ..phase2b.geography import NAD83, Geography, distance_m, global_point
from ..phase2b.model import CARE_SOURCE, POS_SOURCE
from ..phase2b.reconcile import Candidate, registered_id
from ..phase2b.services import evaluate
from ..sources import PipelineError
from .pilot import dual_federal_evidence


def public_locations(
    assessments: list[dict], receipts: list[dict], accepted: bool
) -> list[dict]:
    if not accepted:
        return []
    if len(receipts) != 1 or (
        receipts[0].get("endpoint"),
        receipts[0].get("benchmark"),
        receipts[0].get("vintage"),
        receipts[0].get("crs"),
    ) != (ENDPOINT, BENCHMARK, VINTAGE, NAD83):
        raise PipelineError(
            "The public coordinate projection needs a verified Census batch receipt."
        )
    receipt = receipts[0]
    public = []
    for row in assessments:
        census = row["census"]
        references = sorted(set(row["federal_refs"]))
        sources = {reference.split(":")[0] for reference in references}
        if sources - {POS_SOURCE, CARE_SOURCE}:
            raise PipelineError("Non-federal reference in public location projection.")
        if (
            not row["federal_address_agreement"]
            or row["federal_identity_conflict"]
            or not row["baseline_passed"]
            or not row["revised_census_passed"]
            or row["baseline_flags"]
            or census is None
            or census["status"] != "match"
            or (census["match_type"] or "").casefold() != "exact"
            or sources != {POS_SOURCE, CARE_SOURCE}
        ):
            continue
        if (
            census["crs"] != NAD83
            or census["point"] is None
            or global_point(*census["point"]) is None
        ):
            raise PipelineError("Unexpected public location coordinate or CRS.")
        # The shared validation gate uses aggregate pilot performance. Published values
        # and row selection below use only CMS and the Census observation.
        public.append(
            {
                "provider_observation_ids": references,
                "coordinate": census["point"],
                "crs": NAD83,
                "confidence": "exact_address_street_interpolation",
                "field_provenance": {
                    "provider_observation_ids": references,
                    "coordinate": {
                        "source_id": "census_geocoder",
                        "endpoint": ENDPOINT,
                        "benchmark": BENCHMARK,
                        "vintage": VINTAGE,
                        "request_id": census["request_id"],
                        "response_sha256": receipt["response_sha256"],
                        "retrieved_at_utc": receipt["retrieved_at_utc"],
                    },
                    "crs": {"source_id": "census_geocoder", "input_field": "EPSG:4269"},
                    "confidence": {
                        "sources": [
                            "census_geocoder",
                            "census_tiger",
                            "census_gazetteer",
                            *sorted(sources),
                        ],
                        "method": "exact_federal_agreement_and_address_spatial_screen",
                    },
                },
            }
        )
    return public


def evaluate_levels(
    candidate: Candidate,
    assessment: dict,
    *,
    verification: dict | None = None,
    geography: Geography | None = None,
    operation: dict | None = None,
) -> dict:
    age = max(item.as_of for item in candidate.evidence)
    independent_point = None
    reviewed = None
    if verification is not None:
        origin = urlsplit(verification["source_url"])
        try:
            inspected_on = date.fromisoformat(verification["reviewed_on"])
            observed_on = date.fromisoformat(verification["observed_on"])
        except ValueError as error:
            raise PipelineError(
                "Invalid date in the reviewed campus evidence."
            ) from error
        if (
            origin.scheme != "https"
            or not origin.hostname
            or not origin.hostname.endswith((".gov", ".mil"))
            or not verification.get("source_ref")
            or verification.get("source_basis")
            not in {"official_site_survey", "official_premises_geometry"}
            or verification.get("provider_id") not in candidate.ccn_ids
            or verification.get("request_id") != request_id(candidate.address)
            or not observed_on <= inspected_on
            or (age - observed_on).days > 730
            or (observed_on - age).days > 365
        ):
            raise PipelineError(
                "Campus evidence requires reviewed, dated and independent government premises evidence for the same address and CCN."
            )
        if verification.get("crs") != NAD83 or geography is None:
            raise PipelineError(
                "Reviewed authority must supply an explicit NAD83 point and pass geographic checks."
            )
        point = global_point(*verification["coordinate"])
        if (
            point is None
            or geography.validate(candidate.address, point, candidate.county_ids, None)[
                0
            ]
        ):
            raise PipelineError(
                "Reviewed authoritative campus coordinate failed geographic checks."
            )
        response = assessment["census"] or {}
        locator_point = response.get("point")
        if (
            dual_federal_evidence(candidate)
            and not assessment["federal_identity_conflict"]
            and assessment["baseline_passed"]
            and locator_point
            and distance_m(point, tuple(locator_point)) <= 200
        ):
            reviewed, independent_point = verification, point
    independent = independent_point is not None
    operation_fields = {}
    if operation is not None:
        observed = date.fromisoformat(operation["observed_on"])
        reviewed_on = date.fromisoformat(operation["reviewed_on"])
        origin = urlsplit(operation["source_url"])
        if (
            operation.get("request_id") != request_id(candidate.address)
            or operation.get("status")
            not in {"verified_operating", "verified_nonoperating", "conflicting"}
            or not operation.get("source_ref")
            or origin.scheme != "https"
            or not origin.hostname
            or not observed <= reviewed_on
            or (age - observed).days > 365
            or (observed - age).days > 365
        ):
            raise PipelineError(
                "Operating evidence must identify the site and contain a current, reviewed source and decision."
            )
        operation_fields = {
            "operation": operation["status"],
            "operation_as_of": observed,
            "operation_evidence": operation["source_ref"],
            "public_access_verified": operation.get("general_public_access_verified")
            is True,
        }
    service = evaluate(
        candidate,
        campus_verified=independent,
        geographic_eligible=independent,
        **operation_fields,
    )
    eligible_services = [
        name
        for name in ("acute_inpatient", "emergency")
        if service[name]["eligibility"] == "eligible"
    ]
    reasons = []
    if not independent:
        reasons.append("authoritative_premises_evidence_missing_or_unconfirmed")
    if not assessment["federal_address_agreement"]:
        reasons.append("same_ccn_and_address_not_confirmed_in_both_cms_sources")
    if assessment["federal_identity_conflict"]:
        reasons.append("unresolved_provider_conflict")
    if not assessment["revised_census_passed"]:
        reasons.append("census_location_not_supported")
    return {
        "candidate_key": candidate.key,
        "federal_refs": assessment["federal_refs"],
        "independently_corroborated": independent,
        "campus_id": registered_id(reviewed["source_ref"], {}) if reviewed else None,
        "campus_coordinate": independent_point,
        "crs": NAD83 if independent else None,
        "site_evidence": reviewed,
        "operational_evidence": operation,
        "eligible_services": eligible_services,
        "service_assessment": service,
        "review_reasons": reasons,
    }
