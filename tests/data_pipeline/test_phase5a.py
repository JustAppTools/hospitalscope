"""Synthetic cost-report verification with no government downloads."""

import csv
import hashlib
import json
import unittest
from collections import Counter
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from data_pipeline.phase5a.directory import (
    ProviderEvidence,
    comparisons,
    reconciliation_stats,
)
from data_pipeline.phase5a.hcris import MEMBERS, read_ledger
from data_pipeline.phase5a.indicators import FORMULAS, INDICATORS, derive, measure
from data_pipeline.phase5a.inputs import Inputs, load_inputs
from data_pipeline.phase5a.quality import (
    cohort_quality,
    compare_histories,
    distribution,
)
from data_pipeline.phase5a.reports import (
    IDENTITY_COLUMNS,
    checks,
    fiscal_period,
    normalize,
    pair_flags,
    periods_by_identity,
)
from data_pipeline.phase5a.workflow import build, verify_snapshot
from data_pipeline.sources import (
    Artifact,
    PipelineError,
    Source,
    header_digest,
    raw_file,
)

BASE_ROW = {
    **dict.fromkeys(IDENTITY_COLUMNS.values(), ""),
    **dict.fromkeys((item.column for item in INDICATORS), ""),
    "rpt_rec_num": "000123",
    "Provider CCN": "001234",
    "Hospital Name": "=Fictional Facility",
    "Street Address": "90 North Main Street",
    "City": "Example",
    "County": "Example",
    "State Code": "TX",
    "Zip Code": "01234",
    "CCN Facility Type": "STH",
    "Provider Type": "1",
    "Type of Control": "4",
    "Rural Versus Urban": "U",
    "Fiscal Year Begin Date": "07/01/2023",
    "Fiscal Year End Date": "06/30/2024",
    "Total Patient Revenue": "125.20",
    "Less Contractual Allowance and Discounts on Patients' Accounts": "25.20",
    "Net Patient Revenue": "100.00",
    "Less Total Operating Expense": "120.00",
    "Net Income from Service to Patients": "-20.00",
    "Total Other Income": "61.00",
    "Total Income": "41.00",
    "Total Other Expenses": "9.00",
    "Net Income": "32.00",
    "Total Current Assets": "15.00",
    "Total Current Liabilities": "6.00",
    "Total Assets": "999.00",
    "Total Liabilities and Fund Balances": "990.00",
    "Total Bed Days Available": "400",
    "Total Days (V + XVIII + XIX + Unknown)": "410",
    "Total Discharges (V + XVIII + XIX + Unknown)": "0",
    "FTE - Employees on Payroll": "4.750",
    "Hospital Total Days (V + XVIII + XIX + Unknown) For Adults & Peds": "25",
    "Hospital Total Bed Days Available For Adults & Peds": "50",
}
CMS = "https://data.cms.gov/"


def fixture(folder: Path, rows: list[dict[str, str]]) -> Inputs:
    header = list(BASE_ROW)
    dictionary_bytes = b"%PDF-1.7\nsynthetic reference"
    dictionary = Artifact(
        "fixture.pdf",
        CMS + "fixture.pdf",
        hashlib.sha256(dictionary_bytes).hexdigest(),
        len(dictionary_bytes),
        "pdf",
    )
    temporary = folder / "fixture.csv"
    with temporary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    csv_bytes = temporary.read_bytes()
    source = Source(
        "cost-report-2020",
        "synthetic-edition",
        Artifact(
            "fixture.csv",
            CMS + "fixture.csv",
            hashlib.sha256(csv_bytes).hexdigest(),
            len(csv_bytes),
            "csv",
        ),
        dictionary,
        "utf-8",
        header_digest(header),
        tuple(header),
        len(rows),
        {"column_count": len(header), "catalog_modified_on": "2026-08-01"},
    )
    raw_file(folder, source, dictionary).write_bytes(dictionary_bytes)
    raw_file(folder, source, source.data).write_bytes(csv_bytes)
    return Inputs({2020: source}, (dictionary,), {"synthetic": True})


