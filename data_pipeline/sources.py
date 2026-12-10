"""Read the source lock, verify local bytes, and acquire missing source files."""

import csv
import hashlib
import json
import re
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

SOURCE_LOCK = Path(__file__).with_name("sources.json")
USER_AGENT = "HospitalScope public hospital research pipeline/0.2"
SOURCE_HOST = "data.cms.gov"
CHUNK_SIZE = 128 * 1024
SOURCE_IDS = {"cms-pos-qies", "cms-care-compare"}


class PipelineError(Exception):
    """An input or workflow error that can be reported without exposing its data."""


@dataclass(frozen=True)
class Artifact:
    filename: str
    url: str
    sha256: str
    bytes: int
    format: str


@dataclass(frozen=True)
class Source:
    id: str
    release: str
    data: Artifact
    dictionary: Artifact
    encoding: str
    header_sha256: str
    required_columns: tuple[str, ...]
    record_count: int
    manifest: dict


def _valid_source_url(value: str) -> bool:
    url = urlsplit(value)
    return (
        url.scheme == "https"
        and url.netloc == SOURCE_HOST
        and bool(url.path)
        and not url.fragment
    )


def _digest(value: str) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{64}", value))


def _nonempty_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _artifact(raw: dict, expected_format: str) -> Artifact:
    artifact = Artifact(**raw)
    if (
        artifact.format != expected_format
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. -]*", artifact.filename)
        or not artifact.filename.lower().endswith(f".{artifact.format}")
        or not _valid_source_url(artifact.url)
        or not _digest(artifact.sha256)
        or type(artifact.bytes) is not int
        or not 0 < artifact.bytes <= 200_000_000
    ):
        raise ValueError(f"Invalid {expected_format} artifact pin")
    return artifact


def _iso_date(value: str | None) -> None:
    if value is not None and date.fromisoformat(value).isoformat() != value:
        raise ValueError(f"Expected ISO calendar date, received {value}")


def load_sources(lock: Path = SOURCE_LOCK) -> dict[str, Source]:
    try:
        document = json.loads(lock.read_text(encoding="utf-8"))
        if document["manifest_version"] != "1.0.0":
            raise ValueError("Unsupported source manifest version")
        sources = {}
        for raw in document["sources"]:
            source_id = raw["id"]
            if source_id not in SOURCE_IDS or source_id in sources:
                raise ValueError(f"Unrecognized or duplicate source id: {source_id}")
            for field in (
                "organization",
                "title",
                "release",
                "coverage",
                "granularity",
                "terms",
                "redistribution",
                "cadence",
                "processing",
            ):
                if not _nonempty_text(raw[field]):
                    raise ValueError(f"Missing {field} for {source_id}")
            for field in ("catalog_url", "terms_url"):
                if not _valid_source_url(raw[field]):
                    raise ValueError(f"Invalid {field} for {source_id}")
            for field in (
                "catalog_reference_date",
                "published_on",
                "catalog_modified_on",
            ):
                _iso_date(raw[field])
            period = raw["reporting_period"]
            if period is not None:
                start = date.fromisoformat(period["start"])
                end = date.fromisoformat(period["end"])
                if start > end:
                    raise ValueError(f"Reversed reporting period for {source_id}")
            if (
                not isinstance(raw["limitations"], list)
                or not raw["limitations"]
                or not all(_nonempty_text(item) for item in raw["limitations"])
            ):
                raise ValueError(f"Missing limitations for {source_id}")
            if raw["encoding"] not in {"cp1252", "utf-8-sig"} or not _digest(
                raw["header_sha256"]
            ):
                raise ValueError(
                    f"Invalid CSV encoding or header signature for {source_id}"
                )
            columns = raw["required_columns"]
            if (
                not isinstance(columns, list)
                or not columns
                or not all(_nonempty_text(column) for column in columns)
                or len(set(columns)) != len(columns)
                or type(raw["record_count"]) is not int
                or raw["record_count"] <= 0
            ):
                raise ValueError(
                    f"Invalid required columns or record count for {source_id}"
                )
            sources[source_id] = Source(
                source_id,
                raw["release"],
                _artifact(raw["data"], "csv"),
                _artifact(raw["dictionary"], "pdf"),
                raw["encoding"],
                raw["header_sha256"],
                tuple(columns),
                raw["record_count"],
                raw,
            )
        if sources.keys() != SOURCE_IDS:
            raise ValueError("The source manifest must name both federal inputs")
        return sources
    except (OSError, KeyError, ValueError, TypeError) as error:
        raise PipelineError(f"Invalid source lock {lock}: {error}") from error


def header_digest(columns: list[str]) -> str:
    return hashlib.sha256("\x1f".join(columns).encode()).hexdigest()


def file_digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_file(path: Path, artifact: Artifact) -> None:
    if not path.is_file() or path.is_symlink():
        raise PipelineError(f"Missing or unsafe pinned source file: {path}")
    if path.stat().st_size != artifact.bytes:
        raise PipelineError(
            f"Unexpected size for {path.name}; download may be incomplete."
        )
    if file_digest(path) != artifact.sha256:
        raise PipelineError(
            f"SHA-256 mismatch for {path.name}; expected {artifact.sha256}."
        )
    if artifact.format == "pdf":
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise PipelineError(f"Invalid PDF header for {path.name}.")


