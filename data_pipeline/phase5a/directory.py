"""Dated provider-level comparisons with the pinned CMS directory sources."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from ..phase2b.model import clean_label, normalize_address
from ..records import (
    CARE_OWNERSHIP,
    CARE_TYPE,
    POS_OWNERSHIP,
    POS_SUBTYPE,
    _certification,
    ccn,
)
from ..sources import load_sources, raw_file, source_rows, verify_file
from .reports import UNKNOWN_TEXT, Report

CONTROL = {
    "1": "nonprofit_church",
    "2": "nonprofit_unspecified",
    "3": "for_profit_private",
    "4": "for_profit_private",
    "5": "for_profit_private",
    "6": "for_profit_private",
    "7": "federal",
    "8": "government_local",
    "9": "government_local",
    "10": "government_state",
    "11": "government_district",
    "12": "government_local",
}
PROVIDER_TYPE = {
    "2": "long_term",
    "3": "cancer_specialty",
    "4": "psychiatric",
    "5": "rehabilitation",
    "6": "religious_nonmedical",
    "7": "childrens",
    "12": "rural_emergency",
}
OWNERSHIP_GROUPS = {
    "nonprofit_private": "nonprofit_unspecified",
    "nonprofit_other": "nonprofit_unspecified",
}


@dataclass(frozen=True, slots=True)
class ProviderEvidence:
    source: str
    digest: str
    edition: str
    ordinal: int
    date: str
    ccn: str
    name: str
    address: tuple[str, str, str, str]
    classification: str | None
    ownership: str | None
    status: str | None = None
    status_effective: str | None = None


def provider_evidence(folder: Path) -> dict[str, list[ProviderEvidence]]:
    evidence = defaultdict(list)
    for source in load_sources().values():
        path = raw_file(folder, source, source.data)
        verify_file(path, source.data)
        for ordinal, row in source_rows(path, source):
            if source.id == "cms-pos-qies":
                if row["PRVDR_CTGRY_CD"] != "01":
                    continue
                identifier = ccn(row["PRVDR_NUM"])
                name = row["FAC_NAME"]
                address = tuple(
                    row[key] for key in ("ST_ADR", "CITY_NAME", "STATE_CD", "ZIP_CD")
                )
                classification = POS_SUBTYPE.get(row["PRVDR_CTGRY_SBTYP_CD"])
                ownership = POS_OWNERSHIP.get(row["GNRL_CNTL_TYPE_CD"])
                status, effective = _certification(
                    row["PGM_TRMNTN_CD"], row["TRMNTN_EXPRTN_DT"], []
                )
                as_of = source.manifest["reporting_period"]["end"]
            else:
                identifier = ccn(row["Facility ID"])
                name = row["Facility Name"]
                address = tuple(
                    row[key] for key in ("Address", "City/Town", "State", "ZIP Code")
                )
                classification = CARE_TYPE.get(row["Hospital Type"])
                ownership = CARE_OWNERSHIP.get(row["Hospital Ownership"])
                status, effective = (
                    {"value": None, "state": "not_applicable"},
                    {"value": None},
                )
                as_of = source.manifest["published_on"]
            if identifier["state"] == "known":
                evidence[identifier["value"]].append(
                    ProviderEvidence(
                        source.id,
                        source.data.sha256,
                        source.release,
                        ordinal,
                        as_of,
                        identifier["value"],
                        name,
                        address,
                        classification,
                        OWNERSHIP_GROUPS.get(ownership, ownership),
                        status["value"] or status["state"],
                        effective["value"],
                    )
                )
    return dict(evidence)


def label(value: str) -> str | None:
    normalized = " ".join(re.sub(r"[^\w ]", " ", clean_label(value)).split())
    return normalized if normalized not in UNKNOWN_TEXT else None


def outcome(original, current) -> str:
    candidates = {value for value in current if value is not None}
    if original is None or not candidates:
        return "insufficient"
    if candidates == {original}:
        return "agree"
    return "mixed" if original in candidates else "disagree"


def comparisons(report: Report, candidates: list[ProviderEvidence]) -> dict:
    attributes = report.identity
    address = normalize_address(
        *(attributes[k] for k in ("street", "city", "state", "zip"))
    )
    category = PROVIDER_TYPE.get(attributes["provider_type"])
    if attributes["provider_type"] == "1":
        category = {"CAH": "critical_access", "STH": "general_acute_short_term"}.get(
            attributes["ccn_facility_type"]
        )
    end = report.fiscal.end.isoformat() if report.fiscal.end else None
    scope = {}
    for source_id in ("cms-pos-qies", "cms-care-compare"):
        peers = [row for row in candidates if row.source == source_id]
        if not peers:
            continue
        scope[source_id] = {
            "name": outcome(
                label(attributes["name"]), (label(row.name) for row in peers)
            ),
            "address": outcome(
                address, (normalize_address(*row.address) for row in peers)
            ),
            "state": outcome(
                label(attributes["state"]), (label(row.address[2]) for row in peers)
            ),
            "classification": outcome(category, (row.classification for row in peers)),
            "ownership": outcome(
                CONTROL.get(attributes["control"]), (row.ownership for row in peers)
            ),
            "termination_after_fiscal_end": any(
                row.status == "terminated_provider_code"
                and end
                and row.status_effective
                and row.status_effective > end
                for row in peers
            ),
            "termination_on_or_before_fiscal_end": any(
                row.status == "terminated_provider_code"
                and end
                and row.status_effective
                and row.status_effective <= end
                for row in peers
            ),
            "status_as_reported": sorted({row.status for row in peers if row.status}),
            "evidence": [
                {
                    "edition": row.edition,
                    "sha256": row.digest,
                    "record": row.ordinal,
                    "as_of": row.date,
                }
                for row in peers
            ],
        }
    return scope


def reconciliation_stats(
    reports: list[Report],
    evidence: dict[str, list[ProviderEvidence]],
) -> tuple[dict, dict]:
    counts = Counter()
    results = {}
    for report in reports:
        candidates = evidence.get(report.provider_ccn, [])
        assessment = comparisons(report, candidates)
        results[report.observation_id] = assessment
        counts["any_exact_ccn" if candidates else "no_exact_ccn"] += 1
        for source_id, fields in assessment.items():
            counts[f"{source_id}_exact_ccn"] += 1
            for key, value in fields.items():
                if isinstance(value, str):
                    counts[f"{source_id}_{key}_{value}"] += 1
                elif value is True:
                    counts[f"{source_id}_{key}"] += 1
    ids = {row.provider_ccn for row in reports if row.provider_ccn}
    states = {row.identity["state"] for row in reports}
    directory_ids = {
        provider
        for provider, observations in evidence.items()
        if any(item.address[2] in states for item in observations)
    }
    return results, {
        **counts,
        "report_denominator": len(reports),
        "distinct_report_ccns": len(ids),
        "distinct_report_ccns_with_directory_match": len(ids & evidence.keys()),
        "distinct_directory_ccns_in_selected_state": len(directory_ids),
        "distinct_directory_ccns_without_selected_state_report": len(
            directory_ids - ids
        ),
    }
