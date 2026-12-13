"""Pinned CMS transaction and price series inputs."""

import csv
import io
import json
import re
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

from ..phase5a.inputs import ROOT
from ..phase5a.workflow import canonical
from ..sources import (
    Artifact,
    PipelineError,
    Source,
    safe_directory,
    source_rows,
    verify_file,
    write_json,
)

PINS = Path(__file__).with_name("pins.json")
EDITIONS = ("chow-2022q1", "chow-2025q1", "chow-2026q3")
TYPES = {"CH": "CHANGE OF OWNERSHIP", "AM": "ACQUISITION/MERGER", "CO": "CONSOLIDATION"}
ROLES = ("BUYER", "SELLER")
CCN = re.compile(r"[0-9]{2}[0-9A-Z]{4}")
REQUIRED_CHOW = (
    "CHOW TYPE CODE",
    "CHOW TYPE TEXT",
    "EFFECTIVE DATE",
    *(
        f"{field} - {role}"
        for role in ROLES
        for field in ("CCN", "ENROLLMENT ID", "ASSOCIATE ID")
    ),
)
INPUT_HOSTS = {"data.cms.gov", "www.cms.gov", "api.bls.gov"}


def workspace() -> Path:
    return safe_directory(safe_directory(ROOT, ".hospital-data"), "phase5c")


def url_allowed(url: str) -> bool:
    parsed = urlsplit(url)
    return (
        parsed.scheme == "https"
        and parsed.netloc in INPUT_HOSTS
        and not parsed.fragment
    )


class FederalRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not url_allowed(newurl):
            raise PipelineError("Source redirected outside the allowed federal hosts")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def artifact(pin: dict) -> Artifact:
    name = pin["filename"]
    fmt = Path(name).suffix.lstrip(".")
    if (
        not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name)
        or not re.fullmatch(r"[a-f0-9]{64}", pin["sha256"])
        or not url_allowed(pin["url"])
        or type(pin["bytes"]) is not int
        or not 0 < pin["bytes"] < 2_000_000
        or fmt not in {"csv", "json", "zip", "pdf"}
    ):
        raise PipelineError("Unexpected Phase 5C input pin")
    return Artifact(name, pin["url"], pin["sha256"], pin["bytes"], fmt)


def read_cpi(blob: bytes, pin: dict) -> dict:
    try:
        response = json.loads(blob)
        series = response["Results"]["series"]
        if response["status"] != "REQUEST_SUCCEEDED" or [
            item["seriesID"] for item in series
        ] != [pin["series"]]:
            raise ValueError("unexpected series")
        start, end = pin["month_bounds"]
        months = {}
        reference = None
        for row in series[0]["data"]:
            year, period, value = (row[key] for key in ("year", "period", "value"))
            month = f"{year}-{period[1:]}"
            if (year, period) == ("2024", "M13"):
                if reference is not None:
                    raise ValueError("duplicate reference")
                reference = value
            if re.fullmatch(r"M(?:0[1-9]|1[0-2])", period) and start <= month <= end:
                if month in months or not re.fullmatch(r"[1-9][0-9]*\.[0-9]{3}", value):
                    raise ValueError("duplicate or missing selected month")
                months[month] = value
        payload = {"months": months, "reference": reference}
        if (
            reference != pin["reference"]
            or sha256(canonical(payload)).hexdigest() != pin["observations_sha256"]
        ):
            raise ValueError("approved CPI observations differ")
        return payload
    except (AttributeError, TypeError, ValueError, KeyError) as exc:
        raise PipelineError(f"CPI-U source verification failed: {exc}") from exc


def pinned_file(folder: Path, pin: dict, acquire: bool = False) -> Path:
    expected = artifact(pin)
    destination = safe_directory(folder, "raw") / expected.filename

    def verify(path: Path) -> None:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 2_000_000:
            raise PipelineError(f"Unsafe or missing pinned input {expected.filename}")
        if "observations_sha256" in pin:
            # The BLS API includes volatile response timing and outside-window observations.
            read_cpi(path.read_bytes(), pin)
        else:
            verify_file(path, expected)

    retrieved = pin["retrieved"]
    if acquire and not destination.exists() and not destination.is_symlink():
        with TemporaryDirectory(dir=destination.parent) as temporary:
            staged = Path(temporary) / expected.filename
            opener = build_opener(FederalRedirects())
            with opener.open(
                Request(
                    expected.url, headers={"User-Agent": "HospitalScope research/1.0"}
                ),
                timeout=30,
            ) as response:
                staged.write_bytes(response.read(2_000_001))
            verify(staged)
            staged.replace(destination)
            retrieved = datetime.now(UTC).isoformat()
    verify(destination)
    if acquire:
        receipt = safe_directory(folder, "receipts") / (expected.filename + ".json")
        if not receipt.exists():
            write_json(
                receipt,
                {
                    "url": expected.url,
                    "retrieved": retrieved,
                    "bytes": destination.stat().st_size,
                    "sha256": sha256(destination.read_bytes()).hexdigest(),
                },
            )
    return destination


