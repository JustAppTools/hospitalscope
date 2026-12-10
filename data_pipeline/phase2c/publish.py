"""Project an independently verified CMS directory into the static Level 1 release."""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

from ..phase2b1.directory import (
    CARE_SOURCE,
    FIELD_COLUMNS,
    POS_SOURCE,
    source_metadata,
    verify_directory,
)
from ..records import normalize_pos, text, value
from ..sources import PipelineError, load_sources, raw_file, source_rows, verify_file

ROOT = Path(__file__).resolve().parents[2]
SOURCE_ORDER = (POS_SOURCE, CARE_SOURCE)
ROW_FIELDS = (
    "provider_id",
    "name",
    "street",
    "city",
    "postal_code",
    "county",
    "classification",
    "ownership",
    "program_participation",
    "certification_status",
    "initial_certification_survey_date",
    "status_effective_date",
    "reported_emergency_services",
)
SUPPLEMENTAL = {
    POS_SOURCE: {
        "county": ("FIPS_STATE_CD", "FIPS_CNTY_CD"),
        "program_participation": ("PGM_PRTCPTN_CD",),
        "initial_certification_survey_date": ("CRTFCTN_DT",),
    },
    CARE_SOURCE: {
        "county": ("County/Parish",),
        "program_participation": (),
        "initial_certification_survey_date": (),
    },
}
ATTESTATION = "Source: Centers for Medicare & Medicaid Services (CMS). CMS data do not imply endorsement."


def packed_cell(item: dict):
    if item["state"] == "known":
        return item["value"]
    return [item["state"], item["value"]] if item["state"] != "missing" else None


def project(workspace: Path, directory: dict) -> tuple[dict, dict]:
    # Compare every source field and trace with a replay of the pinned CMS CSVs.
    # No alternate inventory or geography input is read by this path.
    verify_directory(directory, workspace)
    locked = load_sources()
    rows, metadata = [], []
    for source_id in SOURCE_ORDER:
        source = locked[source_id]
        schema = FIELD_COLUMNS[source_id] | SUPPLEMENTAL[source_id]
        metadata.append(
            {
                "id": source_id,
                **source_metadata(source),
                "version_id": source.manifest["version_id"],
                "catalog_url": source.manifest["catalog_url"],
                "national_record_count": source.record_count,
                "reporting_period": source.manifest["reporting_period"],
                "published_on": source.manifest["published_on"],
                "columns": {name: list(cols) for name, cols in schema.items()},
            }
        )
        selected = {
            int(item["observation_id"].rsplit(":", 1)[-1]): item["fields"]
            for item in directory["observations"]
            if item["observation_id"].split(":")[0] == source_id
        }
        path = raw_file(workspace, source, source.data)
        verify_file(path, source.data)
        for ordinal, raw in source_rows(path, source):
            if ordinal not in selected:
                continue
            if source_id == POS_SOURCE:
                pos = normalize_pos(raw, ordinal, source)
                extra = {
                    "county": pos["address"]["county_fips"],
                    "program_participation": pos["program_participation"],
                    "initial_certification_survey_date": pos[
                        "initial_certification_survey_date"
                    ],
                }
            else:
                extra = {
                    "county": text(raw["County/Parish"]),
                    "program_participation": value("not_applicable"),
                    "initial_certification_survey_date": value("not_applicable"),
                }
            fields = selected[ordinal] | extra
            rows.append(
                [
                    source_id,
                    ordinal,
                    *(packed_cell(fields[name]) for name in ROW_FIELDS),
                ]
            )
    dataset = {
        "schema_version": "1.0.0",
        "readiness": "publishable_provider_observation",
        "region": "TX",
        "attribution": ATTESTATION,
        "sources": metadata,
        "counts_by_source": directory["counts_by_source"],
        "distinct_provider_ids": directory["distinct_provider_ids"],
    }
    return dataset, rows


def dataset_bytes(dataset: dict, rows: list) -> bytes:
    def compact(value):
        return json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        )

    header = compact(dataset)[:-1] + ',"records":[\n'
    return (header + ",\n".join(compact(row) for row in rows) + "\n]}\n").encode(
        "utf-8"
    )


def _save(path: Path, contents: bytes, verify: bool) -> None:
    if verify:
        if not path.is_file() or path.read_bytes() != contents:
            raise PipelineError(
                f"Static release differs from pinned inputs at {path.relative_to(ROOT)}."
            )
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as staging:
        tmp = Path(staging) / path.name
        tmp.write_bytes(contents)
        tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=ROOT / ".hospital-data")
    parser.add_argument(
        "--directory",
        type=Path,
        required=True,
        help="Generated Phase 2B.1 provider_directory.json",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Compare the release byte for byte without writing it.",
    )
    options = parser.parse_args(argv)
    try:
        data, rows = project(
            options.workspace.resolve(),
            json.loads(options.directory.read_text(encoding="utf-8")),
        )
        published = dataset_bytes(data, rows)
        name = "texas-cms-providers.v1.json"
        manifest = {
            "artifact": name,
            "sha256": hashlib.sha256(published).hexdigest(),
            "bytes": len(published),
            "source_digests": {
                source["id"]: source["sha256"] for source in data["sources"]
            },
        }
        _save(ROOT / "public" / "data" / name, published, options.check)
        _save(
            ROOT / "src" / "data" / "provider-release.json",
            (json.dumps(manifest, indent=2) + "\n").encode(),
            options.check,
        )
        print(
            f"Verified {len(rows):,} CMS observations and {data['distinct_provider_ids']:,} identifiers ({len(published):,} bytes)."
        )
        return 0
    except (PipelineError, ValueError, OSError) as error:
        print(f"HospitalScope provider release: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
