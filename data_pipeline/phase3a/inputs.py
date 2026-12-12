"""Validate source pins, acquire bounded downloads, and verify a local cache."""

import json
import re
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
from zipfile import BadZipFile, ZipFile

from ..sources import Artifact, PipelineError, safe_directory, verify_file, write_json
from .indicators import INDICATORS

ROOT = Path(__file__).resolve().parents[2]
LOCK = Path(__file__).with_name("sources.json")
WORKSPACE = ROOT / ".hospital-data" / "phase3a"
CENSUS_HOST = "www2.census.gov"


def official_url(value: str) -> bool:
    parsed = urlsplit(value)
    return (
        parsed.scheme == "https"
        and parsed.netloc == CENSUS_HOST
        and parsed.path.startswith(("/geo/tiger/", "/programs-surveys/"))
        and not (parsed.query or parsed.fragment)
    )


def load_lock(path: Path = LOCK) -> tuple[dict, dict[str, Artifact]]:
    try:
        lock = json.loads(path.read_text(encoding="utf-8"))
        if lock["version"] != "1.0.0" or not re.fullmatch(
            r"[0-9]{2}", lock["state_fips"]
        ):
            raise ValueError("Unsupported population source lock")
        pins = {}
        if set(lock["sources"]) != {"pl2020", "acs2024", "tiger2020", "tiger2024"}:
            raise ValueError("Incomplete population source lock")
        state = lock["state_fips"]
        abbreviation = lock["state_abbreviation"]
        if not re.fullmatch("[A-Z]{2}", abbreviation):
            raise ValueError("Invalid state abbreviation")
        expected = {
            "pl2020": {f"{abbreviation.lower()}2020.pl.zip"},
            "acs2024": {
                "Geos20245YR.txt",
                "ACS20245YR_Table_Shells.txt",
                *(f"acsdt5y2024-{item.table.lower()}.dat" for item in INDICATORS),
            },
            **{
                f"tiger{year}": {
                    f"tl_{year}_us_state.zip",
                    f"tl_{year}_us_county.zip",
                    f"tl_{year}_{state}_tract.zip",
                    f"tl_{year}_{state}_bg.zip",
                }
                for year in (2020, 2024)
            },
        }
        expected["tiger2020"].add(f"tl_2020_{state}_tabblock20.zip")
        for source_id, source in lock["sources"].items():
            for key in (
                "organization",
                "title",
                "release",
                "coverage",
                "resolution",
                "terms_url",
                "documentation_url",
                "redistribution",
                "cadence",
                "limitations",
                "processing",
            ):
                if not isinstance(source[key], str) or not source[key].strip():
                    raise ValueError(f"{source_id}: missing {key}")
            dates = [
                date.fromisoformat(source[key])
                for key in ("period_start", "period_end", "published_on")
            ]
            vintage = 2020 if source_id.endswith("2020") else 2024
            if dates[0] > dates[1] or source["geography_vintage"] != vintage:
                raise ValueError(f"{source_id}: invalid period or vintage")
            for key in ("terms_url", "documentation_url"):
                url = urlsplit(source[key])
                if url.scheme != "https" or url.netloc not in {
                    CENSUS_HOST,
                    "www.census.gov",
                }:
                    raise ValueError(f"{source_id}: invalid {key}")
            if {item["filename"] for item in source["files"]} != expected[source_id]:
                raise ValueError(f"{source_id}: unexpected or missing artifact pin")
            for item in source["files"]:
                pin = Artifact(**item)
                if (
                    pin.filename in pins
                    or not re.fullmatch(
                        r"[a-zA-Z0-9][a-zA-Z0-9_.-]*\.(zip|dat|txt)", pin.filename
                    )
                    or pin.format not in {"zip", "dat", "txt"}
                    or not pin.filename.endswith("." + pin.format)
                    or urlsplit(pin.url).path.rsplit("/", 1)[-1] != pin.filename
                    or not official_url(pin.url)
                    or not re.fullmatch(r"[0-9a-f]{64}", pin.sha256)
                    or type(pin.bytes) is not int
                    or not 0 < pin.bytes <= 2_000_000_000
                ):
                    raise ValueError(
                        f"Invalid or duplicate artifact pin: {pin.filename}"
                    )
                pins[pin.filename] = pin
        return lock, pins
    except (OSError, KeyError, ValueError, TypeError, AttributeError) as error:
        raise PipelineError(f"Invalid population source lock: {error}") from error


class CensusRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not official_url(newurl):
            raise PipelineError(
                "Census download redirected outside the official source paths"
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def ensure_cache(
    workspace: Path, pins: dict[str, Artifact], *, online: bool = False
) -> Path:
    raw = safe_directory(workspace, "raw")
    opener = build_opener(CensusRedirect())
    for filename, pin in pins.items():
        path = raw / filename
        if path.is_symlink():
            raise PipelineError(f"Unsafe cached source: {filename}")
        if not path.exists() and online:
            with TemporaryDirectory(dir=raw) as staging:
                staged = Path(staging) / filename
                with (
                    opener.open(pin.url, timeout=60) as response,
                    staged.open("wb") as output,
                ):
                    if response.status != 200:
                        raise PipelineError(
                            f"{filename}: download HTTP {response.status}"
                        )
                    remaining = pin.bytes
                    while chunk := response.read(min(1024 * 1024, remaining + 1)):
                        remaining -= len(chunk)
                        if remaining < 0:
                            raise PipelineError(
                                f"{filename}: download exceeds pinned size"
                            )
                        output.write(chunk)
                verify_file(staged, pin)
                staged.replace(path)
        else:
            verify_file(path, pin)
        if online:
            receipts = safe_directory(workspace, "receipts")
            receipt = receipts / f"{filename}.json"
            if not receipt.exists():
                write_json(
                    receipt,
                    {
                        "url": pin.url,
                        "sha256": pin.sha256,
                        "bytes": pin.bytes,
                        "cache_file_mtime_utc": datetime.fromtimestamp(
                            path.stat().st_mtime, UTC
                        ).isoformat(),
                        "verified_at_utc": datetime.now(UTC).isoformat(),
                    },
                )
    return raw


@contextmanager
def archive(path: Path, required: set[str], allowed: set[str]) -> Iterator[ZipFile]:
    """Open a flat, bounded ZIP. Callers use only explicitly requested members."""
    try:
        with ZipFile(path) as bundle:
            names = set(bundle.namelist())
            if (
                len(names) != len(bundle.infolist())
                or not required <= names <= allowed
                or sum(entry.file_size for entry in bundle.infolist()) > 3_000_000_000
                or any(
                    entry.is_dir()
                    or stat.S_ISLNK(entry.external_attr >> 16)
                    or entry.flag_bits & 1
                    for entry in bundle.infolist()
                )
            ):
                raise PipelineError(
                    f"{path.name}: unexpected, unsafe or incomplete archive"
                )
            yield bundle
    except (BadZipFile, NotImplementedError) as error:
        raise PipelineError(f"{path.name}: invalid Census ZIP: {error}") from error