def read_chow(path: Path, source: Source, known: set[str]):
    events = defaultdict(list)
    flags = Counter()
    periods = []
    for ordinal, row in source_rows(path, source):
        kind = row["CHOW TYPE CODE"]
        if TYPES.get(kind) != row["CHOW TYPE TEXT"] or kind not in TYPES:
            raise PipelineError(
                f"Unrecognized CHOW transaction type at record {ordinal}"
            )
        try:
            raw_date = row["EFFECTIVE DATE"]
            effective = datetime.strptime(raw_date, "%m/%d/%Y")
            if effective.strftime("%m/%d/%Y") != raw_date or effective.year < 2016:
                raise ValueError("invalid effective date")
        except ValueError as exc:
            raise PipelineError(
                f"Invalid CHOW effective date at record {ordinal}"
            ) from exc
        day = effective.date().isoformat()
        periods.append(day)
        flags[f"rows_{kind}"] += 1
        for role in ROLES:
            ccn = row[f"CCN - {role}"].strip().upper()
            if not CCN.fullmatch(ccn):
                flags[f"{role.lower()}_unusable_ccn"] += 1
            elif ccn in known:
                events[ccn, day, kind, role.lower()].append((source.id, ordinal))
                flags[f"{role.lower()}_linked"] += 1
        if all(CCN.fullmatch(row[f"CCN - {role}"].strip().upper()) for role in ROLES):
            buyer, seller = (row[f"CCN - {role}"].strip().upper() for role in ROLES)
            if buyer in known or seller in known:
                flags["same_ccn" if buyer == seller else "different_ccn"] += 1
                for field in ("ENROLLMENT ID", "ASSOCIATE ID"):
                    a, b = (row[f"{field} - {role}"].strip() for role in ROLES)
                    if a and b and a != b:
                        flags[f"distinct_{field.lower().replace(' ', '_')}"] += 1
    if (
        not periods
        or [min(periods), max(periods)] != source.manifest["effective_period"]
    ):
        raise PipelineError("CHOW effective dates differ from the pinned scope")
    return events, dict(flags)


def read_market(path: Path, pin: dict) -> dict[str, str]:
    with ZipFile(path) as archive:
        if set(archive.namelist()) != {
            pin["member"],
            pin["member"].replace(".csv", ".xlsx"),
        }:
            raise PipelineError("Unexpected CMS market basket archive members")
        entry = archive.getinfo(pin["member"])
        if entry.file_size > 100_000:
            raise PipelineError("Unexpected market basket workbook size")
        rows = list(csv.reader(io.StringIO(archive.read(entry).decode("utf-8-sig"))))
    if rows[2][0] != "2023-based Inpatient Hospital:" or rows[3][0] != "Index Levels":
        raise PipelineError("Unexpected CMS operating market basket series")
    values = {}
    for label, value in zip(rows[1][1:], rows[3][1:], strict=True):
        quarter = "-".join(label.split())
        if (
            re.fullmatch(r"20[0-9]{2}-Q[1-4]", quarter)
            and quarter <= pin["historical_through"]
        ):
            if quarter in values or not re.fullmatch(r"[0-9]+\.[0-9]{3}", value):
                raise PipelineError("Invalid historical market basket observation")
            values[quarter] = value
    return values


def load(folder: Path, known: set[str], acquire: bool = False):
    lock = json.loads(PINS.read_bytes())
    chow = lock["chow"]
    if set(chow["releases"]) != set(EDITIONS) or lock["cpi"]["series"] != "CUUR0000SA0":
        raise PipelineError("Unexpected historical source allowlist")
    for metadata in chow["references"].values():
        pinned_file(folder, metadata, acquire)
    dictionary = artifact(chow["references"]["chow-dictionary.pdf"])
    all_events = defaultdict(list)
    quality = {}
    for name in EDITIONS:
        pin = chow["releases"][name]
        source = Source(
            name,
            pin["edition"],
            artifact(pin),
            dictionary,
            pin["encoding"],
            pin["header_sha256"],
            REQUIRED_CHOW,
            pin["rows"],
            pin,
        )
        events, quality[name] = read_chow(
            pinned_file(folder, pin, acquire), source, known
        )
        for key, references in events.items():
            all_events[key].extend(references)
    by_ccn = defaultdict(list)
    for (ccn, day, kind, role), references in sorted(all_events.items()):
        by_ccn[ccn].append([day, kind, role, sorted(references)])
    cpi = lock["cpi"]
    cpi_values = read_cpi(pinned_file(folder, cpi, acquire).read_bytes(), cpi)
    basket = read_market(pinned_file(folder, lock["market"], acquire), lock["market"])
    return lock, cpi_values, basket, dict(by_ccn), quality


def iso_day(value: str) -> date:
    return date.fromisoformat(value)
