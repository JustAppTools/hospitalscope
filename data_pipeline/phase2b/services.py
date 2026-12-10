"""Separate eligibility from licensure, identity, geography, and reported operation."""

from datetime import date

from .model import CARE_SOURCE, FEDERAL, POS_SOURCE
from .reconcile import Candidate

_INPATIENT_CLASSES = {"general_acute_short_term", "critical_access"}
_DEDICATED_CLASSES = {
    "long_term",
    "psychiatric",
    "childrens_psychiatric",
    "rehabilitation",
    "childrens",
    "religious_nonmedical",
    "transplant_specialty",
    "distinct_part_psychiatric",
}
_DEDICATED_CARE_TYPES = {
    "Psychiatric",
    "Childrens",
    "Long-term",
    "Dedicated Cancer Care",
}
_RESTRICTED = {
    "Acute Care - Veterans Administration",
    "Acute Care - Department of Defense",
}
_PUBLISHABLE = FEDERAL | {"census_geocoder", "census_tiger", "census_gazetteer"}


def evaluate(
    candidate: Candidate,
    *,
    operation: str = "unverified",
    operation_as_of: date | None = None,
    operation_evidence: str | None = None,
    campus_verified: bool = False,
    geographic_eligible: bool = False,
    public_access_verified: bool = False,
) -> dict:
    """Evaluate separate services from documented evidence on the same site."""
    pos = [item for item in candidate.evidence if item.source == POS_SOURCE]
    care = [item for item in candidate.evidence if item.source == CARE_SOURCE]
    classes = {item.classification for item in pos if item.classification}
    care_types = {item.service_class for item in care if item.service_class}
    emergency_claims = {item.emergency for item in care if item.emergency is not None}
    # Provider class and ED coverage are different types of evidence.
    inpatient_claims = set()
    if classes & _INPATIENT_CLASSES or care_types & {
        "Acute Care Hospitals",
        "Critical Access Hospitals",
    }:
        inpatient_claims.add(True)
    if "rural_emergency" in classes or "Rural Emergency Hospital" in care_types:
        inpatient_claims.add(False)
    dedicated = bool(classes & _DEDICATED_CLASSES or care_types & _DEDICATED_CARE_TYPES)
    if dedicated:
        inpatient_claims.add(False)

    dated_operation = operation_as_of is not None and bool(operation_evidence)
    restricted_population = (
        bool(care_types & _RESTRICTED) and not public_access_verified
    )
    medicaid_only_reporting = bool(pos) and all(
        item.participation == "medicaid_only" for item in pos
    )

    def result(claims: set[bool], *, inpatient: bool) -> dict:
        reasons = []
        if len(claims) == 2 or (dated_operation and operation == "conflicting"):
            evidence = outcome = "conflicting"
            reasons.append("conflicting_service_or_operating_evidence")
        elif restricted_population:
            evidence, outcome = "negative", "ineligible"
            reasons.append("restricted_population")
        elif dated_operation and operation == "verified_nonoperating":
            evidence, outcome = "negative", "ineligible"
            reasons.append("dated_nonoperating_evidence")
        elif claims == {False}:
            evidence = "negative"
            outcome = "ineligible" if campus_verified else "unknown"
            reasons.append(
                "reported_incompatible_inpatient_class"
                if inpatient
                else "reported_no_emergency_service"
            )
        elif claims == {True}:
            evidence = "positive"
            outcome = "eligible"
            if not dated_operation or operation != "verified_operating":
                reasons.append("operational_status_unverified")
            if not campus_verified:
                reasons.append("campus_identity_unresolved")
            if not geographic_eligible:
                reasons.append("coordinate_quality_insufficient")
            if not public_access_verified and (
                medicaid_only_reporting or (dedicated and not inpatient)
            ):
                reasons.append("general_public_access_unverified")
            if reasons:
                outcome = "unknown"
        else:
            evidence = outcome = "unknown"
            reasons.append("missing_service_evidence")
        return {"evidence": evidence, "eligibility": outcome, "reasons": reasons}

    return {
        "operational_status": operation if dated_operation else "unverified",
        "operational_as_of": operation_as_of.isoformat() if dated_operation else None,
        "operational_evidence": operation_evidence if dated_operation else None,
        "acute_inpatient": result(inpatient_claims, inpatient=True),
        "emergency": result(emergency_claims, inpatient=False),
    }


def publication_reasons(record: dict, *, pilot_accepted: bool) -> list[str]:
    reasons = []
    sources = set(record["source_ids"])
    if not sources or not sources <= _PUBLISHABLE or record["scope"] != "federal_only":
        reasons.append("restricted_or_unreviewed_source")
    if not record["campus_id"] or record["identity"] != "verified_campus":
        reasons.append("campus_identity_unverified")
    if record["geography"]["quality"] != "independently_supported_campus_location":
        reasons.append("geography_not_independently_supported")
    if record["services"]["operational_status"] != "verified_operating":
        reasons.append("operation_unverified_for_public_candidate")
    if not pilot_accepted:
        reasons.append("pilot_acceptance_not_met")
    return reasons
