"""Reconcile address evidence without treating identifiers as physical campuses."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID, uuid5

from .model import (
    CARE_SOURCE,
    FEDERAL,
    HHSC_SOURCE,
    POS_SOURCE,
    Address,
    Observation,
    clean_label,
)

CAMPUS_NAMESPACE = UUID("2a480b4d-cb46-4ae1-b20b-9eb39c0903ea")


def index_by(
    observations: Iterable[Observation], key: str
) -> dict[str, list[Observation]]:
    groups = defaultdict(list)
    for item in observations:
        identifier = getattr(item, key)
        if identifier:
            groups[identifier].append(item)
    return dict(groups)


@dataclass(frozen=True)
class Candidate:
    address: Address
    evidence: tuple[Observation, ...]
    ccn_ids: tuple[str, ...]
    license_ids: tuple[str, ...]
    identity: str
    flags: tuple[str, ...]
    campus_anchor: str | None

    @property
    def key(self) -> str:
        return self.address.work_key

    @property
    def federal_address(self) -> bool:
        return any(item.source in FEDERAL for item in self.evidence)

    @property
    def sources(self) -> set[str]:
        return {item.source for item in self.evidence}

    @property
    def county_ids(self) -> set[str]:
        return {item.county for item in self.evidence if item.county is not None}

    @property
    def classes(self) -> set[str]:
        return {
            item.classification
            for item in self.evidence
            if item.classification is not None
        }


@dataclass
class Reconciliation:
    candidates: list[Candidate]
    decisions: list[dict]
    unsupported_addresses: list[Observation]
    provider_locations: dict[str, set[str]]
    license_locations: dict[str, set[str]]


def registered_id(anchor: str, registry: dict[str, str]) -> str:
    """Use the first immutable evidence reference, or a reviewed registry alias."""
    if anchor in registry:
        identifier = UUID(registry[anchor])
    else:
        identifier = uuid5(CAMPUS_NAMESPACE, anchor)
    return str(identifier)


def _locations(groups: dict[str, list[Observation]]) -> dict[str, set[str]]:
    return {
        key: {
            address.work_key for item in items if (address := item.address) is not None
        }
        for key, items in groups.items()
    }


def reconcile(observations: list[Observation]) -> Reconciliation:
    current = [item for item in observations if item.contemporary]
    pos_by_ccn = index_by(
        (item for item in observations if item.source == POS_SOURCE), "ccn"
    )
    provider_groups = index_by(current, "ccn")
    license_groups = index_by(current, "license_id")
    provider_locations, license_locations = (
        _locations(provider_groups),
        _locations(license_groups),
    )
    address_groups: dict[Address, list[Observation]] = defaultdict(list)
    unsupported = []
    for item in current:
        address = item.address
        if address is not None:
            address_groups[address].append(item)
        else:
            unsupported.append(item)

    candidates = []
    decisions = []
    for address, items in sorted(address_groups.items()):
        evidence = tuple(sorted(items, key=lambda item: item.ref))
        providers = tuple(sorted(index_by(evidence, "ccn")))
        licenses = tuple(sorted(index_by(evidence, "license_id")))
        state = [
            item for item in evidence if item.source == HHSC_SOURCE and item.license_id
        ]
        federal = [item for item in evidence if item.source in FEDERAL]
        agreeing = [
            item
            for item in state
            if item.ccn and any(fed.ccn == item.ccn for fed in federal)
        ]
        flags = []
        if any(len(provider_locations[key]) > 1 for key in providers):
            flags.append("provider_multiple_source_addresses")
        if any(len(license_locations[key]) > 1 for key in licenses):
            flags.append("license_multiple_source_addresses")
        if any(
            item.source == HHSC_SOURCE and item.license_id is None for item in evidence
        ):
            flags.append("state_license_identifier_missing")
        anchor = None
        if len(providers) > 1 or len(licenses) > 1:
            identity = "conflicting_identifier_evidence"
        elif agreeing:
            identity = "corroborated_site"
            # Names, addresses and coordinates can all change. Only immutable
            # references are eligible identity seeds. If refreshed, retain the old ID through review.
            anchor = agreeing[0].ref
            if len({clean_label(item.name) for item in evidence}) > 1:
                flags.append("different_reported_names")
        elif (
            "provider_multiple_source_addresses" in flags
            or "license_multiple_source_addresses" in flags
        ):
            identity = "multiple_possible_campuses"
        elif (
            providers
            and len({item.source for item in evidence if item.ccn == providers[0]}) > 1
        ):
            identity = "provider_relationship_site_unverified"
        elif len(evidence) > 1:
            identity = "candidate_match"
        else:
            identity = "unmatched_site_observation"
        candidate = Candidate(
            address, evidence, providers, licenses, identity, tuple(flags), anchor
        )
        candidates.append(candidate)
        decisions.append(
            {
                "candidate_key": candidate.key,
                "method": "exact_physical_address_and_exact_ccn_if_present",
                "evidence_refs": [item.ref for item in evidence],
                "as_of_by_ref": {item.ref: item.as_of.isoformat() for item in evidence},
                "provider_ids": providers,
                "license_ids": licenses,
                "identity": identity,
                "flags": flags,
                "review": "verify_coordinate_and_operation"
                if anchor
                else "adjudicate_site_identity",
            }
        )

    unsupported.sort(key=lambda item: item.ref)
    for item in unsupported:
        decisions.append(
            {
                "method": "physical_address_screen",
                "evidence_refs": [item.ref],
                "as_of_by_ref": {item.ref: item.as_of.isoformat()},
                "identity": "insufficient_address_evidence",
                "review": "obtain_a_physical_address",
            }
        )
    for ccn, items in sorted(provider_groups.items()):
        scope = {item.source for item in items}
        state = [
            item for item in items if item.source == HHSC_SOURCE and item.license_id
        ]
        federal = [item for item in items if item.source in FEDERAL]
        if state and federal:
            decisions.append(
                {
                    "method": "exact_ccn_provider_link",
                    "ccn": ccn,
                    "license_ids": sorted(index_by(state, "license_id")),
                    "evidence_refs": sorted(item.ref for item in items),
                    "as_of_by_ref": {
                        item.ref: item.as_of.isoformat() for item in items
                    },
                    "identity": "provider_relationship_site_unverified",
                    "flags": ["multiple_source_addresses"]
                    if len(provider_locations[ccn]) > 1
                    else [],
                    "review": "use_site_decisions_for_campus_identity",
                }
            )
        if CARE_SOURCE in scope and ccn not in pos_by_ccn:
            decisions.append(
                {
                    "method": "exact_ccn_provider_link",
                    "ccn": ccn,
                    "evidence_refs": sorted(item.ref for item in items),
                    "as_of_by_ref": {
                        item.ref: item.as_of.isoformat() for item in items
                    },
                    "identity": "unmatched_contemporary_provider",
                    "review": "check_coverage_and_status",
                }
            )
        elif CARE_SOURCE in scope and POS_SOURCE not in scope:
            historical_refs = sorted(item.ref for item in pos_by_ccn[ccn])
            decisions.append(
                {
                    "method": "exact_ccn_temporal_link",
                    "ccn": ccn,
                    "evidence_refs": sorted(item.ref for item in items),
                    "historical_refs": historical_refs,
                    "identity": "historical_program_evidence_requires_review",
                    "review": "reconcile_reporting_periods_without_inferring_closure",
                }
            )
    return Reconciliation(
        candidates, decisions, unsupported, provider_locations, license_locations
    )


def phase2a_review(
    inventory: list[dict], observations: list[Observation], network: Reconciliation
) -> list[dict]:
    by_ref = {item.ref: item for item in observations}
    pos_keys = {
        item.ccn for item in observations if item.source == POS_SOURCE and item.ccn
    }
    targets = []
    for record in inventory:
        flags = set(record["flags"])
        review = sorted(
            flags & {"unverified_address", "cross_source_address_difference"}
        )
        if review:
            targets.append((by_ref[record["record_id"]], review))
    for item in observations:
        if item.source == CARE_SOURCE and item.ccn and item.ccn not in pos_keys:
            targets.append((item, ["care_without_pos_counterpart"]))
    by_address = {candidate.address: candidate for candidate in network.candidates}
    all_by_ccn = index_by(observations, "ccn")
    results = []
    for item, reasons in sorted(targets, key=lambda target: target[0].ref):
        shared_address = by_address.get(item.address)
        candidate = shared_address if item.contemporary else None
        same_identifier = all_by_ccn.get(item.ccn or "", [])
        state_refs = sorted(
            ob.ref for ob in same_identifier if ob.source == HHSC_SOURCE
        )
        results.append(
            {
                "source_ref": item.ref,
                "reasons": reasons,
                "input_address_supported": item.address is not None,
                "period_role": "contemporary_candidate"
                if item.contemporary
                else "historical_or_conflicting_program_evidence",
                "same_ccn_state_refs": state_refs,
                "candidate_key": candidate.key if candidate else None,
                "historical_address_overlap_candidate_key": shared_address.key
                if shared_address and not item.contemporary
                else None,
                "outcome": candidate.identity
                if candidate
                else "requires_historical_or_address_review",
            }
        )
    return results


def counts(observations: list[Observation], network: Reconciliation) -> dict:
    return {
        "observations_by_source": dict(Counter(item.source for item in observations)),
        "contemporary_evidence_by_source": dict(
            Counter(item.source for item in observations if item.contemporary)
        ),
        "address_candidates": len(network.candidates),
        "unsupported_contemporary_address_observations": len(
            network.unsupported_addresses
        ),
        "identity_outcomes": dict(
            Counter(item.identity for item in network.candidates)
        ),
        "ledger_outcomes": dict(Counter(row["identity"] for row in network.decisions)),
        "exact_federal_state_provider_links": sum(
            row["method"] == "exact_ccn_provider_link" and "license_ids" in row
            for row in network.decisions
        ),
        "provider_keys_with_multiple_candidate_addresses": sum(
            len(values) > 1 for values in network.provider_locations.values()
        ),
        "license_keys_with_multiple_candidate_addresses": sum(
            len(values) > 1 for values in network.license_locations.values()
        ),
    }
