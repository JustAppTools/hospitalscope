"""Build, verify and measure local cost-report snapshots and candidate files."""

import csv
import gzip
import hashlib
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from ..phase3a.workflow import _peak_mib
from ..records import ccn
from ..sources import (
    PipelineError,
    file_digest,
    raw_file,
    safe_directory,
    source_rows,
    verify_file,
    write_json,
)
from .directory import provider_evidence, reconciliation_stats
from .indicators import CATALOG_VERSION, FORMULAS, INDICATORS
from .inputs import Inputs, verify_references
from .quality import cohort_quality, compare_histories
from .reports import (
    IDENTITY_COLUMNS,
    Report,
    fiscal_period,
    normalize,
    periods_by_identity,
    valid_report_number,
)

VERSION = "1.0.0"


def canonical(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def write_lines(path: Path, payloads: Iterable[dict]) -> None:
    with path.open("wb") as stream:
        for item in payloads:
            stream.write(canonical(item) + b"\n")


def serialize(report: Report, relationships: dict) -> dict:
    fiscal = asdict(report.fiscal)
    for key in ("start", "end"):
        value = fiscal[key]
        fiscal[key] = value.isoformat() if value else None
    return {
        "schema": VERSION,
        "observation_id": report.observation_id,
        "cohort": report.cohort,
        "ccn": report.provider_ccn,
        "report_number": report.report_number,
        "source": {
            "edition": report.edition,
            "sha256": report.digest,
            "record": report.ordinal,
        },
        "fiscal": fiscal,
        "identity_reported": report.identity,
        "report_status": {"value": None, "state": "unknown", "reason": "not_in_PUF"},
        "revision": {"value": None, "state": "unknown", "reason": "not_in_PUF"},
        "reported": {key: asdict(item) for key, item in report.reported.items()},
        "derived": {key: asdict(item) for key, item in report.derived.items()},
        "directory_evidence": relationships,
        "flags": sorted(report.flags),
        "publication": "local_research_only",
    }


def read_reports(
    folder: Path, inputs: Inputs, state: str
) -> tuple[list[Report], dict, Counter]:
    if not re.fullmatch(r"[A-Z]{2}", state):
        raise PipelineError("Use an uppercase two-letter reported state")
    verify_references(folder, inputs)
    reports = []
    summaries = {}
    national_ids = Counter()
    for year, source in inputs.releases.items():
        path = raw_file(folder, source, source.data)
        verify_file(path, source.data)
        states, identifiers, fiscal_states, ccn_states = (
            Counter(),
            Counter(),
            Counter(),
            Counter(),
        )
        provider_ids = set()
        earliest, latest = None, None
        for ordinal, row in source_rows(path, source):
            states[row["State Code"] or "(blank)"] += 1
            report_id = valid_report_number(row["rpt_rec_num"])
            if report_id:
                identifiers[report_id] += 1
            provider = ccn(row["Provider CCN"])
            ccn_states[provider["state"]] += 1
            if provider["state"] == "known":
                provider_ids.add(provider["value"])
            fiscal = fiscal_period(
                row["Fiscal Year Begin Date"], row["Fiscal Year End Date"]
            )
            fiscal_states[fiscal.classification] += 1
            if fiscal.days:
                earliest = min(fiscal.start, earliest) if earliest else fiscal.start
                latest = max(fiscal.end, latest) if latest else fiscal.end
            if row["State Code"] == state:
                reports.append(normalize(row, year, source, ordinal))
        national_ids.update(identifiers)
        summaries[year] = {
            "schema_columns": source.manifest["column_count"],
            "observations": source.record_count,
            "valid_distinct_report_ids": len(identifiers),
            "rows_with_invalid_or_missing_report_id": source.record_count
            - identifiers.total(),
            "duplicate_report_id_excess_rows": identifiers.total() - len(identifiers),
            "national_distinct_valid_ccns": len(provider_ids),
            "ccn_states": dict(ccn_states),
            "state_rows": dict(states),
            "fiscal_classes": dict(fiscal_states),
            "earliest_valid_fiscal_start": earliest.isoformat() if earliest else None,
            "latest_valid_fiscal_end": latest.isoformat() if latest else None,
        }
    if not reports:
        raise PipelineError(f"None of the pinned cohorts report state {state}")
    return reports, summaries, national_ids


def preview_csv_text(label: str) -> str:
    if label.startswith(("\t", "\r", "\n")) or label.lstrip().startswith(
        ("=", "+", "-", "@")
    ):
        return "'" + label
    return label


def candidates(stage: Path, reports: list[Report], version_ids: dict) -> None:
    compact = stage / "candidate"
    compact.mkdir()
    year_folder = compact / "year"
    provider_folder = compact / "provider"
    year_folder.mkdir()
    provider_folder.mkdir()
    keys = [item.id for item in (*INDICATORS, *FORMULAS)]
    by_year, by_ccn = defaultdict(list), defaultdict(list)
    rows = []
    with (compact / "reports.csv").open("w", encoding="utf-8", newline="") as stream:
        out = csv.writer(stream, lineterminator="\n")
        out.writerow(
            [
                "observation_id",
                "ccn",
                "report_number",
                "cohort",
                "source_edition",
                "source_record",
                "provider_name",
                "fiscal_start",
                "fiscal_end",
                "fiscal_days",
                "fiscal_class",
                "flags",
                *(field for key in keys for field in (key, f"{key}_state")),
            ]
        )
        for report in reports:
            if (
                report.fiscal.days is None
                or report.provider_ccn is None
                or report.report_number is None
            ):
                continue
            fields = report.reported | report.derived
            packed = [
                report.provider_ccn,
                report.report_number,
                report.cohort,
                report.ordinal,
                report.identity["name"],
                report.fiscal.start.isoformat(),
                report.fiscal.end.isoformat(),
                report.fiscal.classification,
                sorted(report.flags),
                [
                    value.value
                    if value.value is not None
                    else [value.state, value.reason]
                    for value in (fields[k] for k in keys)
                ],
            ]
            rows.append(packed)
            by_year[report.cohort].append(packed)
            by_ccn[report.provider_ccn].append(packed)
            out.writerow(
                [
                    report.observation_id,
                    report.provider_ccn,
                    report.report_number,
                    report.cohort,
                    report.edition,
                    report.ordinal,
                    preview_csv_text(report.identity["name"]),
                    report.fiscal.start,
                    report.fiscal.end,
                    report.fiscal.days,
                    report.fiscal.classification,
                    "|".join(sorted(report.flags)),
                    *(
                        component
                        for key in keys
                        for component in (fields[key].value, fields[key].state)
                    ),
                ]
            )
    (compact / "all.json").write_bytes(canonical(rows))
    for year, collection in by_year.items():
        (year_folder / f"{year}.json").write_bytes(canonical(collection))
    for identifier, collection in by_ccn.items():
        (provider_folder / f"{identifier}.json").write_bytes(canonical(collection))
    write_json(
        compact / "manifest.json",
        {
            "version": VERSION,
            "publication": "candidate_only",
            "indicator_catalog": CATALOG_VERSION,
            "source_editions_by_cohort": version_ids,
            "record_count": len(rows),
            "provider_partition_keys": sorted(by_ccn),
            "year_partition_keys": sorted(by_year),
            "row_columns": [
                "ccn",
                "report_number",
                "cohort",
                "record",
                "name",
                "fiscal_start",
                "fiscal_end",
                "fiscal_class",
                "flags",
                "indicator_values",
            ],
            "indicator_order": keys,
            "reported_field_provenance": {
                "identity": IDENTITY_COLUMNS,
                "lookup": "cohort version, SHA-256, CSV record ordinal, shared dictionary",
            },
            "selection": "Valid CCN, report number and fiscal period. Preserve all competing reports and their flags.",
            "rights": "Public CMS PUF fields only. A later application release requires projection review.",
        },
    )
    write_json(
        compact / "indicators.json",
        {
            "version": CATALOG_VERSION,
            "reported": [asdict(x) for x in INDICATORS],
            "derived": [asdict(x) for x in FORMULAS],
        },
    )


def files(folder: Path) -> dict:
    results = {}
    for path in sorted(folder.rglob("*"), key=lambda item: item.as_posix()):
        if path.is_symlink():
            raise PipelineError("Cost-report snapshots do not allow symbolic links")
        name = path.relative_to(folder).as_posix()
        if path.is_file() and name != "manifest.json":
            results[name] = {"sha256": file_digest(path), "bytes": path.stat().st_size}
    return results


def verify_snapshot(folder: Path) -> dict:
    if (
        not folder.is_dir()
        or folder.is_symlink()
        or (folder / "manifest.json").is_symlink()
    ):
        raise PipelineError("Expected a local cost-report snapshot directory")
    manifest = json.loads((folder / "manifest.json").read_bytes())
    expected = files(folder)
    digest = hashlib.sha256(canonical(expected)).hexdigest()
    if (
        manifest.get("version") != VERSION
        or expected != manifest["files"]
        or manifest["sha256"] != digest
        or folder.name != f"snapshot-{digest}"
    ):
        raise PipelineError(
            "Cost-report snapshot failed path, size and digest verification"
        )
    return manifest


def build(folder: Path, upstream: Path, inputs: Inputs, state: str) -> Path:
    reports, national, number_counts = read_reports(folder, inputs, state)
    histories = periods_by_identity(reports, number_counts)
    annual = {
        year: cohort_quality([r for r in reports if r.cohort == year])
        for year in inputs.releases
    }
    # Include selected states even in a release with no undisputed report for a particular provider.
    comparisons, reconciliation = reconciliation_stats(
        reports, provider_evidence(upstream)
    )
    comparisons_by_cohort = {}
    for year in inputs.releases:
        selected = [report for report in reports if report.cohort == year]
        comparisons_by_cohort[year] = {
            "report_denominator": len(selected),
            "any_exact_ccn": sum(
                bool(comparisons[report.observation_id]) for report in selected
            ),
        }
    reports.sort(
        key=lambda report: (
            report.cohort,
            report.provider_ccn or "",
            report.fiscal.start is None,
            report.fiscal.start,
            report.report_number or "",
            report.ordinal,
        )
    )
    comparison_summary, pairs = compare_histories(histories)
    snapshots = safe_directory(folder, "snapshots")
    version_ids = {
        year: {
            "edition": source.release,
            "sha256": source.data.sha256,
            "url": source.data.url,
            "catalog_modified_on": source.manifest["catalog_modified_on"],
        }
        for year, source in inputs.releases.items()
    }
    with TemporaryDirectory(prefix=".build-", dir=snapshots) as temporary:
        stage = Path(temporary) / "content"
        stage.mkdir()
        write_json(
            stage / "source-provenance.json",
            {
                "version": VERSION,
                "state_field": "State Code",
                "state": state,
                "inputs": version_ids,
                "source_lock": inputs.metadata,
                "publication": "local_research_only",
                "field_provenance": {
                    "identity_columns": IDENTITY_COLUMNS,
                    "indicator_catalog": "candidate/indicators.json",
                },
            },
        )
        write_json(
            stage / "quality.json",
            {
                "national_by_cohort": national,
                "selected_state_by_cohort": annual,
                "state": state,
                "selected_report_observations": len(reports),
                "selected_distinct_valid_ccns": len(histories),
                "national_repeated_report_ids_across_all_files": sum(
                    n > 1 for n in number_counts.values()
                ),
                "provider_comparison": reconciliation,
                "directory_coverage_by_cohort": comparisons_by_cohort,
                "historical_comparability": comparison_summary,
            },
        )
        write_lines(
            stage / "reports.jsonl",
            (
                serialize(report, comparisons[report.observation_id])
                for report in reports
            ),
        )
        write_lines(stage / "history-pairs.jsonl", pairs)
        candidates(stage, reports, version_ids)
        hashes = files(stage)
        token = hashlib.sha256(canonical(hashes)).hexdigest()
        write_json(
            stage / "manifest.json",
            {"sha256": token, "files": hashes, "version": VERSION},
        )
        destination = snapshots / f"snapshot-{token}"
        if not destination.exists():
            try:
                stage.rename(destination)
            except OSError:
                if not destination.is_dir():
                    raise
        verify_snapshot(destination)
    return destination


def benchmark(folder: Path) -> dict:
    verify_snapshot(folder)
    root = folder / "candidate"
    slices = {}
    for name, paths in (
        ("all_json", [root / "all.json"]),
        ("year_partitions", sorted((root / "year").glob("*.json"))),
        ("provider_partitions", sorted((root / "provider").glob("*.json"))),
        ("csv", [root / "reports.csv"]),
        ("shared_metadata", [root / "manifest.json", root / "indicators.json"]),
    ):
        sizes = []
        compressed = 0
        for path in paths:
            raw = path.read_bytes()
            sizes.append(len(raw))
            compressed += len(gzip.compress(raw, compresslevel=9, mtime=0))
        slices[name] = {
            "files": len(paths),
            "raw_bytes": sum(sizes),
            "gzip_bytes": compressed,
            "min_bytes": min(sizes, default=0),
            "max_bytes": max(sizes, default=0),
            "median_bytes": sorted(sizes)[len(sizes) // 2] if sizes else 0,
        }
    return {"formats": slices, "peak_process_MiB": round(_peak_mib(), 1)}
