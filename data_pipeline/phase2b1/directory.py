"""Compile a Texas provider directory directly from the two pinned CMS CSVs."""

from collections import Counter
from pathlib import Path

from ..phase2b.model import CARE_SOURCE, POS_SOURCE
from ..records import ccn, normalize_pos, postal_code, street_address, text, value
from ..sources import (
    PipelineError,
    Source,
    load_sources,
    raw_file,
    source_rows,
    verify_file,
)

SCHEMA_VERSION = "1.0.0"
VALUE_STATES = {
    "known",
    "missing",
    "unknown",
    "not_applicable",
    "conflicting",
    "unverified",
}
CMS_TERMS = {
    POS_SOURCE: "https://data.cms.gov/about",
    CARE_SOURCE: "https://data.cms.gov/provider-data/topics/hospitals/about-data/",
}
FIELD_COLUMNS = {
    POS_SOURCE: {
        "provider_id": ("PRVDR_NUM",),
        "name": ("FAC_NAME",),
        "street": ("ST_ADR",),
        "city": ("CITY_NAME",),
        "state": ("STATE_CD",),
        "postal_code": ("ZIP_CD",),
        "classification": ("PRVDR_CTGRY_CD", "PRVDR_CTGRY_SBTYP_CD"),
        "ownership": ("GNRL_CNTL_TYPE_CD",),
        "reported_emergency_services": (),
        "certification_status": ("PGM_TRMNTN_CD", "TRMNTN_EXPRTN_DT"),
        "status_effective_date": ("PGM_TRMNTN_CD", "TRMNTN_EXPRTN_DT"),
        "reporting_period": (),
    },
    CARE_SOURCE: {
        "provider_id": ("Facility ID",),
        "name": ("Facility Name",),
        "street": ("Address",),
        "city": ("City/Town",),
        "state": ("State",),
        "postal_code": ("ZIP Code",),
        "classification": ("Hospital Type",),
        "ownership": ("Hospital Ownership",),
        "reported_emergency_services": ("Emergency Services",),
        "certification_status": (),
        "status_effective_date": (),
        "reporting_period": (),
    },
}


def source_metadata(source: Source) -> dict:
    return {
        "release": source.release,
        "sha256": source.data.sha256,
        "data_url": source.data.url,
        "title": source.manifest["title"],
        "organization": "Centers for Medicare & Medicaid Services",
        "license": "US government works, attribute CMS",
        "terms_url": CMS_TERMS[source.id],
        "as_of": source.manifest.get("published_on")
        or (source.manifest.get("reporting_period") or {}).get("end"),
    }


def _trace(source: Source, ordinal: int, name: str) -> dict:
    columns = FIELD_COLUMNS[source.id][name]
    return {
        "source_id": source.id,
        "release": source.release,
        "sha256": source.data.sha256,
        "record_number": ordinal,
        "input_fields": list(columns),
        "method": "release_metadata"
        if name == "reporting_period"
        else "source_field_mapping"
        if columns
        else "not_reported_in_release",
    }


def provider_observation(source: Source, ordinal: int, row: dict) -> dict:
    if source.id == POS_SOURCE:
        pos = normalize_pos(row, ordinal, source)
        fields = {
            "provider_id": pos["ccn"],
            "name": pos["name"],
            "street": pos["address"]["street"],
            "city": pos["address"]["city"],
            "state": value("known", "TX"),
            "postal_code": pos["address"]["zip_code"],
            "classification": pos["classification"],
            "ownership": pos["ownership"],
            "reported_emergency_services": value("not_applicable"),
            "certification_status": pos["certification_status"],
            "status_effective_date": pos["status_effective_date"],
            "reporting_period": value("known", pos["reporting_period"]),
        }
    elif source.id == CARE_SOURCE:
        emergency = text(row["Emergency Services"])
        reported = {"yes": True, "no": False}.get((emergency["value"] or "").casefold())
        fields = {
            "provider_id": ccn(row["Facility ID"]),
            "name": text(row["Facility Name"]),
            "street": street_address(row["Address"]),
            "city": text(row["City/Town"]),
            "state": value("known", "TX"),
            "postal_code": postal_code(row["ZIP Code"]),
            "classification": text(row["Hospital Type"]),
            "ownership": text(row["Hospital Ownership"]),
            "reported_emergency_services": value("known", reported)
            if reported is not None
            else value(
                "unknown" if emergency["state"] == "known" else emergency["state"]
            ),
            "certification_status": value("not_applicable"),
            "status_effective_date": value("not_applicable"),
            "reporting_period": value(
                "known", {"published_on": source.manifest["published_on"]}
            ),
        }
    else:
        raise PipelineError("Provider directory requires a reviewed CMS release.")
    return {
        "observation_id": f"{source.id}:{source.data.sha256}:{ordinal}",
        "fields": {
            name: {**item, "provenance": _trace(source, ordinal, name)}
            for name, item in fields.items()
        },
    }


