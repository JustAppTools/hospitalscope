"""Validated cost-report pins and checked CMS cache access."""

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from uuid import UUID

from ..sources import (
    Artifact,
    PipelineError,
    Source,
    _artifact,
    acquire_artifact,
    raw_file,
    safe_directory,
    verify_file,
)

ROOT = Path(__file__).resolve().parents[2]
LOCK = Path(__file__).with_name("pins.json")
YEARS = tuple(range(2020, 2025))


@dataclass(frozen=True)
class Inputs:
    releases: dict[int, Source]
    references: tuple[Artifact, ...]
    metadata: dict


def load_inputs(path: Path = LOCK) -> Inputs:
    from .indicators import INDICATORS
    from .reports import IDENTITY_COLUMNS

    try:
        lock = json.loads(path.read_text(encoding="utf-8"))
        if lock["version"] != "1.0.0":
            raise ValueError("unsupported lock version")
        for key in (
            "organization",
            "title",
            "coverage",
            "resolution",
            "cadence",
            "reuse",
            "quality",
            "missing",
            "processing",
        ):
            if not isinstance(lock[key], str) or not lock[key].strip():
                raise ValueError(f"missing source metadata: {key}")
        dataset = lock["source_catalog"]
        if (
            dataset
            != "https://data.cms.gov/provider-compliance/cost-reports/hospital-provider-cost-report"
            or lock["terms_url"] != "https://data.cms.gov/about"
        ):
            raise ValueError("unexpected catalog or terms URL")
        extraction = date.fromisoformat(lock["methodology_extract_date"])
        dictionary = _artifact(lock["dictionary"], "pdf")
        methodology = _artifact(lock["methodology"], "pdf")
        releases = {}
        editions = set()
        columns = tuple(IDENTITY_COLUMNS.values()) + tuple(
            item.column for item in INDICATORS
        )
        for entry in lock["releases"]:
            year = entry["cohort"]
            edition = entry["version"]
            data = _artifact(entry["data"], "csv")
            retrieved = datetime.fromisoformat(entry["retrieved_at_utc"])
            modified = date.fromisoformat(entry["catalog_modified_on"])
            created = entry["official_created_on"]
            if (
                type(year) is not int
                or year in releases
                or year not in YEARS
                or data.filename != f"CostReport_{year}_Final.csv"
                or not data.url.endswith("/" + data.filename)
                or str(UUID(edition)) != edition
                or edition in editions
                or entry["catalog_temporal"] != [f"{year}-01-01", f"{year}-12-31"]
                or not entry["catalog_label"].startswith(
                    f"Hospital Provider Cost Report : {year}-"
                )
                or retrieved.tzinfo is None
                or not extraction <= modified <= retrieved.date()
                or (
                    created is not None
                    and not extraction <= date.fromisoformat(created) <= modified
                )
                or type(entry["rows"]) is not int
                or entry["rows"] <= 0
                or type(entry["column_count"]) is not int
                or entry["column_count"] < len(columns)
                or not re.fullmatch(r"[0-9a-f]{64}", entry["header_sha256"])
            ):
                raise ValueError(f"invalid cost-report release {year}")
            editions.add(edition)
            releases[year] = Source(
                f"cost-report-{year}",
                edition,
                data,
                dictionary,
                "utf-8-sig",
                entry["header_sha256"],
                columns,
                entry["rows"],
                entry,
            )
        if tuple(sorted(releases)) != YEARS:
            raise ValueError("missing cost-report cohort")
        return Inputs(dict(sorted(releases.items())), (dictionary, methodology), lock)
    except (OSError, KeyError, TypeError, AttributeError, ValueError) as exc:
        raise PipelineError(f"Invalid cost-report source lock: {exc}") from exc


def workspace() -> Path:
    return safe_directory(safe_directory(ROOT, ".hospital-data"), "phase5a")


def acquire(folder: Path, inputs: Inputs) -> None:
    for source in inputs.releases.values():
        acquire_artifact(folder, source, source.data)
    source = inputs.releases[YEARS[0]]
    for artifact in inputs.references:
        acquire_artifact(folder, source, artifact)


def verify_references(folder: Path, inputs: Inputs) -> None:
    for artifact in inputs.references:
        verify_file(raw_file(folder, inputs.releases[YEARS[0]], artifact), artifact)
