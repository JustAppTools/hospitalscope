"""Check financial publication with fictional reporting entities and amounts."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_phase5a import BASE_ROW, fixture

from data_pipeline.phase5a.indicators import measure
from data_pipeline.phase5a.quality import cohort_quality
from data_pipeline.phase5a.reports import periods_by_identity
from data_pipeline.phase5a.workflow import canonical, read_reports, serialize
from data_pipeline.phase5b import publish
from data_pipeline.sources import PipelineError


class ProjectionTest(unittest.TestCase):
    def test_preserves_source_text_precision_zero_and_missing_reason(self):
        self.assertEqual(publish.pack_value(measure("0", "beds")), 0)
        self.assertEqual(
            publish.pack_value(measure("  +12.3600  ", "nominal_USD")),
            ["12.3600", "  +12.3600  "],
        )
        self.assertEqual(
            publish.pack_value(measure("-9007199254740993.01", "nominal_USD")),
            "-9007199254740993.01",
        )
        self.assertEqual(
            publish.pack_value(measure("", "beds")), ["missing", "blank_PUF_cell", ""]
        )

    def test_replays_approved_rows_ignores_local_only_fields_and_rejects_mismatch(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            inputs = fixture(
                folder, [{**BASE_ROW, "Fiscal Year Begin Date": "01/01/2020"}]
            )
            reports, _, ids = read_reports(folder, inputs, "TX")
            periods_by_identity(reports, ids)
            cohort_quality(reports)
            saved = serialize(
                reports[0], {"local_only": "unpublished facility evidence"}
            )
            baseline = folder / "snapshots" / f"snapshot-{publish.BASELINE}"
            baseline.mkdir(parents=True)
            lines = baseline / "reports.jsonl"
            lines.write_bytes(canonical(saved) + b"\n")
            with (
                patch.object(publish, "verify_snapshot") as verify,
                patch.object(publish, "load_inputs", return_value=inputs),
            ):
                _, histories, _ = publish.approved_records(folder)
                verify.assert_called_once_with(baseline)
                self.assertEqual(histories["001234"][0].report_number, "000123")
                self.assertNotIn(
                    "local_only", json.dumps(histories["001234"][0].identity)
                )
                saved["reported"]["net_patient_revenue"]["value"] = "999.00"
                lines.write_bytes(canonical(saved) + b"\n")
                with self.assertRaisesRegex(PipelineError, "pinned CMS source replay"):
                    publish.approved_records(folder)
                lines.write_bytes(b"")
                with self.assertRaisesRegex(
                    PipelineError, "omitted a Texas cost report"
                ):
                    publish.approved_records(folder)