class MeasurementsTest(unittest.TestCase):
    def test_missing_zero_signed_decimals_and_counts(self):
        self.assertEqual(measure("0", "beds").value, 0)
        self.assertEqual(measure("0.00", "nominal_USD").value, "0.00")
        self.assertEqual(measure("-123.40", "nominal_USD").value, "-123.40")
        self.assertEqual(measure("  ", "nominal_USD").state, "missing")
        self.assertEqual(measure("N/A", "nominal_USD").state, "not_applicable")
        self.assertEqual(measure("unknown", "days").state, "unknown")
        for token in ("nonfinite", "NaN", "inf", "1e10", True):
            self.assertEqual(measure(token, "nominal_USD").state, "invalid")
        for token in ("-1", "1.25"):
            self.assertEqual(measure(token, "days").state, "invalid")
        self.assertEqual(measure("4.250", "FTE").value, "4.250")
        self.assertEqual(measure("-4.250", "FTE").state, "invalid")

    def test_fiscal_dates_period_and_original_codes(self):
        leap = fiscal_period("07/01/2023", "06/30/2024")
        self.assertEqual(
            (leap.start, leap.end, leap.days),
            (date(2023, 7, 1), date(2024, 6, 30), 366),
        )
        self.assertEqual(leap.classification, "annual_length")
        self.assertEqual(fiscal_period("01/01/2024", "01/01/2024").days, 1)
        self.assertEqual(
            fiscal_period("01/01/2024", "01/01/2025").classification, "extended"
        )
        self.assertEqual(
            fiscal_period("01/01/2024", "05/01/2024").classification, "short"
        )
        self.assertEqual(
            fiscal_period("02/29/2023", "01/01/2024").classification, "invalid"
        )
        self.assertEqual(
            fiscal_period("01/01/2024", "01/01/2023").classification, "invalid"
        )
        self.assertEqual(fiscal_period("", "01/01/2023").classification, "missing")
        source = load_inputs().releases[2024]
        report = normalize(BASE_ROW, 2024, source, 1)
        self.assertEqual(report.report_number, "000123")
        self.assertEqual(report.provider_ccn, "001234")
        self.assertTrue(report.observation_id.endswith(":000123:1"))
        self.assertEqual(report.identity["zip"], "01234")

    def test_ratios_reference_cases_and_scope_guards(self):
        source = load_inputs().releases[2024]
        report = normalize(BASE_ROW, 2024, source, 1)
        expected = {
            "patient_service_margin": "-20.0000",
            "report_total_margin": "19.8758",
            "current_ratio": "2.5000",
            "historical_occupancy_proxy": "102.5000",
            "adults_peds_occupancy_proxy": "50.0000",
            "patient_revenue_deductions_pct": "20.1278",
        }
        for key, value in expected.items():
            self.assertEqual(report.derived[key].value, value)
        self.assertEqual(
            report.derived["inpatient_days_per_discharge"].reason,
            "nonpositive_denominator",
        )
        self.assertIn("disagreement", checks(report).values())
        self.assertEqual(checks(report)["patient_service_income"], "within_tolerance")
        mixed = replace(FORMULAS[-1], denominator=("bed_days",))
        self.assertEqual(
            derive(mixed, report.reported, True).reason, "incompatible_scope"
        )
        self.assertEqual(
            derive(FORMULAS[0], report.reported, False).state, "unverified"
        )
        invalid = normalize(BASE_ROW | {"Net Patient Revenue": "-1"}, 2024, source, 2)
        self.assertEqual(invalid.derived["patient_service_margin"].state, "invalid")


