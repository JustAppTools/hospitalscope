"""Prespecified held-out comparison of Census screening and alternative location evidence."""

import hashlib
import math
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from statistics import median

from ..phase2b.geocode import GeocodeResult, request_id
from ..phase2b.geography import Geography, distance_m, global_point
from ..phase2b.model import CARE_SOURCE, POS_SOURCE, Address, normalize_address
from ..phase2b.pilot import classify, duplicate_points, strata
from ..phase2b.reconcile import Candidate
from .locations import (
    HifldPlace,
    MappedPlace,
    equivalent,
    has_mailbox,
    nearby_named_osm,
    osm_name_index,
)

ORIGINAL_PLAN = (
    "snapshot-ca2b6b2a76c6c5575bd66d011921738b97dfa441558d00750ec3555dd7946431"
)
ORIGINAL_SNAPSHOT = (
    "snapshot-89f91f40a2f1ad3fb7d51d512c0723bc9c3408ee3e75db94ab65897989459c7e"
)
PROTOCOL = Path(__file__).with_name("protocol.json")
_GROUP_LABELS = {
    "federal_address_disagreement": {
        "phase2a_address_discrepancy",
        "multiple_addresses",
    },
    "border_county": {"border_county_sentinel"},
    "critical_access_or_rural": {"critical_access", "rural_sentinel"},
    "specialty": {"specialty"},
    "large_city": {"large_city_sentinel"},
}


def select_holdout(
    candidates: list[Candidate],
    inventory: list[dict],
    excluded: set[str],
    policy: dict,
) -> dict[str, str]:
    flagged = {
        row["ccn"]["value"]
        for row in inventory
        if "cross_source_address_difference" in row["flags"]
    }
    ranking = sorted(
        (
            candidate
            for candidate in candidates
            if candidate.federal_address and candidate.key not in excluded
        ),
        key=lambda candidate: hashlib.sha256(
            f"{policy['id']}|{candidate.key}".encode()
        ).hexdigest(),
    )
    groups = {candidate.key: strata(candidate, flagged) for candidate in ranking}
    selected = {}
    for label in policy["strata"]:
        eligible = (
            candidate
            for candidate in ranking
            if candidate.key not in selected
            and (label == "other" or groups[candidate.key] & _GROUP_LABELS[label])
        )
        selected.update(
            {
                candidate.key: label
                for _, candidate in zip(range(policy["quota"]), eligible, strict=False)
            }
        )
    return selected


def dual_federal_evidence(candidate: Candidate) -> bool:
    return len(candidate.ccn_ids) == 1 and {
        item.source for item in candidate.evidence if item.ccn == candidate.ccn_ids[0]
    } == {POS_SOURCE, CARE_SOURCE}


def revised_census(
    candidate: Candidate, census: GeocodeResult | None, baseline: dict
) -> tuple[bool, tuple[str, ...]]:
    if has_mailbox(candidate.address):
        return False, ("combined_street_and_mailbox",)
    flags = set(baseline["flags"])
    if baseline["spatial_screen_passed"]:
        return True, ()
    if (
        census
        and census.point
        and census.matched_address
        and dual_federal_evidence(candidate)
    ):
        split = census.matched_address.split(",")
        address = normalize_address(*split) if len(split) == 4 else None
        if (
            address
            and address != candidate.address
            and equivalent(candidate.address, address)
        ):
            flags -= {"matched_address_disagrees", "non_exact_address_match"}
            if not flags and census.county and census.status == "match":
                return True, ("federal_route_alias",)
    return False, tuple(sorted(flags))


def _street_hifld(candidate: Candidate, places: list[HifldPlace]) -> list[HifldPlace]:
    known_names = {item.name.strip().upper() for item in candidate.evidence}
    return [
        place
        for place in places
        if place.address is not None
        and equivalent(candidate.address, place.address)
        and known_names.intersection(name.strip().upper() for name in place.names)
    ]


