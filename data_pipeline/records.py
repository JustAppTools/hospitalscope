"""Versioned provider observations and source-specific normalization."""

import math
import re
from datetime import date
from typing import Literal, TypedDict

from .sources import PipelineError, Source

SCHEMA_VERSION = "1.0.0"
type ValueState = Literal[
    "known", "missing", "unknown", "not_applicable", "conflicting", "unverified"
]


class Value[T](TypedDict):
    state: ValueState
    value: T | None


class Reference(TypedDict):
    source_id: str
    release: str
    record_number: int


class Observation(TypedDict):
    reference: Reference
    original: dict[str, str]


class Coordinates(TypedDict):
    latitude: Value[float]
    longitude: Value[float]
    source: Value[str]
    precision: Value[str]


class Address(TypedDict):
    street: Value[str]
    city: Value[str]
    state: str
    zip_code: Value[str]
    county_fips: Value[str]


class CrossCheck(TypedDict):
    status: Literal[
        "exact_ccn", "missing_or_invalid_ccn", "no_care_compare_record", "ambiguous_ccn"
    ]
    candidates: list[Observation]
    differences: list[str]


class FacilityRecord(TypedDict):
    schema_version: str
    record_id: str
    provider_key: Value[str]
    facility_id: Value[str]
    ccn: Value[str]
    state_license_id: Value[str]
    name: Value[str]
    alternative_names: Value[list[str]]
    address: Address
    classification: Value[str]
    ownership: Value[str]
    program_participation: Value[str]
    certification_status: Value[str]
    initial_certification_survey_date: Value[str]
    status_effective_date: Value[str]
    licensure_status: Value[str]
    emergency_services: Value[bool]
    coordinates: Coordinates
    reporting_period: dict[str, str] | None
    source: Observation
    cross_check: CrossCheck
    identity_status: Literal["provisional_provider", "unresolved"]
    simulation_eligibility: Literal["not_assessed"]
    flags: list[str]


POS_SUBTYPE = {
    "01": "general_acute_short_term",
    "02": "long_term",
    "03": "religious_nonmedical",
    "04": "psychiatric",
    "05": "rehabilitation",
    "06": "childrens",
    "07": "distinct_part_psychiatric",
    "11": "critical_access",
    "20": "transplant_specialty",
    "22": "general_acute_short_term",
    "23": "childrens",
    "24": "childrens_psychiatric",
    "25": "psychiatric",
    "26": "rehabilitation",
    "27": "long_term",
    "28": "rural_emergency",
}
POS_OWNERSHIP = {
    "01": "nonprofit_church",
    "02": "nonprofit_private",
    "03": "other",
    "04": "for_profit_private",
    "05": "federal",
    "06": "government_state",
    "07": "government_local",
    "08": "government_district",
    "09": "physician",
    "10": "tribal",
}
POS_PARTICIPATION = {
    "1": "medicare_only",
    "2": "medicaid_only",
    "3": "medicare_and_medicaid",
}
CARE_TYPE = {
    "Acute Care Hospitals": "general_acute_short_term",
    "Critical Access Hospitals": "critical_access",
    "Psychiatric": "psychiatric",
    "Childrens": "childrens",
    "Long-term": "long_term",
    "Rural Emergency Hospital": "rural_emergency",
    "Dedicated Cancer Care": "cancer_specialty",
    "Acute Care - Veterans Administration": "federal_va",
    "Acute Care - Department of Defense": "federal_dod",
}
CARE_OWNERSHIP = {
    "Voluntary non-profit - Church": "nonprofit_church",
    "Voluntary non-profit - Private": "nonprofit_private",
    "Voluntary non-profit - Other": "nonprofit_other",
    "Proprietary": "for_profit_private",
    "Veterans Health Administration": "federal",
    "Department of Defense": "federal",
    "Government - State": "government_state",
    "Government - Local": "government_local",
    "Government - Hospital District or Authority": "government_district",
    "Physician": "physician",
}
CCN_PATTERN = re.compile(r"[0-9][0-9][0-9A-Z]{4}", re.ASCII)
ZIP_PATTERN = re.compile(r"[0-9]{5}(?:-?[0-9]{4})?", re.ASCII)
PO_BOX_PATTERN = re.compile(r"\b(?:P\.?\s*O\.?\s*BOX|POST OFFICE BOX)\b", re.I)
TERM_CODES = frozenset(f"{i:02d}" for i in range(1, 8))


def value[T](state: ValueState, item: T | None = None) -> Value[T]:
    return {"state": state, "value": item}


def text(raw: str) -> Value[str]:
    clean = " ".join(raw.split())
    match clean.casefold():
        case "":
            return value("missing")
        case "not applicable" | "n/a":
            return value("not_applicable")
        case "unknown" | "not available" | "not reported":
            return value("unknown")
        case _:
            return value("known", clean)


