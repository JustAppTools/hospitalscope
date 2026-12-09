"""Build the Texas provider inventory and record all inclusion and match decisions."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from .records import (
    CARE_OWNERSHIP,
    CARE_TYPE,
    SCHEMA_VERSION,
    FacilityRecord,
    Observation,
    Reference,
    Value,
    ccn,
    code,
    normalize_pos,
    observation,
    postal_code,
    street_address,
    text,
    validate_record,
    value,
)
from .sources import Source

type SourceRows = Iterable[tuple[int, dict[str, str]]]
type Groups = dict[str, list[Observation]]
CARE_EMERGENCY = {"yes": True, "no": False}


@dataclass
class Inventory:
    records: list[FacilityRecord]
    quality: dict
    excluded: list[dict]
    unresolved: list[dict]


def _key(raw: str) -> str | None:
    field = ccn(raw)
    return field["value"] if field["state"] == "known" else None


def _group_counts(groups: Groups, selected_keys: set[str]) -> dict[str, int]:
    duplicates = [
        len(entries)
        for key, entries in groups.items()
        if key in selected_keys and len(entries) > 1
    ]
    return {
        "unique_ids": len(selected_keys),
        "duplicate_id_groups": len(duplicates),
        "observations_in_duplicate_groups": sum(duplicates),
    }


def _comparable(field: Value[str]) -> str | None:
    raw = field["value"]
    return raw.casefold() if field["state"] == "known" and raw is not None else None


def _zip5(field: Value[str]) -> str | None:
    label = _comparable(field)
    return label[:5] if label is not None else None


def compare_care(record: FacilityRecord, candidate: Observation) -> list[str]:
    raw = candidate["original"]
    address = record["address"]
    comparisons = {
        "name": (_comparable(record["name"]), _comparable(text(raw["Facility Name"]))),
        "street": (
            _comparable(address["street"]),
            _comparable(street_address(raw["Address"])),
        ),
        "city": (_comparable(address["city"]), _comparable(text(raw["City/Town"]))),
        "state": (address["state"].casefold(), _comparable(text(raw["State"]))),
        "postal_code": (
            _zip5(address["zip_code"]),
            _zip5(postal_code(raw["ZIP Code"])),
        ),
        "classification": (
            _comparable(record["classification"]),
            _comparable(code(raw["Hospital Type"], CARE_TYPE)),
        ),
        "ownership": (
            _comparable(record["ownership"]),
            _comparable(code(raw["Hospital Ownership"], CARE_OWNERSHIP)),
        ),
    }
    return sorted(
        key
        for key, (left, right) in comparisons.items()
        if left is not None and right is not None and left != right
    )


def _reconcile(
    record: FacilityRecord,
    pos_groups: Groups,
    care_groups: Groups,
    unresolved: list[dict],
) -> None:
    key = _comparable(record["ccn"])
    if key is None:
        record["cross_check"]["status"] = "missing_or_invalid_ccn"
        return

    key = key.upper()
    pos_candidates = pos_groups[key]
    care_candidates = care_groups.get(key, [])
    if len(pos_candidates) > 1:
        record["flags"].append("duplicate_pos_ccn")
        record["identity_status"] = "unresolved"
    if len(care_candidates) > 1:
        record["flags"].append("duplicate_care_compare_ccn")
        record["identity_status"] = "unresolved"
    if len(pos_candidates) > 1 or len(care_candidates) > 1:
        record["cross_check"] = {
            "status": "ambiguous_ccn",
            "candidates": care_candidates,
            "differences": [],
        }
        unresolved.append(
            {
                "reason": "ambiguous_ccn",
                "ccn": key,
                "record_id": record["record_id"],
                "pos_observations": pos_candidates,
                "care_observations": care_candidates,
            }
        )
        return
    if not care_candidates:
        return

    matched = care_candidates[0]
    differences = compare_care(record, matched)
    record["cross_check"] = {
        "status": "exact_ccn",
        "candidates": care_candidates,
        "differences": differences,
    }
    if {"street", "city", "state", "postal_code"}.intersection(differences):
        record["flags"].append("cross_source_address_difference")
        record["identity_status"] = "unresolved"
    if "classification" in differences:
        record["flags"].append("cross_source_classification_difference")
    if record["certification_status"]["value"] == "terminated_provider_code":
        record["flags"].append("care_reported_for_terminated_pos")

    # The source observation is explicit. A matched provider number cannot
    # establish that the emergency-services field describes the POS address.
    emergency = text(matched["original"]["Emergency Services"])
    emergency_token = _comparable(emergency)
    if emergency_token in CARE_EMERGENCY:
        record["emergency_services"] = value(
            "unverified", CARE_EMERGENCY[emergency_token]
        )
    else:
        record["emergency_services"] = value(
            "unknown" if emergency["state"] == "known" else emergency["state"]
        )

    if differences:
        unresolved.append(
            {
                "reason": "source_field_differences",
                "ccn": key,
                "record_id": record["record_id"],
                "differences": differences,
                "care_reference": matched["reference"],
            }
        )


def _tally_field(fields: Iterable[Value]) -> dict:
    counts = Counter(field["state"] for field in fields)
    return {"denominator": counts.total(), "by_state": dict(counts)}


def _exclusion(
    number: int, source: Source, state: str, category: str, reason: str
) -> dict:
    reference: Reference = {
        "source_id": source.id,
        "release": source.release,
        "record_number": number,
    }
    return {
        "reference": reference,
        "state": state,
        "category": category,
        "reason": reason,
    }


def build_inventory(
    pos: SourceRows,
    care: SourceRows,
    pos_source: Source,
    care_source: Source,
) -> Inventory:
    records: list[FacilityRecord] = []
    excluded = []
    unresolved = []
    pos_counts, pos_states, texas_categories, care_counts = (
        Counter(),
        Counter(),
        Counter(),
        Counter(),
    )
    pos_groups, care_groups = defaultdict(list), defaultdict(list)
    texas_care = []

    for number, row in pos:
        state = row["STATE_CD"].strip().upper()
        category = row["PRVDR_CTGRY_CD"].strip()
        pos_states[state or "(missing)"] += 1
        pos_counts[category or "(missing)"] += 1
        if state == "TX":
            texas_categories[category or "(missing)"] += 1
        key = _key(row["PRVDR_NUM"])
        if key and category == "01":
            pos_groups[key].append(observation(row, number, pos_source))
        if state != "TX":
            reason = "outside_texas" if state else "missing_state"
        elif category != "01":
            reason = "non_hospital_category" if category else "missing_category"
        else:
            records.append(normalize_pos(row, number, pos_source))
            continue
        excluded.append(_exclusion(number, pos_source, state, category, reason))

    for number, row in care:
        state = row["State"].strip().upper()
        care_counts[state or "(missing)"] += 1
        entry = observation(row, number, care_source)
        key = _key(row["Facility ID"])
        if key is not None:
            care_groups[key].append(entry)
        if state == "TX":
            texas_care.append((key, entry))

    matched_numbers = set()
    for record in records:
        _reconcile(record, pos_groups, care_groups, unresolved)
        if record["cross_check"]["status"] == "exact_ccn":
            matched_numbers.add(
                record["cross_check"]["candidates"][0]["reference"]["record_number"]
            )
        if record["cross_check"]["status"] in {
            "missing_or_invalid_ccn",
            "no_care_compare_record",
        }:
            unresolved.append(
                {
                    "reason": record["cross_check"]["status"],
                    "record_id": record["record_id"],
                    "pos_reference": record["source"]["reference"],
                }
            )
        record["flags"].sort()
        validate_record(record)

    records.sort(
        key=lambda item: (
            item["ccn"]["value"] or "",
            item["source"]["reference"]["record_number"],
        )
    )
    if len({record["record_id"] for record in records}) != len(records):
        raise ValueError("Normalized record IDs must be unique.")
    pos_keys = {
        record["ccn"]["value"]
        for record in records
        if record["ccn"]["state"] == "known"
    }
    care_keys = {key for key, _entry in texas_care if key is not None}

    for key, entry in texas_care:
        if entry["reference"]["record_number"] in matched_numbers:
            continue
        if key is None:
            reason = "care_missing_or_invalid_ccn"
        elif key in pos_keys:
            reason = "care_ambiguous_ccn"
        else:
            reason = "care_no_included_texas_pos_record"
        unresolved.append({"reason": reason, "care_observation": entry})

    flags = Counter(flag for record in records for flag in record["flags"])
    match_states = Counter(record["cross_check"]["status"] for record in records)
    differences = Counter(
        field for record in records for field in record["cross_check"]["differences"]
    )
    matches_with_differences = sum(
        bool(record["cross_check"]["differences"]) for record in records
    )
    complete_addresses = (
        len(records) - flags["incomplete_address"] - flags["unverified_address"]
    )
    quality = {
        "schema_version": SCHEMA_VERSION,
        "units": "provider observations, except explicitly distinct identifiers",
        "pos": {
            "source_records": pos_states.total(),
            "texas_records": texas_categories.total(),
            "included_texas_records": len(records),
            "source_categories": dict(pos_counts),
            "texas_categories": dict(texas_categories),
            "source_state_codes": dict(pos_states),
            "excluded_records": len(excluded),
            "excluded_by_reason": dict(Counter(item["reason"] for item in excluded)),
            **_group_counts(pos_groups, pos_keys),
            "missing_id_records": flags["missing_ccn"],
            "invalid_or_unknown_id_records": flags["invalid_or_unknown_ccn"],
            "source_subtypes": dict(
                Counter(
                    record["source"]["original"]["PRVDR_CTGRY_SBTYP_CD"].strip()
                    or "(missing)"
                    for record in records
                )
            ),
            "normalized_classifications": dict(
                Counter(
                    record["classification"]["value"]
                    or f"({record['classification']['state']})"
                    for record in records
                )
            ),
            "certification_codes_normalized": dict(
                Counter(
                    record["certification_status"]["value"]
                    or f"({record['certification_status']['state']})"
                    for record in records
                )
            ),
        },
        "care_compare": {
            "source_records": care_counts.total(),
            "texas_records": len(texas_care),
            **_group_counts(care_groups, care_keys),
            "texas_records_with_invalid_or_missing_ccn": sum(
                key is None for key, _ in texas_care
            ),
            "texas_records_uniquely_linked": sum(
                entry["reference"]["record_number"] in matched_numbers
                for _, entry in texas_care
            ),
            "texas_ids_absent_from_included_pos": len(care_keys - pos_keys),
            "texas_types": dict(
                Counter(
                    entry["original"]["Hospital Type"].strip() or "(missing)"
                    for _, entry in texas_care
                )
            ),
        },
        "reconciliation": {
            "pos_observations_by_result": dict(match_states),
            "pos_exact_matches_with_any_differences": matches_with_differences,
            "differences_by_field": dict(differences),
            "unresolved_identity_observations": sum(
                record["identity_status"] == "unresolved" for record in records
            ),
            "campus_ids_verified": 0,
            "state_license_ids_verified": 0,
            "state_reconciliation": "not performed; HHSC workbook assessed separately",
        },
        "field_completeness": {
            **{
                field: _tally_field(record[field] for record in records)
                for field in (
                    "ccn",
                    "name",
                    "state_license_id",
                    "classification",
                    "ownership",
                    "certification_status",
                    "initial_certification_survey_date",
                    "status_effective_date",
                    "licensure_status",
                    "emergency_services",
                )
            },
            **{
                field: _tally_field(record["address"][field] for record in records)
                for field in (
                    "street",
                    "city",
                    "zip_code",
                    "county_fips",
                )
            },
            "complete_address": {
                "count": complete_addresses,
                "denominator": len(records),
            },
        },
        "geometry": {
            "source_coordinate_columns": {"pos": False, "care_compare": False},
            "denominator": len(records),
            "missing_coordinate_pairs": flags["missing_coordinates"],
            "invalid_coordinate_pairs": flags["invalid_coordinates"],
            "outside_texas_envelope": flags["coordinates_outside_texas_envelope"],
        },
        "quality_flags": dict(flags),
        "source_terms": {
            source.id: source.manifest["redistribution"]
            for source in (pos_source, care_source)
        },
        "source_limitations": {
            source.id: source.manifest["limitations"]
            for source in (pos_source, care_source)
        },
    }
    return Inventory(records, quality, excluded, unresolved)
