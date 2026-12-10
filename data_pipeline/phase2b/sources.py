"""Verify locked inputs and read the state workbook without extracting archives."""

import hashlib
import json
import re
import subprocess
import tempfile
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from ..records import ccn
from ..sources import (
    PipelineError,
    file_digest,
    load_sources,
    raw_file,
    safe_directory,
    source_rows,
    verify_file,
    write_json,
)
from .model import CARE_SOURCE, HHSC_SOURCE, POS_SOURCE, Observation

BASELINE = "snapshot-d2f559a4bcfc35b71e1b61cedec1127fca83e426e0aa73d244d766aebb99076a"
PIN_FILE = Path(__file__).with_name("pins.json")
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
MAX_XML_BYTES = 12_000_000
HHSC_COLUMNS = frozenset(
    {
        "NAME",
        "LICENSE_NUMBER",
        "CCN_NUMBER",
        "EFFECTIVE_DATE",
        "EXPIRATION_DATE",
        "ADDRESS",
        "CITY",
        "STATE",
        "ZIP",
        "COUNTY",
        "TYPE_OFFACILITY",
    }
)
ALLOWED_HOSTS = frozenset(
    {
        "www.hhs.texas.gov",
        "tigerweb.geo.census.gov",
        "www2.census.gov",
        "services8.arcgis.com",
    }
)


def read_pins() -> dict:
    return json.loads(PIN_FILE.read_text(encoding="utf-8"))


def verify_pin(path: Path, pin: dict) -> None:
    if (
        not path.is_file()
        or path.is_symlink()
        or path.stat().st_size != pin["bytes"]
        or file_digest(path) != pin["sha256"]
    ):
        raise PipelineError(f"Missing or different pinned Phase 2B artifact: {path}")


