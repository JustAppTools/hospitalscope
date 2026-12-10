"""Select a risk-stratified pilot, retain disagreement, and enforce expansion criteria."""

import math
from collections import Counter, defaultdict
from dataclasses import asdict
from statistics import median

from .geocode import GeocodeResult, request_id
from .geography import REFERENCE_SOURCE, Geography, ReferencePoint, distance_m
from .model import Address, Observation
from .reconcile import Candidate

QUOTA = 7
MIN_REFERENCE_PAIRS = 20
MIN_MATCH_RATE = 0.90
MIN_CLEAN_RATE = 0.80
MAX_MEDIAN_M = 200
MAX_P95_M = 1000
MIN_WITHIN_500M = 0.80
MAX_MATCHED_SITE_DIFFERENCE_M = 200
BORDER_COUNTIES = {
    "48037",
    "48061",
    "48111",
    "48141",
    "48197",
    "48215",
    "48277",
    "48295",
    "48323",
    "48361",
    "48377",
    "48403",
    "48465",
    "48479",
    "48485",
}
RURAL_SENTINELS = {
    "48011",
    "48045",
    "48079",
    "48101",
    "48137",
    "48211",
    "48263",
    "48327",
    "48371",
    "48377",
    "48413",
    "48443",
    "48447",
    "48495",
    "48505",
}
URBAN_SENTINELS = {
    "AUSTIN",
    "DALLAS",
    "EL PASO",
    "FORT WORTH",
    "HOUSTON",
    "SAN ANTONIO",
}
SPECIALTY = {
    "psychiatric",
    "rehabilitation",
    "childrens",
    "long_term",
    "transplant_specialty",
}


def strata(candidate: Candidate, flagged_ccns: set[str]) -> set[str]:
    labels = set()
    care_types = {ob.service_class for ob in candidate.evidence}
    if set(candidate.ccn_ids) & flagged_ccns:
        labels.add("phase2a_address_discrepancy")
    if any(flag.endswith("_multiple_source_addresses") for flag in candidate.flags):
        labels.add("multiple_addresses")
    if candidate.county_ids & BORDER_COUNTIES:
        labels.add("border_county_sentinel")
    if (
        "critical_access" in candidate.classes
        or "Critical Access Hospitals" in care_types
    ):
        labels.add("critical_access")
    if candidate.classes & SPECIALTY or care_types & {
        "Psychiatric",
        "Childrens",
        "Long-term",
        "Dedicated Cancer Care",
    }:
        labels.add("specialty")
    if (
        candidate.county_ids & RURAL_SENTINELS
        or "rural_emergency" in candidate.classes
        or "Rural Emergency Hospital" in care_types
    ):
        labels.add("rural_sentinel")
    if candidate.address.city in URBAN_SENTINELS:
        labels.add("large_city_sentinel")
    return labels


def select(
    candidates: list[Candidate],
    unsupported: list[Observation],
    flagged_ccns: set[str],
) -> tuple[dict[str, str], list[str]]:
    # Quotas are assigned in risk-first order; address hashes break selection ties.
    pool = sorted((c for c in candidates if c.federal_address), key=lambda c: c.key)
    assigned = {}
    for label in (
        "phase2a_address_discrepancy",
        "multiple_addresses",
        "border_county_sentinel",
        "critical_access",
        "specialty",
        "rural_sentinel",
        "large_city_sentinel",
    ):
        eligible = [
            c.key
            for c in pool
            if c.key not in assigned and label in strata(c, flagged_ccns)
        ]
        assigned.update(dict.fromkeys(eligible[:QUOTA], label))
    malformed = sorted(
        item.ref for item in unsupported if item.source.startswith("cms-")
    )[:QUOTA]
    return assigned, malformed


def duplicate_points(results: dict[str, GeocodeResult]) -> set[str]:
    positions = defaultdict(list)
    for identifier, result in results.items():
        if result.point is not None:
            positions[tuple(round(value, 6) for value in result.point)].append(
                identifier
            )
    return {
        identifier
        for group in positions.values()
        if len(group) > 1
        for identifier in group
    }


