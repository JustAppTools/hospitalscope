"""Replay the approved CMS cost report projection from pinned public CSVs."""

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from ..phase5a.indicators import CATALOG_VERSION, FORMULAS, INDICATORS
from ..phase5a.inputs import ROOT, load_inputs, workspace
from ..phase5a.quality import cohort_quality, compare_histories
from ..phase5a.reports import (
    COHORT_CONFLICT,
    CONFLICTS,
    IDENTITY_COLUMNS,
    periods_by_identity,
)
from ..phase5a.workflow import canonical, read_reports, serialize, verify_snapshot
from ..sources import PipelineError

BASELINE = "bb20895d0845e5766dd6e581d27c669d08a4d39c93e020813126fe0b17cbcf4f"
VERSION = "1.0.0"
CATALOG = (*INDICATORS, *FORMULAS)
PUBLIC_IDENTITY = {
    key: column
    for key, column in IDENTITY_COLUMNS.items()
    if key not in {"county", "cbsa"}
}
FINANCIAL_OVERVIEW = (
    "gross_patient_revenue",
    "net_patient_revenue",
    "operating_expense",
    "net_income",
    "patient_service_margin",
    "report_total_margin",
    "current_ratio",
    "liabilities_to_assets",
    "charity_care_cost",
    "non_medicare_uncompensated_cost",
)
OPERATIONAL_OVERVIEW = (
    "reported_beds",
    "reported_beds_including_subproviders",
    "bed_days",
    "inpatient_days",
    "discharges",
    "medicare_inpatient_days",
    "medicaid_inpatient_days",
    "medicare_discharges",
    "medicaid_discharges",
    "payroll_fte",
    "approved_intern_resident_fte",
    "direct_care_contract_labor",
    "historical_occupancy_proxy",
    "adults_peds_occupancy_proxy",
    "inpatient_days_per_discharge",
)
SNAPSHOT_FIELDS = (
    "observation_id",
    "cohort",
    "ccn",
    "report_number",
    "source",
    "fiscal",
    "identity_reported",
    "reported",
    "derived",
    "flags",
)


