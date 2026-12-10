"""Write inspectable deterministic output and publish complete snapshots."""

import csv
import hashlib
import json
import tempfile
from pathlib import Path

from .inventory import Inventory
from .records import SCHEMA_VERSION, FacilityRecord
from .sources import PipelineError, Source, file_digest, safe_directory, write_json

CSV_COLUMNS = (
    "record_id",
    "provider_key",
    "ccn",
    "name",
    "street",
    "city",
    "state",
    "postal_code",
    "county_fips",
    "source_subtype",
    "classification",
    "certification_status",
    "status_effective_date",
    "cross_check_status",
    "identity_status",
    "flags",
)


def _csv_cell(value: object) -> object:
    # The JSON is canonical. Neutralize formulas in the human-oriented export.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _csv_row(record: FacilityRecord) -> list:
    address = record["address"]
    return [
        record["record_id"],
        record["provider_key"]["value"],
        record["ccn"]["value"],
        record["name"]["value"],
        address["street"]["value"],
        address["city"]["value"],
        address["state"],
        address["zip_code"]["value"],
        address["county_fips"]["value"],
        record["source"]["original"]["PRVDR_CTGRY_SBTYP_CD"],
        record["classification"]["value"],
        record["certification_status"]["value"],
        record["status_effective_date"]["value"],
        record["cross_check"]["status"],
        record["identity_status"],
        "|".join(record["flags"]),
    ]


