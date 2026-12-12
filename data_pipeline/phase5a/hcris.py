"""Compare selected PUF cells and report metadata to the separate HCRIS extract."""

import csv
import io
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from ..sources import Artifact, PipelineError, source_rows, verify_file
from .indicators import measure
from .reports import fiscal_period, parse_date

ARCHIVE_URL = "https://downloads.cms.gov/FILES/HCRIS/HOSP10FY2024.ZIP"
MEMBERS = ("HOSP10_2024_rpt.csv", "HOSP10_2024_nmrc.csv", "HOSP10_2024_alpha.csv")
STATUS = {
    "1": "as_submitted",
    "2": "settled_without_audit",
    "3": "settled_with_audit",
    "4": "reopened",
    "5": "amended",
}
CELLS = {
    (b"G300000", b"00300", b"00100"): "Net Patient Revenue",
    (b"G300000", b"00400", b"00100"): "Less Total Operating Expense",
    (b"G300000", b"02900", b"00100"): "Net Income",
}


@dataclass(frozen=True, slots=True)
class LedgerReport:
    number: str
    provider: str
    start: str
    end: str
    status_raw: str
    processed: str
    initial_report_indicator: str
    last_report_indicator: str
    transmittal: str
    contractor_received: str
    contractor_created: str
    notice_of_program_reimbursement: str


def read_ledger(archive: ZipFile) -> dict[str, LedgerReport]:
    records = {}
    with archive.open(MEMBERS[0]) as source:
        for ordinal, row in enumerate(
            csv.reader(io.TextIOWrapper(source, encoding="ascii"), strict=True), 1
        ):
            if (
                len(row) != 18
                or not re.fullmatch(r"[0-9]{1,18}", row[0])
                or row[0] in records
            ):
                raise PipelineError(f"Invalid HCRIS report ledger at record {ordinal}")
            record = LedgerReport(
                *(row[index] for index in (0, 2, 5, 6, 4, 7, 8, 9, 10, 17, 13, 15))
            )
            if not fiscal_period(record.start, record.end).days:
                raise PipelineError(f"Invalid HCRIS fiscal dates at record {ordinal}")
            records[record.number] = record
    return records


def verified_archive(path: Path, metadata: dict) -> ZipFile:
    pin = Artifact(
        **{
            key: metadata[key]
            for key in ("filename", "url", "sha256", "bytes", "format")
        }
    )
    if (
        pin.filename != "HOSP10FY2024.ZIP"
        or pin.url != ARCHIVE_URL
        or pin.format != "zip"
        or not re.fullmatch(r"[0-9a-f]{64}", pin.sha256)
        or type(pin.bytes) is not int
        or not 0 < pin.bytes <= 200_000_000
        or set(metadata["members"]) != set(MEMBERS)
    ):
        raise PipelineError("Unexpected HCRIS FY 2024 archive pin")
    verify_file(path, pin)
    archive = ZipFile(path)
    entries = archive.infolist()
    if (
        len(entries) != len(MEMBERS)
        or {item.filename: item.file_size for item in entries} != metadata["members"]
        or sum(item.file_size for item in entries) > 900_000_000
    ):
        archive.close()
        raise PipelineError("Unexpected HCRIS FY 2024 archive members")
    return archive


def audit(path: Path, metadata: dict, puf_path: Path, source, state: str) -> dict:
    verify_file(puf_path, source.data)
    rows = {}
    for _, row in source_rows(puf_path, source):
        if row["State Code"] != state:
            continue
        if row["rpt_rec_num"] in rows:
            raise PipelineError("Repeated PUF report number in the audit scope")
        rows[row["rpt_rec_num"]] = row
    try:
        with verified_archive(path, metadata) as archive:
            ledger = read_ledger(archive)
            with archive.open(MEMBERS[2]) as alpha:
                if len(alpha.readline(4096).rstrip(b"\r\n").split(b",", 4)) != 5:
                    raise PipelineError("Unexpected HCRIS alpha input structure")
            matching = {
                number: ledger[number]
                for number, row in rows.items()
                if number in ledger
                and (
                    row["Provider CCN"],
                    row["Fiscal Year Begin Date"],
                    row["Fiscal Year End Date"],
                )
                == (ledger[number].provider, ledger[number].start, ledger[number].end)
            }
            matched_ids = {number.encode() for number in matching}
            cells = {}
            with archive.open(MEMBERS[1]) as measurements:
                for ordinal, line in enumerate(measurements, 1):
                    number, separator, tail = line.partition(b",")
                    if number not in matched_ids:
                        continue
                    values = tail.rstrip(b"\r\n").split(b",")
                    if not separator or len(values) != 4:
                        raise PipelineError(
                            f"Invalid HCRIS numeric field at record {ordinal}"
                        )
                    key = tuple(values[:3])
                    if key in CELLS:
                        cell = number.decode(), CELLS[key]
                        if cell in cells:
                            raise PipelineError(
                                "Repeated report/worksheet/line/column in checked HCRIS cells"
                            )
                        cells[cell] = measure(values[3].decode(), "nominal_USD")
    except (BadZipFile, OSError, UnicodeError, csv.Error) as exc:
        raise PipelineError(f"Cannot verify HCRIS FY 2024 archive: {exc}") from exc
    comparisons = {}
    for column in CELLS.values():
        counts = Counter()
        for number in matching:
            puf = measure(rows[number][column], "nominal_USD")
            raw = cells.get((number, column))
            if puf.state == "reported" and raw and raw.state == "reported":
                counts[
                    "agree" if Decimal(puf.value) == Decimal(raw.value) else "different"
                ] += 1
            else:
                counts["missing_or_unusable_in_either_extract"] += 1
        comparisons[column] = dict(counts)
    ledger_periods = defaultdict(set)
    for row in ledger.values():
        ledger_periods[row.provider, row.start, row.end].add(row.number)
    alternate = Counter()
    for number, row in rows.items():
        if number not in matching:
            period = (
                row["Provider CCN"],
                row["Fiscal Year Begin Date"],
                row["Fiscal Year End Date"],
            )
            competing = ledger_periods[period] - {number}
            alternate[
                "multiple_other_ledger_ids"
                if len(competing) > 1
                else "one_other_ledger_id"
                if competing
                else "no_other_ledger_id"
            ] += 1
    return {
        "scope": state,
        "source_digest": metadata["sha256"],
        "puf_edition": source.release,
        "HCRIS_national_ledger_rows": len(ledger),
        "puf_selected_state_report_rows": len(rows),
        "matched_report_identifier": len(ledger.keys() & rows.keys()),
        "matched_identifier_ccn_and_fiscal_dates": len(matching),
        "unmatched_exact_identity_with_alternate_period_ids": dict(alternate),
        "matched_status": dict(
            Counter(
                STATUS.get(row.status_raw, "unrecognized") for row in matching.values()
            )
        ),
        "matched_processing_date_available": sum(
            parse_date(row.processed) is not None for row in matching.values()
        ),
        "matched_contractor_received_date_available": sum(
            parse_date(row.contractor_received) is not None for row in matching.values()
        ),
        "matched_initial_report_indicators": dict(
            Counter(row.initial_report_indicator for row in matching.values())
        ),
        "matched_last_report_indicators": dict(
            Counter(row.last_report_indicator for row in matching.values())
        ),
        "comparison_denominator_per_cell": len(matching),
        "cells": comparisons,
        "alpha_use": "layout check only",
        "revision_limit": "Separate snapshot of the same reporting system. CMS selects a status for the archive. A complete version history is unavailable.",
    }