def signature(blob: bytes) -> dict:
    return {"bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest()}


def approved_records(folder: Path):
    """Prove the approved projection cells from the CSVs, excluding local audit evidence."""
    baseline = folder / "snapshots" / f"snapshot-{BASELINE}"
    verify_snapshot(baseline)
    inputs = load_inputs()
    records, _, national_ids = read_reports(folder, inputs, "TX")
    histories = periods_by_identity(records, national_ids)
    for year in inputs.releases:
        cohort_quality([row for row in records if row.cohort == year])
    _, pairs = compare_histories(histories)
    review = defaultdict(set)
    for pair in pairs:
        for end in ("earlier", "later"):
            review[pair[end]].update(pair["flags"])
    reread = {row.observation_id: serialize(row, {}) for row in records}
    with (baseline / "reports.jsonl").open(encoding="utf-8") as source:
        for line in source:
            saved = json.loads(line)
            fresh = reread.pop(saved["observation_id"], None)
            if fresh is None or any(
                fresh[key] != saved[key] for key in SNAPSHOT_FIELDS
            ):
                raise PipelineError(
                    "Approved cost report differs from its pinned CMS source replay"
                )
    if reread:
        raise PipelineError("Approved snapshot omitted a Texas cost report")
    return inputs, histories, review


def pack_value(measure):
    if measure.value is None:
        return [measure.state, measure.reason, measure.raw]
    if measure.raw is not None and measure.raw != str(measure.value):
        return [measure.value, measure.raw]
    return measure.value


def make_release(folder: Path) -> tuple[dict[str, bytes], dict, list[str]]:
    inputs, histories, review = approved_records(folder)
    return project_release(inputs, histories, review, "TX", BASELINE, (2903, 620))


def project_release(inputs, histories, review, state, snapshot, expected_counts):
    payloads = {}
    index = []
    overview = []
    complete = []
    report_count = 0
    for provider, history in sorted(histories.items()):
        counts = Counter(row.cohort for row in history)
        details = []
        summaries = []
        for row in sorted(
            history,
            key=lambda item: (item.fiscal.end, item.fiscal.start, item.ordinal),
            reverse=True,
        ):
            if (
                not row.report_number
                or row.fiscal.days is None
                or row.identity["state"] != state
            ):
                raise PipelineError(
                    "Unadjudicated identity or fiscal period in approved release"
                )
            measurements = row.reported | row.derived
            flags = row.flags | (
                {"multiple_reports_in_cohort"} if counts[row.cohort] > 1 else set()
            )
            identity = row.identity
            available = sum(
                1 << i
                for i, item in enumerate(CATALOG)
                if measurements[item.id].value is not None
            )
            teaching = measurements["approved_intern_resident_fte"].value
            summaries.append(
                [
                    row.cohort,
                    row.report_number,
                    row.ordinal,
                    row.fiscal.start.isoformat(),
                    row.fiscal.end.isoformat(),
                    row.fiscal.days,
                    row.fiscal.classification,
                    identity["name"],
                    identity["city"],
                    identity["ccn_facility_type"],
                    identity["control"],
                    identity["rural_urban"],
                    measurements["reported_beds"].value,
                    Decimal(teaching) > 0 if teaching is not None else None,
                    format(available, "015x"),
                    sum(item.state == "invalid" for item in row.derived.values()),
                    sorted(flags),
                    sorted(review[row.observation_id]),
                    row.fiscal.classification == "annual_length"
                    and not flags.intersection(CONFLICTS | {COHORT_CONFLICT}),
                ]
            )
            details.append(
                [
                    row.cohort,
                    row.ordinal,
                    identity["street"],
                    identity["zip"],
                    identity["provider_type"],
                    [pack_value(measurements[item.id]) for item in CATALOG],
                ]
            )
            overview.append(
                [
                    measurements[key].value
                    for key in FINANCIAL_OVERVIEW + OPERATIONAL_OVERVIEW
                ]
            )
            report_count += 1
        index.append([provider, summaries])
        complete.append([provider, details])
        payloads[f"providers/{provider}.json"] = canonical([provider, details])
    if (report_count, len(index)) != expected_counts:
        raise PipelineError("Approved cost report totals did not reconcile")
    payloads.update(
        {
            "index.json": canonical(index),
            "overview.json": canonical(overview),
            "reports.json": canonical(complete),
        }
    )
    provenance = inputs.metadata
    manifest = {
        "version": VERSION,
        "snapshot": snapshot,
        "catalog_version": CATALOG_VERSION,
        "organization": provenance["organization"],
        "title": provenance["title"],
        "catalog_url": provenance["source_catalog"],
        "terms_url": provenance["terms_url"],
        "dictionary_url": provenance["dictionary"]["url"],
        "methodology_url": provenance["methodology"]["url"],
        "source_extract": provenance["methodology_extract_date"],
        "scope": state,
        "providers": len(index),
        "reports": report_count,
        "identity_columns": PUBLIC_IDENTITY,
        "sources": [
            {
                "cohort": year,
                "edition": source.release,
                "sha256": source.data.sha256,
                "url": source.data.url,
                "updated": source.manifest["catalog_modified_on"],
                "retrieved": source.manifest["retrieved_at_utc"],
                "period": source.manifest["catalog_temporal"],
                "records": source.record_count,
            }
            for year, source in inputs.releases.items()
        ],
        "indicators": [asdict(item) for item in CATALOG],
        "financial_overview": FINANCIAL_OVERVIEW,
        "operational_overview": OPERATIONAL_OVERVIEW,
        "artifacts": {path: signature(blob) for path, blob in payloads.items()},
    }
    payloads["manifest.json"] = canonical(manifest)
    return payloads, signature(payloads["manifest.json"]), sorted(histories)


def publish(folder: Path, check: bool) -> None:
    payloads, pin, providers = make_release(folder)
    target = ROOT / "public" / "finance"
    files = {target / relative: blob for relative, blob in payloads.items()}
    binding = ROOT / "src" / "finance"
    files[binding / "release-pin.json"] = canonical(pin)
    files[binding / "provider-ccns.json"] = canonical(providers)
    actual = {p for p in target.rglob("*") if p.is_file() or p.is_symlink()}
    if (
        actual - files.keys()
        or target.is_symlink()
        or (target / "providers").is_symlink()
    ):
        raise PipelineError("Unexpected file in the financial publication target")
    if check:
        for path, blob in files.items():
            if path.is_symlink() or not path.is_file() or path.read_bytes() != blob:
                raise PipelineError(
                    f"Financial release differs at {path.relative_to(ROOT)}"
                )
    else:
        for path, blob in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(prefix=".finance-", dir=path.parent) as stage:
                staged = Path(stage) / path.name
                staged.write_bytes(blob)
                staged.replace(path)
    print(
        f"{'Verified' if check else 'Generated'} {len(payloads)} financial assets and {len(providers)} provider links"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        publish(workspace(), args.check)
    except (OSError, PipelineError, ValueError) as exc:
        print(f"Financial release: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