def validate_provider(record: dict, sources: dict[str, Source]) -> None:
    if set(record) != {"observation_id", "fields"}:
        raise PipelineError("Unreviewed fields in a provider directory row.")
    try:
        source_id, digest, ordinal = record["observation_id"].split(":")
        source = sources[source_id]
        fields = record["fields"]
        if (
            source_id not in CMS_TERMS
            or digest != source.data.sha256
            or not 2 <= int(ordinal) <= source.record_count + 1
        ):
            raise PipelineError("Unreviewed provider directory source observation.")
        if set(fields) != FIELD_COLUMNS[source_id].keys():
            raise PipelineError("Incomplete or unreviewed provider field set.")
        for name, field in fields.items():
            if set(field) != {"state", "value", "provenance"} or field[
                "provenance"
            ] != _trace(source, int(ordinal), name):
                raise PipelineError(f"Unreviewed provider field provenance for {name}.")
            item = field["value"]
            if field["state"] not in VALUE_STATES or (
                field["state"] == "known" and item is None
            ):
                raise PipelineError(f"Invalid directory value state for {name}.")
            if name == "reporting_period":
                expected = (
                    source.manifest["reporting_period"]
                    if source_id == POS_SOURCE
                    else {"published_on": source.manifest["published_on"]}
                )
                if item != expected:
                    raise PipelineError(
                        "Provider reporting period differs from the source release."
                    )
            elif name == "reported_emergency_services":
                if item is not None and (
                    source_id != CARE_SOURCE or not isinstance(item, bool)
                ):
                    raise PipelineError(
                        "Unexpected emergency service value in a provider row."
                    )
            elif item is not None and not isinstance(item, str):
                raise PipelineError(f"Unexpected directory value for {name}.")
        if (
            fields["name"]["state"] != "known"
            or fields["provider_id"]["state"] != "known"
            or fields["state"]["value"] != "TX"
        ):
            raise PipelineError(
                "A directory observation needs a valid provider ID and name in Texas."
            )
    except (KeyError, ValueError, TypeError) as error:
        raise PipelineError("Invalid provider directory provenance.") from error


def verify_directory(data: dict, workspace: Path) -> None:
    expected, _holds = build_directory(workspace)
    if data != expected:
        raise PipelineError(
            "Directory differs from the projection of the two pinned CMS releases."
        )


def build_directory(workspace: Path) -> tuple[dict, list[dict]]:
    sources = load_sources()
    public, unresolved = [], []
    for source_id, source in sorted(sources.items()):
        path = raw_file(workspace, source, source.data)
        verify_file(path, source.data)
        for ordinal, row in source_rows(path, source):
            if source_id == POS_SOURCE:
                included = (
                    row["STATE_CD"].strip().upper() == "TX"
                    and row["PRVDR_CTGRY_CD"].strip() == "01"
                )
            else:
                included = row["State"].strip().upper() == "TX"
            if included:
                record = provider_observation(source, ordinal, row)
                fields = record["fields"]
                if fields["name"]["state"] == fields["provider_id"]["state"] == "known":
                    validate_provider(record, sources)
                    public.append(record)
                else:
                    unresolved.append(
                        {
                            "observation_id": record["observation_id"],
                            "reason": "missing_or_unverified_name_or_provider_id",
                        }
                    )
    counts = Counter(row["observation_id"].split(":")[0] for row in public)
    return {
        "schema_version": SCHEMA_VERSION,
        "readiness": "publishable_provider_observation",
        "description": "Dated source-reported provider observations, including historical program records.",
        "sources": {
            key: source_metadata(source) for key, source in sorted(sources.items())
        },
        "counts_by_source": dict(counts),
        "distinct_provider_ids": len(
            {row["fields"]["provider_id"]["value"] for row in public}
        ),
        "observations": public,
    }, unresolved