def classify(
    candidate: Candidate,
    geocoder: dict[str, GeocodeResult],
    geographic: Geography,
    references: dict[Address, list[ReferencePoint]],
    duplicate_ids: set[str],
) -> dict:
    key = request_id(candidate.address)
    result = geocoder.get(key)
    flags = list(result.flags) if result else []
    reference = None
    disagreement = None
    county_matches = []
    source_ids = []
    if result is None:
        quality = "unverified_coordinates"
    else:
        source_ids.append("census_geocoder")
        if result.status != "match":
            quality = "unmatched_address"
        elif result.point is None or "coordinate_order_swapped" in flags:
            quality = "invalid_coordinates"
        else:
            source_ids.extend(("census_tiger", "census_gazetteer"))
            geometry_flags, county_matches = geographic.validate(
                candidate.address,
                result.point,
                candidate.county_ids,
                result.county,
            )
            flags.extend(geometry_flags)
            if key in duplicate_ids:
                flags.append("duplicate_coordinate_across_addresses")
            location_refs = [
                item
                for item in references.get(candidate.address, [])
                if item.ccn and item.ccn in candidate.ccn_ids
            ]
            if len(location_refs) == 1:
                reference = location_refs[0]
                source_ids.append(REFERENCE_SOURCE)
                disagreement = round(distance_m(result.point, reference.point), 2)
                if disagreement > 500:
                    flags.append("reference_mismatch_over_500m")
            elif len(location_refs) > 1:
                flags.append("reference_points_ambiguous")
            if flags:
                quality = "conflicting_geographic_evidence"
            elif (
                disagreement is not None
                and disagreement <= MAX_MATCHED_SITE_DIFFERENCE_M
            ):
                quality = "suitable_address_level_estimate"
            else:
                quality = "approximate_street_interpolated_location"
    return {
        "quality": quality,
        "flags": sorted(flags),
        "county_polygons": county_matches,
        "census": result.evidence() if result else None,
        "reference": asdict(reference) if reference else None,
        "locator_disagreement_m": disagreement,
        "source_ids": sorted(source_ids),
        "spatial_screen_passed": quality
        in {
            "suitable_address_level_estimate",
            "approximate_street_interpolated_location",
        },
        "verified_campus_coordinates": False,
    }


def _p95(values: list[float]) -> float:
    return sorted(values)[max(0, math.ceil(len(values) * 0.95) - 1)]


def measure(
    stratum_by_key: dict[str, str], malformed: list[str], geo_by_key: dict[str, dict]
) -> dict:
    geo = [geo_by_key[key] for key in stratum_by_key]
    matched = sum(
        r["census"] is not None and r["census"]["status"] == "match" for r in geo
    )
    clean = sum(r["spatial_screen_passed"] for r in geo)
    distances = [
        r["locator_disagreement_m"]
        for r in geo
        if r["locator_disagreement_m"] is not None
    ]
    total = len(geo)
    within = sum(value <= 500 for value in distances)
    mid = round(median(distances), 2) if distances else None
    p95 = _p95(distances) if distances else None
    reasons = []
    if not total or matched / total < MIN_MATCH_RATE:
        reasons.append("insufficient_match_rate")
    if not total or clean / total < MIN_CLEAN_RATE:
        reasons.append("insufficient_spatial_screen_rate")
    if len(distances) < MIN_REFERENCE_PAIRS:
        reasons.append("insufficient_reference_pairs")
    if (
        mid is None
        or mid > MAX_MEDIAN_M
        or p95 > MAX_P95_M
        or within / len(distances) < MIN_WITHIN_500M
    ):
        reasons.append("reference_agreement_below_threshold")
    per_stratum = {}
    for label in sorted(set(stratum_by_key.values())):
        subset = [
            geo_by_key[key]
            for key, assigned in stratum_by_key.items()
            if assigned == label
        ]
        per_stratum[label] = {
            "submitted": len(subset),
            "matched": sum(
                r["census"] is not None and r["census"]["status"] == "match"
                for r in subset
            ),
            "spatial_screen_passed": sum(r["spatial_screen_passed"] for r in subset),
            "reference_pairs": sum(
                r["locator_disagreement_m"] is not None for r in subset
            ),
        }
    return {
        "selected": total + len(malformed),
        "submitted": total,
        "withheld_at_address_screen": len(malformed),
        "matched": matched,
        "exact_matches": sum(
            r["census"] is not None
            and (r["census"].get("match_type") or "").casefold() == "exact"
            for r in geo
        ),
        "response_statuses": dict(
            Counter(r["census"]["status"] for r in geo if r["census"] is not None)
        ),
        "not_matched_or_tied": total - matched,
        "spatial_screen_passed": clean,
        "quality": dict(Counter(row["quality"] for row in geo)),
        "outlier_flags": dict(Counter(flag for row in geo for flag in row["flags"])),
        "reference_pairs": len(distances),
        "within_500m": within,
        "median_locator_disagreement_m": mid,
        "p95_locator_disagreement_m": p95,
        "strata": per_stratum,
        "accepted_for_address_level_expansion": not reasons,
        "review_reasons": reasons,
    }