def assess(
    candidates: list[Candidate],
    selection: dict[str, str],
    geocodes: dict[str, GeocodeResult],
    geography: Geography,
    osm: list[MappedPlace],
    hifld: list[HifldPlace],
    policy: dict,
) -> list[dict]:
    by_name = osm_name_index(osm)
    repeated = duplicate_points(geocodes)
    output = []
    for candidate in candidates:
        if candidate.key not in selection:
            continue
        result = geocodes.get(request_id(candidate.address))
        baseline = classify(candidate, geocodes, geography, {}, repeated)
        passed, notes = revised_census(candidate, result, baseline)
        mapped = (
            nearby_named_osm(candidate, by_name, geography)
            if not has_mailbox(candidate.address)
            else []
        )
        footprints = [item for item in mapped if item.kind == "mapped_hospital_area"]
        locator_places = _street_hifld(candidate, hifld)
        imagery = [
            item
            for item in locator_places
            if item.validation_method in {"IMAGERY", "IMAGERY/OTHER"}
        ]
        footprint = footprints[0] if len(footprints) == 1 else None
        archived_location = imagery[0] if len(imagery) == 1 else None
        census_point = result.point if result else None
        archive_distance = (
            distance_m(census_point, archived_location.point)
            if census_point and archived_location
            else None
        )
        county = sorted(candidate.county_ids)
        output.append(
            {
                "candidate_key": candidate.key,
                "stratum": selection[candidate.key],
                "address": asdict(candidate.address),
                "federal_refs": [item.ref for item in candidate.evidence],
                "federal_address_agreement": dual_federal_evidence(candidate),
                "federal_identity_conflict": candidate.identity
                == "conflicting_identifier_evidence",
                "county": county,
                "census": baseline["census"],
                "baseline_flags": baseline["flags"],
                "baseline_passed": baseline["spatial_screen_passed"],
                "revised_census_passed": passed,
                "revised_notes": notes,
                "withheld_mailbox": has_mailbox(candidate.address),
                "mapped_matches": [
                    {"id": place.source_ref, "kind": place.kind} for place in mapped
                ],
                "osm_footprint": footprint.source_ref if footprint else None,
                "osm_recovery_candidate": footprint is not None
                and not passed
                and candidate.identity != "conflicting_identifier_evidence",
                "census_footprint_offset_m": round(footprint.offset_m(census_point), 2)
                if footprint and census_point
                else None,
                "hifld_matches": [place.source_ref for place in locator_places],
                "hifld_footprint_offset_m": round(
                    footprint.offset_m(archived_location.point), 2
                )
                if footprint and archived_location
                else None,
                "hifld_census_disagreement_m": round(archive_distance, 2)
                if archive_distance is not None
                else None,
                "hifld_distance_review": archive_distance is not None
                and archive_distance > policy["max_hifld_disagreement_m"],
            }
        )
    return output


def disagreement(values: list[float]) -> dict:
    size = len(values)
    return {
        "pairs": size,
        "median_m": round(median(values), 2) if size else None,
        "p95_m": sorted(values)[math.ceil(size * 0.95) - 1] if size else None,
        "within_500m": sum(value <= 500 for value in values),
        "over_1000m": sum(value > 1000 for value in values),
    }


