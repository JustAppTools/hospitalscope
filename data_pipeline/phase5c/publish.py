"""Build or verify the Phase 5C projection and a local evidence report."""

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from ..phase5a.hcris import read_ledger, verified_archive
from ..phase5a.inputs import ROOT, load_inputs
from ..phase5a.inputs import workspace as financial_workspace
from ..phase5a.reports import fiscal_period
from ..phase5a.workflow import canonical
from ..phase5b.publish import BASELINE, signature
from ..phase5b.publish import publish as verify_finance
from ..sources import PipelineError, write_json
from .analysis import (
    END_WINDOW,
    METRICS,
    MINIMUM,
    YEARS,
    Observation,
    calculate_panels,
    decide,
    factors,
    pair_value_quality,
    sensitivity,
)
from .sources import EDITIONS, load, workspace

FINANCE_MANIFEST = "a8a231258a5b0e49e03bcdbb41eac0d5f01167db638d947e491c5f04cf017ea8"
VERSION = "1.0.0"


def read_finance(root: Path):
    release = root / "public" / "finance"
    manifest_blob = (release / "manifest.json").read_bytes()
    if sha256(manifest_blob).hexdigest() != FINANCE_MANIFEST:
        raise PipelineError("Phase 5C requires the approved Phase 5B manifest")
    return read_observations(release, manifest_blob)


def read_observations(release: Path, manifest_blob: bytes):
    manifest = json.loads(manifest_blob)

    def read(name):
        content = (release / name).read_bytes()
        if signature(content) != manifest["artifacts"][name]:
            raise PipelineError(f"Historical source asset differs at {name}")
        return json.loads(content)

    details = read("reports.json")
    index = read("index.json")
    positions = {d["id"]: j for j, d in enumerate(manifest["indicators"])}
    observations = []
    for (ccn, summaries), (detail_ccn, histories) in zip(index, details, strict=True):
        if ccn != detail_ccn:
            raise PipelineError("Source CCN grouping mismatch")
        for summary, detail in zip(summaries, histories, strict=True):
            cohort, number, ordinal, start, end = summary[:5]
            if detail[:2] != [cohort, ordinal]:
                raise PipelineError("Source observations cannot be aligned")
            selected = []
            for metric in METRICS:
                value = detail[-1][positions[metric]]
                selected.append(
                    (value[0] if len(value) == 2 else None)
                    if isinstance(value, list)
                    else value
                )
            edition = manifest["sources"][cohort - 2020]["edition"]
            observations.append(
                Observation(
                    len(observations),
                    f"cms-cost-report:{edition}:{number}:{ordinal}",
                    ccn,
                    cohort,
                    number,
                    date.fromisoformat(start),
                    date.fromisoformat(end),
                    summary[18],
                    summary[9],
                    summary[10],
                    summary[11],
                    summary[12],
                    summary[13],
                    tuple(summary[16]),
                    tuple(selected),
                )
            )
    if len(observations) != manifest["reports"] or len(
        {r.id for r in observations}
    ) != len(observations):
        raise PipelineError("Source observation counts differ")
    return manifest, observations


def evidence_ledger(snapshot: Path, observations: list[Observation], events: dict):
    with (snapshot / "history-pairs.jsonl").open(encoding="utf-8") as source:
        return evaluate_pairs(observations, events, map(json.loads, source))


def evaluate_pairs(observations, events, pairs):
    indexed = {row.id: row for row in observations}
    ledger = []
    for saved in pairs:
        first, second = indexed[saved["earlier"]], indexed[saved["later"]]
        state, reasons, matches = decide(
            first, second, saved, events.get(first.ccn, [])
        )
        ledger.append(
            [
                first.index,
                second.index,
                state,
                reasons,
                matches,
                saved["structural_candidate"],
            ]
        )
    keys = {(row[0], row[1]) for row in ledger}
    if len(ledger) != len(observations) - len({row.ccn for row in observations}) or len(
        keys
    ) != len(ledger):
        raise PipelineError("Pair ledger lost or duplicated observations")
    return ledger


def local_hcris(folder: Path, observations, decisions):
    lock = load_inputs().metadata["hcris_fy2024"]
    path = folder / "hcris" / lock["filename"]
    if not path.is_file():
        return {"state": "archive_unavailable"}
    with verified_archive(path, lock) as archive:
        rows = read_ledger(archive)
    by_interval = defaultdict(set)
    for row in rows.values():
        period = fiscal_period(row.start, row.end)
        by_interval[row.provider, period.start, period.end].add(row.number)
    matches = Counter()
    alternate = set()
    for row in observations:
        if row.cohort != 2024:
            continue
        ids = by_interval[row.ccn, row.start, row.end]
        if row.number in ids:
            matches["exact"] += 1
        elif ids:
            matches["alternate"] += 1
            alternate.add(row.index)
        else:
            matches["no_candidate"] += 1
    return {
        "state": "verified_separate_extract",
        "rows": dict(matches),
        "structural_pairs_incident_to_alternate_id": sum(
            state == "structural_only" and (first in alternate or second in alternate)
            for first, second, state, *_ in decisions
        ),
    }