def code(raw: str, lookup: dict[str, str]) -> Value[str]:
    field = text(raw)
    if field["state"] != "known":
        return field
    result = lookup.get(raw.strip())
    return value("known", result) if result else value("unknown")


def ccn(raw: str) -> Value[str]:
    field = text(raw)
    if field["state"] != "known":
        return field
    candidate = raw.strip().upper()
    return (
        value("known", candidate)
        if CCN_PATTERN.fullmatch(candidate)
        else value("unverified", candidate)
    )


def postal_code(raw: str) -> Value[str]:
    field = text(raw)
    if field["state"] != "known":
        return field
    postal = raw.strip()
    if not ZIP_PATTERN.fullmatch(postal) or postal.startswith("00000"):
        return value("unverified", postal)
    return value("known", postal[:5] + (f"-{postal[-4:]}" if len(postal) > 5 else ""))


def street_address(raw: str) -> Value[str]:
    street = text(raw)
    if street["state"] == "known" and (
        PO_BOX_PATTERN.search(raw) or not re.search(r"[0-9]", raw)
    ):
        return value("unverified", street["value"])
    return street


def _record_date(raw: str) -> Value[str]:
    field = text(raw)
    if field["state"] != "known":
        return field
    token = raw.strip()
    if token in {"00000000", "99999999"}:
        return value("unknown")
    if re.fullmatch(r"[0-9]{8}", token):
        try:
            return value("known", date.fromisoformat(token).isoformat())
        except ValueError:
            pass
    return value("unverified", token)


def _certification(
    code_raw: str, date_raw: str, flags: list[str]
) -> tuple[Value[str], Value[str]]:
    termination = _record_date(date_raw)
    if termination["state"] == "unverified":
        flags.append("invalid_termination_date")
    token = code_raw.strip()
    if token == "00" and termination["state"] in {"known", "unverified"}:
        flags.append("conflicting_termination_evidence")
        return value("conflicting"), value("conflicting")
    if token == "00":
        return value("known", "active_provider_code"), value("not_applicable")
    if token in TERM_CODES:
        if termination["state"] != "known":
            flags.append("termination_date_unresolved")
        return value("known", "terminated_provider_code"), termination
    if termination["state"] != "missing":
        flags.append("termination_date_without_recognized_code")
    flags.append("unknown_certification_status")
    return value("unknown"), termination


def _coordinate(raw: str, limit: float) -> Value[float]:
    field = text(raw)
    if field["state"] in {"missing", "unknown", "not_applicable"}:
        return value(field["state"])
    try:
        number = float(raw)
    except ValueError:
        return value("unverified")
    if not math.isfinite(number) or abs(number) > limit:
        return value("unverified")
    return value("known", number)


def normalize_coordinates(
    lat: str = "",
    lon: str = "",
    *,
    source_name: str = "",
    precision: str = "",
) -> tuple[Coordinates, list[str]]:
    """Validate a future declared WGS84 pair and screen against Texas's coarse envelope."""
    latitude, longitude = _coordinate(lat, 90), _coordinate(lon, 180)
    coordinates: Coordinates = {
        "latitude": latitude,
        "longitude": longitude,
        "source": text(source_name),
        "precision": text(precision),
    }
    flags = []
    if "unverified" in (latitude["state"], longitude["state"]):
        flags.append("invalid_coordinates")
    elif latitude["value"] is None or longitude["value"] is None:
        flags.append("missing_coordinates")
    elif not (
        25.75 <= latitude["value"] <= 36.51 and -106.66 <= longitude["value"] <= -93.50
    ):
        flags.append("coordinates_outside_texas_envelope")
    return coordinates, flags


def observation(row: dict[str, str], number: int, source: Source) -> Observation:
    return {
        "reference": {
            "source_id": source.id,
            "release": source.release,
            "record_number": number,
        },
        "original": {key: row[key] for key in source.required_columns},
    }