def summarize(rows: list[dict], policy: dict) -> dict:
    def counts(batch: list[dict]) -> dict:
        submitted = [row for row in batch if row["census"] is not None]
        return {
            "selected": len(batch),
            "submitted": len(submitted),
            "census_matched": sum(
                row["census"]["status"] == "match" for row in submitted
            ),
            "census_exact": sum(
                (row["census"]["match_type"] or "").casefold() == "exact"
                for row in submitted
            ),
            "withheld_mailbox": sum(row["withheld_mailbox"] for row in batch),
            "strict_census_accepted": sum(row["baseline_passed"] for row in batch),
            "revised_census_accepted": sum(
                row["revised_census_passed"] for row in batch
            ),
            "unique_osm_footprint": sum(
                row["osm_footprint"] is not None for row in batch
            ),
            "osm_local_recovery_candidates": sum(
                row["osm_recovery_candidate"] for row in batch
            ),
            "rows_with_hifld_match": sum(bool(row["hifld_matches"]) for row in batch),
            "federal_address_agreement": sum(
                row["federal_address_agreement"] for row in batch
            ),
            "federal_identity_conflicts": sum(
                row["federal_identity_conflict"] for row in batch
            ),
            "hifld_distance_reviews": sum(
                row["hifld_distance_review"] for row in batch
            ),
        }

    passing = [
        row["census_footprint_offset_m"]
        for row in rows
        if row["revised_census_passed"] and row["census_footprint_offset_m"] is not None
    ]
    paired = disagreement(passing)
    totals = counts(rows)
    blockers = []
    if (
        not rows
        or totals["revised_census_accepted"] / len(rows)
        < policy["min_accepted_fraction"]
    ):
        blockers.append("insufficient_location_screen_rate")
    if paired["pairs"] < policy["min_footprint_pairs"]:
        blockers.append("insufficient_footprint_pairs")
    if not passing or (
        paired["median_m"] > policy["max_median_footprint_distance_m"]
        or paired["p95_m"] > policy["max_p95_footprint_distance_m"]
        or paired["within_500m"] / paired["pairs"] < policy["min_fraction_within_500m"]
    ):
        blockers.append("footprint_agreement_below_threshold")
    strata_rows = defaultdict(list)
    for row in rows:
        strata_rows[row["stratum"]].append(row)
    return {
        "totals": totals,
        "by_stratum": {
            key: counts(batch) for key, batch in sorted(strata_rows.items())
        },
        "census_to_osm_footprint_all": disagreement(
            [
                row["census_footprint_offset_m"]
                for row in rows
                if row["census_footprint_offset_m"] is not None
            ]
        ),
        "census_to_osm_footprint_accepted": paired,
        "hifld_to_osm_footprint": disagreement(
            [
                row["hifld_footprint_offset_m"]
                for row in rows
                if row["hifld_footprint_offset_m"] is not None
            ]
        ),
        "hifld_to_census": disagreement(
            [
                row["hifld_census_disagreement_m"]
                for row in rows
                if row["hifld_census_disagreement_m"] is not None
            ]
        ),
        "baseline_flags": dict(
            Counter(flag for row in rows for flag in row["baseline_flags"])
        ),
        "blockers": blockers,
        "location_pilot_accepted": not blockers,
    }


def original_failure_totals(assessments: dict, site_rows: list[dict]) -> dict:
    flags = Counter(
        flag for outcome in assessments.values() for flag in outcome["flags"]
    )
    diagnoses = Counter()
    for key, outcome in assessments.items():
        census = outcome["census"]
        if census is None or census["status"] != "match":
            diagnoses["unmatched_or_tied"] += 1
        elif (point := census["point"]) is None or global_point(*point) is None:
            diagnoses["invalid_or_missing_point"] += 1
        if census and "matched_address_disagrees" in outcome["flags"]:
            candidate = next(row for row in site_rows if row["candidate_key"] == key)
            expected = Address(**candidate["address"])
            pieces = census["matched_address"].split(",")
            actual = normalize_address(*pieces) if len(pieces) == 4 else None
            if actual is None:
                diagnoses["returned_address_unparseable"] += 1
            else:
                for field in ("street", "city", "state", "zip5"):
                    if getattr(expected, field) != getattr(actual, field):
                        diagnoses[f"returned_{field}_differs"] += 1
                if expected.street.split()[0] != actual.street.split()[0]:
                    diagnoses["returned_house_number_differs"] += 1
                if equivalent(expected, actual):
                    diagnoses["road_alias_equivalent"] += 1
    return {
        "phase2b_flags": dict(flags),
        "response_differences": dict(diagnoses),
        "multiple_addresses_among_submitted": sum(
            row["candidate_key"] in assessments
            and any("multiple_source_addresses" in flag for flag in row["flags"])
            for row in site_rows
        ),
    }