def public_sources(lock):
    chow = lock["chow"]
    cpi = lock["cpi"]
    return {
        "chow": {
            **{
                key: chow[key]
                for key in ("publisher", "title", "catalog", "terms", "coverage")
            },
            "releases": {
                name: {
                    key: chow["releases"][name][key]
                    for key in (
                        "edition",
                        "url",
                        "sha256",
                        "retrieved",
                        "effective_period",
                        "catalog_period",
                        "catalog_modified",
                        "rows",
                    )
                }
                for name in EDITIONS
            },
            "dictionary": chow["references"]["chow-dictionary.pdf"]["url"],
            "guidance": chow["references"]["chow-guidance.pdf"]["url"],
        },
        "cpi": {
            key: cpi[key]
            for key in (
                "publisher",
                "title",
                "series",
                "url",
                "terms",
                "retrieved",
                "observations_sha256",
                "reference",
                "base",
                "month_bounds",
            )
        },
    }


def make_release(folder: Path, acquire: bool = False) -> tuple[dict, dict]:
    finance = financial_workspace()
    verify_finance(finance, check=True)
    manifest, observations = read_finance(ROOT)
    lock, cpi, market, all_events, source_qa = load(
        folder, {row.ccn for row in observations}, acquire
    )
    snapshot = finance / "snapshots" / f"snapshot-{BASELINE}"
    first_month = min(row.start for row in observations).isoformat()[:7]
    last_month = max(row.end for row in observations).isoformat()[:7]
    if (
        sorted(cpi["months"])[0] != first_month
        or sorted(cpi["months"])[-1] != last_month
    ):
        raise PipelineError("CPI source period differs from actual fiscal bounds")
    decisions = evidence_ledger(snapshot, observations, all_events)
    return project_history(
        manifest,
        FINANCE_MANIFEST,
        observations,
        decisions,
        lock,
        cpi,
        market,
        all_events,
        {
            "source_qa": source_qa,
            "hcris_revision_sensitivity": local_hcris(finance, observations, decisions),
        },
    )


def project_history(
    manifest,
    finance_digest,
    observations,
    decisions,
    lock,
    cpi,
    market,
    events,
    audit,
    peer_subjects=None,
):
    reference = Fraction(cpi["reference"])
    cache = {}
    factors_by_row = []
    for observation in observations:
        period = observation.start, observation.end
        if period not in cache:
            cache[period] = factors(*period, cpi["months"], reference)
        factors_by_row.append(cache[period])
    size, panels = calculate_panels(observations, decisions, factors_by_row)
    findings = sensitivity(
        observations, decisions, factors_by_row, market, peer_subjects
    )
    local = {
        **audit,
        "organizational_evidence_provider_count": len(events),
        "pair_original_candidates": sum(row[-1] for row in decisions),
        "comparison_pairs": len(decisions),
        "paired_measurements": pair_value_quality(
            observations,
            decisions,
            factors_by_row,
            {
                definition["id"]: definition["unit"]
                for definition in manifest["indicators"]
            },
        ),
        "panels": size,
        **findings,
    }
    # Keep report identities and values in the 5B release. Use positions for the small analytical overlay.
    periods = sorted(cache)
    period_index = {period: i for i, period in enumerate(periods)}
    values = {
        "evidence.json": {
            "periods": [
                [start.isoformat(), end.isoformat(), *cache[start, end]]
                for start, end in periods
            ],
            "factor_index": [period_index[row.start, row.end] for row in observations],
            "decisions": decisions,
            "events": events,
        },
        "panels.json": {
            "coverage": size,
            "panels": panels,
            "sensitivity": {
                k: findings[k]
                for k in ("pair_states", "flow_timing_expense", "peer_examples")
            },
        },
        "peer-values.json": [row.values for row in observations],
    }
    files = {name: canonical(content) for name, content in values.items()}
    approved = {
        "version": VERSION,
        "financial_release_sha256": finance_digest,
        "protocol_sha256": sha256(
            (ROOT / "docs" / "PHASE_5C_PROTOCOL.md").read_bytes()
        ).hexdigest(),
        "sources": public_sources(lock),
        "period_years": YEARS,
        "rules": {"peer_minimum": MINIMUM, "end_date_window_days": END_WINDOW},
        "report_count": len(observations),
        "provider_count": manifest["providers"],
        "measures": list(METRICS.items()),
        "artifacts": {name: signature(blob) for name, blob in files.items()},
    }
    files["manifest.json"] = canonical(approved)
    return files, local


def publish(folder: Path, check: bool = False, acquire: bool = False) -> None:
    names, research = make_release(folder, acquire)
    public = ROOT / "public" / "financial-history"
    files = {public / key: blob for key, blob in names.items()}
    files[ROOT / "src" / "finance" / "history" / "release-pin.json"] = canonical(
        signature(names["manifest.json"])
    )
    if public.is_symlink() or (set(public.glob("*")) - set(files)):
        raise PipelineError("Unexpected asset in the historical publication target")
    for path, blob in files.items():
        if check:
            if not path.is_file() or path.is_symlink() or path.read_bytes() != blob:
                raise PipelineError(
                    f"Historical asset differs at {path.relative_to(ROOT)}"
                )
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=path.parent) as temp:
                staged = Path(temp) / path.name
                staged.write_bytes(blob)
                staged.replace(path)
    write_json(folder / "research-findings.json", research)
    print(
        f"{'Verified' if check else 'Generated'} {len(names)} Phase 5C assets. Manifest {signature(names['manifest.json'])['sha256']}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--acquire", action="store_true", help="Fetch missing approved federal inputs"
    )
    args = parser.parse_args()
    try:
        publish(workspace(), check=args.check, acquire=args.acquire)
        return 0
    except (PipelineError, OSError, ValueError, KeyError) as exc:
        print(f"HospitalScope Phase 5C: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