def normalize_pos(row: dict[str, str], number: int, source: Source) -> FacilityRecord:
    cc = ccn(row["PRVDR_NUM"])
    provider = (
        value("known", f"cms-ccn:{cc['value']}")
        if cc["state"] == "known"
        else value(cc["state"])
    )
    name = text(row["FAC_NAME"])
    street = street_address(row["ST_ADR"])
    city = text(row["CITY_NAME"])
    postal = postal_code(row["ZIP_CD"])
    county_code = row["FIPS_CNTY_CD"].strip()
    county = value("missing")
    if county_code:
        if (
            row["FIPS_STATE_CD"].strip() == "48"
            and re.fullmatch(r"[0-9]{3}", county_code)
            and 1 <= int(county_code) <= 507
            and int(county_code) % 2
        ):
            county = value("known", f"48{county_code}")
        else:
            county = value("unverified")
    classification = code(row["PRVDR_CTGRY_SBTYP_CD"], POS_SUBTYPE)
    ownership = code(row["GNRL_CNTL_TYPE_CD"], POS_OWNERSHIP)
    coordinates, flags = normalize_coordinates()
    status, effective_on = _certification(
        row["PGM_TRMNTN_CD"], row["TRMNTN_EXPRTN_DT"], flags
    )
    initial_survey = _record_date(row["CRTFCTN_DT"])
    if initial_survey["state"] == "unverified":
        flags.append("invalid_certification_survey_date")
    if cc["state"] != "known":
        flags.append(
            "missing_ccn" if cc["state"] == "missing" else "invalid_or_unknown_ccn"
        )
    if name["state"] != "known":
        flags.append("missing_or_unknown_name")
    address_states = {field["state"] for field in (street, city, postal)}
    if "unverified" in address_states:
        flags.append("unverified_address")
    elif address_states != {"known"}:
        flags.append("incomplete_address")
    if classification["state"] != "known":
        flags.append("unresolved_classification")
    return {
        "schema_version": SCHEMA_VERSION,
        "record_id": f"{source.id}:{source.data.sha256}:{number}",
        "provider_key": provider,
        "facility_id": value("unverified"),
        "ccn": cc,
        "state_license_id": value("missing"),
        "name": name,
        "alternative_names": value("unverified"),
        "address": {
            "street": street,
            "city": city,
            "state": "TX",
            "zip_code": postal,
            "county_fips": county,
        },
        "classification": classification,
        "ownership": ownership,
        "program_participation": code(row["PGM_PRTCPTN_CD"], POS_PARTICIPATION),
        "certification_status": status,
        "initial_certification_survey_date": initial_survey,
        "status_effective_date": effective_on,
        "licensure_status": value("missing"),
        "emergency_services": value("missing"),
        "coordinates": coordinates,
        "reporting_period": source.manifest["reporting_period"],
        "source": observation(row, number, source),
        "cross_check": {
            "status": "no_care_compare_record",
            "candidates": [],
            "differences": [],
        },
        "identity_status": "provisional_provider"
        if provider["state"] == "known"
        else "unresolved",
        "simulation_eligibility": "not_assessed",
        "flags": flags,
    }


def validate_record(record: FacilityRecord) -> None:
    """Check emission invariants while allowing unresolved source observations."""
    known_ccn = record["ccn"]["state"] == "known"
    expected_provider = f"cms-ccn:{record['ccn']['value']}" if known_ccn else None
    if (
        record["schema_version"] != SCHEMA_VERSION
        or record["address"]["state"] != "TX"
        or record["source"]["original"]["PRVDR_CTGRY_CD"].strip() != "01"
        or known_ccn
        and not CCN_PATTERN.fullmatch(str(record["ccn"]["value"]))
        or record["provider_key"]["value"] != expected_provider
        or record["facility_id"]["state"] != "unverified"
        or record["facility_id"]["value"] is not None
        or record["simulation_eligibility"] != "not_assessed"
    ):
        raise PipelineError(
            f"Invalid normalized provider observation: {record['record_id']}"
        )

    address, coordinates = record["address"], record["coordinates"]
    fields = (
        (
            str,
            [
                record["ccn"],
                record["name"],
                record["state_license_id"],
                record["facility_id"],
                record["provider_key"],
                record["classification"],
                record["ownership"],
                record["program_participation"],
                record["certification_status"],
                record["initial_certification_survey_date"],
                record["status_effective_date"],
                record["licensure_status"],
                address["street"],
                address["city"],
                address["zip_code"],
                address["county_fips"],
                coordinates["source"],
                coordinates["precision"],
            ],
        ),
        (bool, [record["emergency_services"]]),
        (list, [record["alternative_names"]]),
        (float, [coordinates["latitude"], coordinates["longitude"]]),
    )
    for expected_type, measurements in fields:
        for field in measurements:
            state, raw = field["state"], field["value"]
            if (
                state
                not in {
                    "known",
                    "missing",
                    "unknown",
                    "not_applicable",
                    "conflicting",
                    "unverified",
                }
                or (raw is None and state == "known")
                or (
                    raw is not None
                    and (
                        state not in {"known", "unverified"}
                        or type(raw) is not expected_type
                    )
                )
            ):
                raise PipelineError(
                    f"Invalid normalized value state in {record['record_id']}"
                )
    cross_check = record["cross_check"]
    if cross_check["status"] == "exact_ccn" and (
        len(cross_check["candidates"]) != 1
        or ccn(cross_check["candidates"][0]["original"]["Facility ID"]) != record["ccn"]
    ):
        raise PipelineError(
            f"Inconsistent exact-CCN source reference in {record['record_id']}"
        )