def _csv_header(reader: Iterator[list[str]], source: Source) -> list[str]:
    header = next(reader, [])
    missing = sorted(set(source.required_columns) - set(header))
    if missing:
        raise PipelineError(
            f"{source.id}: missing required CSV columns: {', '.join(missing)}"
        )
    if len(set(header)) != len(header) or header_digest(header) != source.header_sha256:
        raise PipelineError(f"{source.id}: unexpected CSV header or column order.")
    return header


def source_rows(path: Path, source: Source) -> Iterator[tuple[int, dict[str, str]]]:
    """Yield one-based data-record ordinals, excluding the header."""
    try:
        with path.open(encoding=source.encoding, newline="") as stream:
            reader = csv.reader(stream, strict=True)
            header = _csv_header(reader, source)
            count = 0
            for count, values in enumerate(reader, start=1):
                if len(values) != len(header):
                    raise PipelineError(
                        f"{source.id}: wrong column count at record {count}."
                    )
                yield count, dict(zip(header, values, strict=True))
            if count != source.record_count:
                raise PipelineError(
                    f"{source.id}: expected {source.record_count} CSV records, found {count}."
                )
    except (OSError, UnicodeError, csv.Error) as error:
        raise PipelineError(f"{source.id}: cannot read pinned CSV: {error}") from error


def safe_directory(parent: Path, name: str) -> Path:
    path = parent / name
    if path.is_symlink() or path.resolve() != parent.resolve() / name:
        raise PipelineError(f"Unsafe workspace directory: {path}")
    path.mkdir(parents=True, exist_ok=True)
    return path


def raw_file(workspace: Path, source: Source, artifact: Artifact) -> Path:
    return (
        safe_directory(safe_directory(workspace, "raw"), source.id) / artifact.filename
    )


class _CmsRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _valid_source_url(newurl):
            raise PipelineError(
                "CMS download redirected outside the HTTPS source host."
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch(url: str):
    return build_opener(_CmsRedirects()).open(
        Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"}), timeout=60
    )


def _download_to(artifact: Artifact, staged: Path) -> None:
    # The Provider Data Catalog's CSV front door returned HTTP 403 to urllib
    # during verification. Use the project's pinned Node runtime for this URL.
    if urlsplit(artifact.url).path.startswith(
        "/provider-data/sites/default/files/resources/"
    ):
        command = [
            "node",
            str(Path(__file__).with_name("download.mjs")),
            artifact.url,
            str(staged),
            str(artifact.bytes),
        ]
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=95, check=False
        )
        if result.returncode:
            raise PipelineError(result.stderr.strip() or "CMS CSV download failed.")
        return

    with _fetch(artifact.url) as response, staged.open("xb") as stream:
        if not _valid_source_url(response.geturl()):
            raise PipelineError("Unpinned host for CMS download.")
        downloaded = 0
        while chunk := response.read(CHUNK_SIZE):
            downloaded += len(chunk)
            if downloaded > artifact.bytes:
                raise PipelineError(
                    f"Download larger than the pinned {artifact.filename}."
                )
            stream.write(chunk)


def write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False)
        + "\n",
        encoding="utf-8",
        newline="\n",
    )


def acquire_artifact(workspace: Path, source: Source, artifact: Artifact) -> Path:
    destination = raw_file(workspace, source, artifact)
    if destination.exists() or destination.is_symlink():
        verify_file(destination, artifact)
        if artifact.format == "csv":
            for _ in source_rows(destination, source):
                pass
        return destination

    try:
        with tempfile.TemporaryDirectory(
            prefix=".download-", dir=destination.parent
        ) as staging:
            staged = Path(staging) / artifact.filename
            _download_to(artifact, staged)
            verify_file(staged, artifact)
            if artifact.format == "csv":
                for _ in source_rows(staged, source):
                    pass
            acquisition = safe_directory(
                safe_directory(
                    safe_directory(workspace, "intermediate"), "acquisitions"
                ),
                source.id,
            )
            with tempfile.TemporaryDirectory(
                prefix=".receipt-", dir=acquisition
            ) as receipts:
                receipt = Path(receipts) / f"{artifact.filename}.json"
                write_json(
                    receipt,
                    {
                        "source_id": source.id,
                        "release": source.release,
                        "filename": artifact.filename,
                        "download_url": artifact.url,
                        "sha256": artifact.sha256,
                        "bytes": artifact.bytes,
                        "retrieved_at_utc": datetime.now(UTC).isoformat(
                            timespec="seconds"
                        ),
                    },
                )
                # A receipt failure must leave the cache empty so acquisition can retry.
                receipt.replace(acquisition / receipt.name)
                staged.replace(destination)
    except (OSError, HTTPException, subprocess.SubprocessError) as error:
        raise PipelineError(
            f"Could not acquire {artifact.filename} from {artifact.url}: {error}"
        ) from error
    return destination