def acquire(inputs: Path, pins: dict) -> None:
    receipts = safe_directory(inputs.parent, "input-receipts")
    for filename, pin in pins["artifacts"].items():
        if not re.fullmatch(r"[a-z0-9._-]+", filename) or filename in {".", ".."}:
            raise PipelineError("Invalid pinned input filename.")
        path = inputs / filename
        if path.exists() or path.is_symlink():
            verify_pin(path, pin)
            continue
        origin = urlsplit(pin["url"])
        if origin.scheme != "https" or origin.netloc not in ALLOWED_HOSTS:
            raise PipelineError("Unapproved Phase 2B source origin.")
        with tempfile.TemporaryDirectory(prefix=".download-", dir=inputs) as temporary:
            staging = Path(temporary) / filename
            result = subprocess.run(
                [
                    "node",
                    str(Path(__file__).with_name("fetch.mjs")),
                    pin["url"],
                    str(staging),
                    str(pin["bytes"]),
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=105,
            )
            if result.returncode:
                raise PipelineError(f"{filename}: {result.stderr.strip()}")
            verify_pin(staging, pin)
            write_json(
                receipts / f"{filename}.json",
                {
                    "url": pin["url"],
                    "sha256": pin["sha256"],
                    "bytes": pin["bytes"],
                    "retrieved_at_utc": datetime.now(UTC).isoformat(timespec="seconds"),
                },
            )
            staging.replace(path)


def _xml(archive: ZipFile, member: str) -> ElementTree.Element:
    info = archive.getinfo(member)
    if (
        sum(item.filename == member for item in archive.infolist()) != 1
        or info.file_size > MAX_XML_BYTES
    ):
        raise PipelineError(f"Unsafe workbook XML member: {member}")
    with archive.open(info) as stream:
        data = stream.read(MAX_XML_BYTES + 1)
    # This source's XML is UTF-8. Reject DTDs before passing bytes to the parser.
    try:
        header = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise PipelineError(
            f"Unexpected encoding for workbook member {member}."
        ) from error
    if len(data) > MAX_XML_BYTES or "\x00" in header or "<!" in header.upper():
        raise PipelineError(f"Unsupported XML declaration in workbook member {member}.")
    return ElementTree.fromstring(data)


def _xlsx_rows(path: Path) -> Iterator[tuple[int, dict[str, str]]]:
    try:
        with ZipFile(path) as archive:
            strings = [
                "".join(node.text or "" for node in item.iter(NS + "t"))
                for item in _xml(archive, "xl/sharedStrings.xml").findall(NS + "si")
            ]
            sheet = _xml(archive, "xl/worksheets/sheet1.xml")
            headers: dict[str, str] = {}
            for row in sheet.iter(NS + "row"):
                cells = {}
                for cell in row.findall(NS + "c"):
                    tag = re.fullmatch(r"([A-Z]+)[0-9]+", cell.get("r", ""))
                    if tag is None:
                        raise PipelineError("Invalid Excel cell reference.")
                    letter = tag.group(1)
                    if headers and letter not in headers:
                        continue
                    value = cell.findtext(NS + "v") or ""
                    if cell.get("t") == "s":
                        index = int(value)
                        if not 0 <= index < len(strings):
                            raise PipelineError("Invalid Excel shared-string index.")
                        value = strings[index]
                    elif cell.get("t") == "inlineStr":
                        value = "".join(node.text or "" for node in cell.iter(NS + "t"))
                    cells[letter] = value
                if not headers and HHSC_COLUMNS.issubset(
                    value.strip() for value in cells.values()
                ):
                    headers = {
                        key: value.strip()
                        for key, value in cells.items()
                        if value.strip() in HHSC_COLUMNS
                    }
                elif headers:
                    fields = {name: cells.get(key, "") for key, name in headers.items()}
                    if fields["NAME"].strip():
                        yield int(row.attrib["r"]), fields
            if not headers:
                raise PipelineError(
                    "HHSC workbook is missing the expected facility headers."
                )
    except (BadZipFile, KeyError, ValueError, ElementTree.ParseError) as error:
        raise PipelineError(f"Invalid pinned HHSC workbook: {error}") from error


def _workbook_date(raw: str) -> date | None:
    if re.fullmatch(r"[0-9]{5}(?:\.0+)?", raw):
        return date(1899, 12, 30) + timedelta(days=int(raw.split(".")[0]))
    if match := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", raw):
        month, day, year = map(int, match.groups())
        try:
            return date(year, month, day)
        except ValueError:
            return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _ccn(raw: str) -> str | None:
    candidate = ccn(raw)
    return candidate["value"] if candidate["state"] == "known" else None


def read_hhsc(path: Path, pin: dict) -> list[Observation]:
    verify_pin(path, pin)
    release = date.fromisoformat(pin["as_of"])
    records = [
        Observation(
            ref=f"{HHSC_SOURCE}:{pin['sha256']}:{line}",
            source=HHSC_SOURCE,
            as_of=release,
            name=row["NAME"],
            ccn=_ccn(row["CCN_NUMBER"]),
            license_id=row["LICENSE_NUMBER"].strip() or None,
            raw_address=(row["ADDRESS"], row["CITY"], row["STATE"], row["ZIP"]),
            service_class=row["TYPE_OFFACILITY"],
            effective=_workbook_date(row["EFFECTIVE_DATE"]),
            expires=_workbook_date(row["EXPIRATION_DATE"]),
            reported_identifier=row["CCN_NUMBER"],
            reported_license_id=row["LICENSE_NUMBER"],
            reported_county=row["COUNTY"],
        )
        for line, row in _xlsx_rows(path)
    ]
    if len(records) != pin["records"]:
        raise PipelineError(
            f"Expected {pin['records']} HHSC rows, found {len(records)}."
        )
    return records


def read_federal(workspace: Path) -> tuple[list[Observation], list[dict]]:
    snapshot = workspace / "normalized" / BASELINE
    provenance = json.loads((snapshot / "provenance.json").read_text(encoding="utf-8"))
    expected = provenance["output_sha256"]
    manifest_hashes = {
        **expected,
        "provenance.json": file_digest(snapshot / "provenance.json"),
    }
    token = hashlib.sha256(
        json.dumps(manifest_hashes, sort_keys=True).encode()
    ).hexdigest()
    if f"snapshot-{token}" != BASELINE:
        raise PipelineError(
            "Phase 2A provenance no longer matches its verified snapshot."
        )
    for name, digest in expected.items():
        if name != Path(name).name or file_digest(snapshot / name) != digest:
            raise PipelineError(
                "Phase 2A data file no longer matches its verified snapshot."
            )
    sources = load_sources()
    pos, care = sources[POS_SOURCE], sources[CARE_SOURCE]
    pos_date = date.fromisoformat(pos.manifest["reporting_period"]["end"])
    care_date = date.fromisoformat(care.manifest["published_on"])
    inventory = json.loads((snapshot / "inventory.json").read_text(encoding="utf-8"))[
        "records"
    ]
    rows = []
    for record in inventory:
        original = record["source"]["original"]
        rows.append(
            Observation(
                ref=record["record_id"],
                source=POS_SOURCE,
                as_of=pos_date,
                name=original["FAC_NAME"],
                ccn=record["ccn"]["value"]
                if record["ccn"]["state"] == "known"
                else None,
                license_id=None,
                raw_address=tuple(
                    original[key]
                    for key in ("ST_ADR", "CITY_NAME", "STATE_CD", "ZIP_CD")
                ),
                classification=record["classification"]["value"],
                program_status=record["certification_status"]["value"]
                or record["certification_status"]["state"],
                county=record["address"]["county_fips"]["value"],
                effective=date.fromisoformat(record["status_effective_date"]["value"])
                if record["status_effective_date"]["state"] == "known"
                else None,
                participation=record["program_participation"]["value"],
                reported_identifier=original["PRVDR_NUM"],
            )
        )
    care_path = raw_file(workspace, care, care.data)
    verify_file(care_path, care.data)
    for line, original in source_rows(care_path, care):
        if original["State"].strip().upper() != "TX":
            continue
        rows.append(
            Observation(
                ref=f"{CARE_SOURCE}:{care.data.sha256}:{line}",
                source=CARE_SOURCE,
                as_of=care_date,
                name=original["Facility Name"],
                ccn=_ccn(original["Facility ID"]),
                license_id=None,
                raw_address=tuple(
                    original[key]
                    for key in ("Address", "City/Town", "State", "ZIP Code")
                ),
                service_class=original["Hospital Type"],
                reported_identifier=original["Facility ID"],
                emergency={"Yes": True, "No": False}.get(
                    original["Emergency Services"].strip()
                ),
            )
        )
    return rows, inventory


def input_directory(workspace: Path) -> Path:
    return safe_directory(safe_directory(workspace, "campus"), "inputs")