class ReportTest(unittest.TestCase):
    def test_preserve_competing_reports_and_block_continuity(self):
        source = load_inputs().releases[2024]
        base = normalize(BASE_ROW, 2024, source, 1)
        duplicate = normalize(BASE_ROW | {"rpt_rec_num": "000124"}, 2024, source, 2)
        partial = normalize(
            BASE_ROW
            | {"rpt_rec_num": "000125", "Fiscal Year Begin Date": "05/01/2024"},
            2024,
            source,
            3,
        )
        histories = periods_by_identity(
            [base, duplicate, partial], Counter({"000123": 2})
        )
        self.assertEqual(len(histories["001234"]), 3)
        self.assertIn("same_fiscal_period", base.flags)
        self.assertIn("overlapping_fiscal_period", base.flags)
        self.assertIn("repeated_source_report_number", base.flags)
        self.assertIn("competing_reports", pair_flags(base, duplicate))
        self.assertEqual(
            compare_histories(histories)[0]["structural_comparison_candidate_pairs"], 0
        )
        self.assertEqual(
            cohort_quality([base, duplicate, partial])[
                "historically_descriptive_denominator"
            ],
            0,
        )

    def test_structural_comparison_flags_fiscal_cycles_and_control_changes(self):
        source = load_inputs().releases[2024]
        first = normalize(BASE_ROW, 2024, source, 1)
        second = normalize(
            BASE_ROW
            | {
                "Fiscal Year Begin Date": "07/01/2024",
                "Fiscal Year End Date": "06/30/2025",
                "rpt_rec_num": "000124",
            },
            2024,
            source,
            2,
        )
        self.assertEqual(pair_flags(first, second), set())
        summary, _ = compare_histories({"001234": [second, first]})
        self.assertEqual(summary["structural_comparison_candidate_pairs"], 1)
        self.assertEqual(
            summary["both_values_available_among_structural_candidates"][
                "net_patient_revenue"
            ],
            1,
        )
        changed = replace(second, identity=second.identity | {"control": "11"})
        self.assertEqual(pair_flags(first, changed), {"control_changed"})

    def test_dated_provider_comparison_retains_newer_termination(self):
        report = normalize(BASE_ROW, 2024, load_inputs().releases[2024], 1)
        evidence = ProviderEvidence(
            "cms-pos-qies",
            "a" * 64,
            "2026 Q3",
            1,
            "2026-09-30",
            "001234",
            "Other name",
            ("90 N Main St", "Example", "TX", "01234"),
            "general_acute_short_term",
            "government_state",
            "terminated_provider_code",
            "2026-05-01",
        )
        fields = comparisons(report, [evidence])[evidence.source]
        self.assertTrue(fields["termination_after_fiscal_end"])
        self.assertFalse(fields["termination_on_or_before_fiscal_end"])
        self.assertEqual(fields["address"], "agree")
        self.assertEqual(fields["ownership"], "disagree")
        self.assertEqual(report.identity["control"], "4")
        self.assertEqual(
            reconciliation_stats([report], {"001234": [evidence]})[1]["any_exact_ccn"],
            1,
        )

    def test_report_quality_denominators_outliers_and_source_absence(self):
        source = load_inputs().releases[2024]
        report = normalize(BASE_ROW, 2024, source, 1)
        q = cohort_quality([report])
        self.assertEqual(q["historically_descriptive_denominator"], 1)
        self.assertEqual(
            q["ratio_flags"]["historical_occupancy_proxy_above_100_pct"], 1
        )
        self.assertEqual(q["measurement_states"]["charity_care_cost"]["missing"], 1)
        self.assertEqual(q["measurement_states"]["discharges"]["literal_zero_value"], 1)
        self.assertEqual(
            q["source_classes"]["check:balance_sheet_balances"]["disagreement"], 1
        )
        self.assertEqual(distribution(list(map(Decimal, (2, 7, 8, 11))))["p50"], "7")