def _write_jsonl(path: Path, entries: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for entry in entries:
            stream.write(
                json.dumps(entry, ensure_ascii=True, sort_keys=True, allow_nan=False)
                + "\n"
            )


def quality_markdown(quality: dict) -> str:
    pos = quality["pos"]
    care = quality["care_compare"]
    reconciliation = quality["reconciliation"]
    geo = quality["geometry"]
    flags = quality["quality_flags"]
    table = [
        ("POS CSV observations", pos["source_records"]),
        ("Texas POS observations", pos["texas_records"]),
        (
            "Included Texas hospital-category observations",
            pos["included_texas_records"],
        ),
        ("Unique included CCNs", pos["unique_ids"]),
        ("Duplicate included POS CCN groups", pos["duplicate_id_groups"]),
        ("Missing included POS CCNs", pos["missing_id_records"]),
        ("Invalid or unknown included POS CCNs", pos["invalid_or_unknown_id_records"]),
        ("Missing or unknown names", flags.get("missing_or_unknown_name", 0)),
        ("Incomplete addresses", flags.get("incomplete_address", 0)),
        ("Unverified address syntax", flags.get("unverified_address", 0)),
        (
            "Unknown certification statuses",
            flags.get("unknown_certification_status", 0),
        ),
        (
            "Conflicting POS termination evidence",
            flags.get("conflicting_termination_evidence", 0),
        ),
        ("Care Compare CSV observations", care["source_records"]),
        ("Texas Care Compare observations", care["texas_records"]),
        (
            "Uniquely linked Texas Care Compare observations",
            care["texas_records_uniquely_linked"],
        ),
        (
            "Exact POS CCN checks with differences",
            reconciliation["pos_exact_matches_with_any_differences"],
        ),
        (
            "POS observations with unresolved identity flags",
            reconciliation["unresolved_identity_observations"],
        ),
        ("Verified physical campus IDs", reconciliation["campus_ids_verified"]),
        ("Missing coordinate pairs", geo["missing_coordinate_pairs"]),
        ("Invalid coordinate pairs", geo["invalid_coordinate_pairs"]),
        ("Outside Texas coordinate envelope", geo["outside_texas_envelope"]),
    ]
    lines = [
        "# Preliminary Texas provider inventory",
        "",
        "Counts refer to provider observations except rows labeled as distinct identifiers.",
        "",
        "| Measure | Count |",
        "| --- | ---: |",
        *(f"| {label} | {count:,} |" for label, count in table),
    ]
    for heading, counts in (
        ("Exclusions by reason", pos["excluded_by_reason"]),
        ("POS source categories", pos["source_categories"]),
        ("Texas POS source categories", pos["texas_categories"]),
        ("Included POS source subtypes", pos["source_subtypes"]),
        (
            "Included normalized facility classifications",
            pos["normalized_classifications"],
        ),
        ("POS certification code groups", pos["certification_codes_normalized"]),
        ("POS reconciliation outcomes", reconciliation["pos_observations_by_result"]),
        (
            "Observed differences in exact CCN checks",
            reconciliation["differences_by_field"],
        ),
    ):
        lines.extend(
            [
                "",
                f"## {heading}",
                "",
                *(
                    f"- {label.replace('_', ' ')}: {count:,}"
                    for label, count in sorted(counts.items())
                ),
            ]
        )
    lines.extend(
        [
            "",
            "## Field completeness",
            "",
            "| Field | State or count | Observations |",
            "| --- | --- | ---: |",
        ]
    )
    for field, tally in sorted(quality["field_completeness"].items()):
        counts = (
            tally["by_state"] if "by_state" in tally else {"complete": tally["count"]}
        )
        for label, count in sorted(counts.items()):
            lines.append(
                f"| {field} | {label} | {count:,} / {tally['denominator']:,} |"
            )
    lines.extend(["", "## Source terms and coverage limits", ""])
    for source, terms in sorted(quality["source_terms"].items()):
        lines.append(
            f"- **{source}**. {terms} {' '.join(quality['source_limitations'][source])}"
        )
    lines.extend(
        [
            "",
            "State licensure reconciliation and geographic validation are Phase 2B work.",
            "",
        ]
    )
    return "\n".join(lines)


def publish_inventory(
    workspace: Path, inventory: Inventory, sources: dict[str, Source]
) -> Path:
    output = safe_directory(workspace, "normalized")
    with tempfile.TemporaryDirectory(prefix=".inventory-", dir=output) as temporary:
        staging = Path(temporary)
        write_json(
            staging / "inventory.json",
            {
                "schema_version": SCHEMA_VERSION,
                "geography": "US-TX",
                "unit": "preliminary_provider_observation",
                "records": inventory.records,
            },
        )
        with (staging / "inventory.csv").open(
            "w", encoding="utf-8", newline=""
        ) as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(CSV_COLUMNS)
            writer.writerows(
                [_csv_cell(cell) for cell in _csv_row(record)]
                for record in inventory.records
            )
        write_json(staging / "quality.json", inventory.quality)
        (staging / "quality.md").write_text(
            quality_markdown(inventory.quality), encoding="utf-8", newline="\n"
        )
        _write_jsonl(staging / "excluded.jsonl", inventory.excluded)
        _write_jsonl(staging / "unresolved.jsonl", inventory.unresolved)
        checksums = {path.name: file_digest(path) for path in sorted(staging.iterdir())}
        write_json(
            staging / "provenance.json",
            {
                "schema_version": SCHEMA_VERSION,
                "source_lock_version": "1.0.0",
                "sources": [source.manifest for _, source in sorted(sources.items())],
                "output_sha256": checksums,
                "acquisition_receipts": "intermediate/acquisitions/<source_id>/<filename>.json",
            },
        )
        checksums["provenance.json"] = file_digest(staging / "provenance.json")
        token = hashlib.sha256(
            json.dumps(checksums, sort_keys=True).encode()
        ).hexdigest()
        snapshot = output / f"snapshot-{token}"
        if snapshot.is_symlink():
            raise PipelineError(f"Unsafe existing inventory snapshot: {snapshot}")
        if not snapshot.exists():
            try:
                staging.rename(snapshot)
                return snapshot
            except OSError:
                if not snapshot.is_dir():
                    raise
        existing = {
            path.name: file_digest(path)
            for path in snapshot.iterdir()
            if path.is_file() and not path.is_symlink()
        }
        if (
            existing != checksums
            or set(path.name for path in snapshot.iterdir()) != checksums.keys()
        ):
            raise PipelineError(
                f"Existing inventory snapshot failed verification: {snapshot}"
            )
        return snapshot
