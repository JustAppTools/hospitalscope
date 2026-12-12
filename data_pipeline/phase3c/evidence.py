"""Prospectively dated premises, service, and publication decisions."""

import json
import math
from dataclasses import dataclass
from datetime import date
from typing import Literal
from urllib.parse import urlsplit

from ..records import ccn
from .hrsa import PROTOCOL
from .proximity import SERVICES, Campus, Point, Service, nonnegative

Kind = Literal[
    "identity",
    "premises",
    "premises_crosscheck",
    "operating",
    "public_access",
    "service",
]
KINDS = {
    "identity",
    "premises",
    "premises_crosscheck",
    "operating",
    "public_access",
    "service",
}


@dataclass(frozen=True)
class Claim:
    kind: Kind
    campus_ref: str
    url: str
    organization: str
    lineage: str
    effective: date | None
    retrieved: date
    rights: Literal["cleared", "unresolved", "restricted"]
    supports: bool = True
    through: date | None = None
    service: Service | None = None
    subject: str | None = None
    authority: Literal["official_premises", "other"] = "other"

    def __post_init__(self):
        url = urlsplit(self.url)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or not self.campus_ref.strip()
            or not self.organization.strip()
            or not self.lineage.strip()
            or self.kind not in KINDS
            or self.rights not in {"cleared", "unresolved", "restricted"}
            or type(self.supports) is not bool
            or (self.service is not None and self.service not in SERVICES)
            or (self.kind == "service" and self.service is None)
            or (
                self.service is not None
                and self.kind not in {"service", "public_access"}
            )
            or (
                self.through is not None
                and (self.effective is None or self.through < self.effective)
            )
            or (self.effective is not None and self.effective > self.retrieved)
            or self.authority not in {"official_premises", "other"}
        ):
            raise ValueError("Invalid campus evidence provenance or effective period")


@dataclass(frozen=True)
class Position:
    point: Point
    uncertainty_m: float
    point_definition: str
    premise_claim: Claim

    def __post_init__(self):
        if (
            type(self.uncertainty_m) not in (float, int)
            or not math.isfinite(self.uncertainty_m)
            or self.uncertainty_m < 0
            or self.point_definition
            not in {"service_entrance", "occupied_hospital_building"}
            or self.premise_claim.kind != "premises"
        ):
            raise ValueError("Invalid documented campus position")


@dataclass(frozen=True)
class PremisesCheck:
    claim: Claim
    offset_m: float
    uncertainty_m: float

    def __post_init__(self):
        if self.claim.kind != "premises_crosscheck" or not all(
            nonnegative(value) for value in (self.offset_m, self.uncertainty_m)
        ):
            raise ValueError("Invalid independent premises cross-check")


def evaluate(
    campus_id: str,
    provider_id: str | None,
    provider_level1: bool,
    position: Position | None,
    claims: list[Claim],
    crosscheck: PremisesCheck | None = None,
) -> tuple[dict, Campus | None]:
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    as_of = date.fromisoformat(protocol["facility_evidence_as_of"])
    oldest = date.fromisoformat(protocol["oldest_positive_evidence"])
    if any(claim.campus_ref != campus_id for claim in claims):
        raise ValueError("Evidence must be campus-specific")
    if type(provider_level1) is not bool or (
        provider_level1
        and (provider_id is None or ccn(provider_id)["value"] != provider_id)
    ):
        raise ValueError("Level 1 requires a validated CMS provider identifier")

    def valid(claim: Claim) -> bool:
        return (
            claim.effective is not None
            and claim.effective <= as_of
            and (
                claim.through >= as_of
                if claim.through is not None
                else not claim.supports or claim.effective >= oldest
            )
        )

    def options(
        kind: Kind, service: Service | None = None, subject: str | None = None
    ) -> list[Claim]:
        relevant = [
            claim
            for claim in claims
            if claim.kind == kind
            and claim.service == service
            and (subject is None or claim.subject == subject)
            and valid(claim)
        ]
        return relevant if all(claim.supports for claim in relevant) else []

    premises = (
        position.premise_claim
        if position is not None
        and position.premise_claim in options("premises")
        and position.premise_claim.authority == "official_premises"
        and position.uncertainty_m <= protocol["maximum_campus_uncertainty_m"]
        else None
    )
    geographic = bool(provider_level1 and premises and premises.rights == "cleared")
    identity = [
        claim
        for claim in options("identity", subject=provider_id)
        if provider_id
        and premises
        and claim.lineage != premises.lineage
        and claim.rights == "cleared"
    ]
    independent = (
        premises
        and crosscheck
        and crosscheck.claim in options("premises_crosscheck")
        and crosscheck.claim.lineage != premises.lineage
        and crosscheck.claim.organization != premises.organization
        and crosscheck.claim.rights == "cleared"
        and crosscheck.offset_m + crosscheck.uncertainty_m <= position.uncertainty_m
    )
    corroborated = bool(geographic and identity and independent)
    operating = any(claim.rights == "cleared" for claim in options("operating"))
    general_restriction = any(
        claim.kind == "public_access"
        and claim.service is None
        and not claim.supports
        and valid(claim)
        for claim in claims
    )
    public = {
        service: not general_restriction
        and any(
            claim.rights == "cleared" for claim in options("public_access", service)
        )
        for service in SERVICES
    }
    service_support = {
        service: any(claim.rights == "cleared" for claim in options("service", service))
        for service in SERVICES
    }
    approved = frozenset(
        service
        for service, passes in service_support.items()
        if corroborated and operating and public[service] and passes
    )
    campus = (
        Campus(campus_id, position.point, position.uncertainty_m / 1000, approved)
        if approved
        else None
    )
    return (
        {
            "provider_level_1": provider_level1,
            "geography_level_2": geographic,
            "campus_level_3": corroborated,
            "service_level_4": sorted(approved),
            "dated_operation_usable": operating,
            "dated_public_access_usable": public,
            "dated_service_usable": service_support,
        },
        campus,
    )


def publication_gate(
    *,
    observed: bool,
    facility_evidence_approved: bool,
    population_evidence_approved: bool,
    field_provenance_complete: bool,
    versions_frozen: bool,
    rights_and_attribution_cleared: bool,
    coverage_validated: bool,
    calculations_validated: bool,
    reproducible: bool,
    content_digests_verified: bool,
) -> dict:
    checks = locals()
    if any(type(value) is not bool for value in checks.values()):
        raise ValueError("Publication checks require explicit boolean decisions")
    return {
        "approved": all(checks.values()),
        "unmet": [name for name, passed in checks.items() if not passed],
    }