class WorkflowTest(unittest.TestCase):
    def test_lock_rejects_missing_year_duplicate_editions_and_unofficial_url(self):
        inputs = load_inputs()
        self.assertEqual(tuple(inputs.releases), (2020, 2021, 2022, 2023, 2024))
        with TemporaryDirectory() as location:
            pin = Path(location) / "pins.json"
            for mutate in (
                lambda obj: obj["releases"].pop(),
                lambda obj: obj["releases"][1].update(
                    version=obj["releases"][0]["version"]
                ),
                lambda obj: obj["releases"][0]["data"].update(
                    url="https://elsewhere.example/file.csv"
                ),
            ):
                value = json.loads(json.dumps(inputs.metadata))
                mutate(value)
                pin.write_text(json.dumps(value))
                with self.assertRaises(PipelineError):
                    load_inputs(pin)

    def test_pinned_bytes_and_shape_are_both_required(self):
        with TemporaryDirectory() as location:
            folder = Path(location)
            inputs = fixture(folder, [BASE_ROW])
            source = inputs.releases[2020]
            path = raw_file(folder, source, source.data)
            original = path.read_bytes()
            path.write_bytes(original.replace(b"001234", b"001235"))
            with self.assertRaisesRegex(PipelineError, "SHA-256"):
                build(folder, folder, inputs, "TX")
            malformed = original.rsplit(b"\n", 1)[0] + b",surplus\n"
            path.write_bytes(malformed)
            failing = replace(
                source,
                data=replace(
                    source.data,
                    bytes=len(malformed),
                    sha256=hashlib.sha256(malformed).hexdigest(),
                ),
            )
            with self.assertRaisesRegex(PipelineError, "wrong column count"):
                build(folder, folder, replace(inputs, releases={2020: failing}), "TX")
            changed_header = original.replace(b"rpt_rec_num", b"changed_col", 1)
            path.write_bytes(changed_header)
            failing = replace(
                source,
                data=replace(
                    source.data, sha256=hashlib.sha256(changed_header).hexdigest()
                ),
            )
            with self.assertRaisesRegex(PipelineError, "missing required CSV"):
                build(folder, folder, replace(inputs, releases={2020: failing}), "TX")

    def test_snapshot_reproduces_and_candidate_files_hold_publication_boundary(self):
        other = BASE_ROW | {
            "State Code": "CA",
            "rpt_rec_num": "000299",
            "Provider CCN": "009999",
        }
        with (
            TemporaryDirectory() as first,
            TemporaryDirectory() as second,
            patch(
                "data_pipeline.phase5a.workflow.provider_evidence",
                return_value={},
            ),
        ):
            outputs = []
            for folder in (Path(first), Path(second)):
                inputs = fixture(folder, [BASE_ROW, other])
                outputs.append(build(folder, folder, inputs, "TX"))
            left, right = outputs
            self.assertEqual(left.name, right.name)
            self.assertEqual(verify_snapshot(left), verify_snapshot(right))
            manifest = json.loads((left / "candidate/manifest.json").read_text())
            self.assertEqual(manifest["publication"], "candidate_only")
            self.assertEqual(manifest["record_count"], 1)
            self.assertFalse((left / "candidate/provider/009999.json").exists())
            self.assertIn(
                "'=Fictional Facility", (left / "candidate/reports.csv").read_text()
            )
            record = json.loads((left / "reports.jsonl").read_bytes())
            self.assertEqual(record["revision"]["state"], "unknown")
            self.assertEqual(record["source"]["record"], 1)
            self.assertEqual(record["reported"]["net_patient_revenue"]["raw"], "100.00")
            (left / "candidate/all.json").write_bytes(b"[]")
            with self.assertRaisesRegex(PipelineError, "digest verification"):
                verify_snapshot(left)

    def test_hcris_ledger_status_and_duplicates(self):
        row = "000123,2,001234,,5,07/01/2023,06/30/2024,06/05/2025,N,Y,T,13001,4,05/22/2025,F,06/05/2025,,05/08/2025\n"
        with TemporaryDirectory() as location:
            path = Path(location) / "ledger.zip"
            with ZipFile(path, "w") as archive:
                archive.writestr(MEMBERS[0], row)
            with ZipFile(path) as archive:
                report = read_ledger(archive)["000123"]
            self.assertEqual(
                (report.provider, report.status_raw, report.contractor_received),
                ("001234", "5", "05/08/2025"),
            )
            with ZipFile(path, "w") as archive:
                archive.writestr(MEMBERS[0], row * 2)
            with ZipFile(path) as archive, self.assertRaises(PipelineError):
                read_ledger(archive)
