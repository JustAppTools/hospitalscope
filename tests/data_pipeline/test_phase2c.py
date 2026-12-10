import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_pipeline import FIXTURES, fixture_inputs

from data_pipeline.phase2b1.directory import CARE_SOURCE, POS_SOURCE, build_directory
from data_pipeline.phase2c.publish import ROW_FIELDS, dataset_bytes, project
from data_pipeline.sources import PipelineError, raw_file


class PublishTests(unittest.TestCase):
    def setUp(self):
        staging = tempfile.TemporaryDirectory()
        self.addCleanup(staging.cleanup)
        self.workspace = Path(staging.name)
        self.sources, names = fixture_inputs()
        for source in self.sources.values():
            destination = raw_file(self.workspace, source, source.data)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(FIXTURES / names[source.id], destination)
        for module in (
            "data_pipeline.phase2b1.directory",
            "data_pipeline.phase2c.publish",
        ):
            mocking = patch(f"{module}.load_sources", return_value=self.sources)
            mocking.start()
            self.addCleanup(mocking.stop)
        self.directory, _ = build_directory(self.workspace)

    def test_packed_release_repeats_exactly_from_federal_files_only(self):
        payload, rows = project(self.workspace, self.directory)
        raw = dataset_bytes(payload, rows)
        self.assertEqual(raw, dataset_bytes(*project(self.workspace, self.directory)))
        self.assertEqual(
            len(json.loads(raw)["records"]), len(self.directory["observations"])
        )
        self.assertEqual(
            [source["id"] for source in payload["sources"]], [POS_SOURCE, CARE_SOURCE]
        )
        self.assertFalse((self.workspace / "campus").exists())
        self.assertNotIn(b"coordinate", raw)

    def test_preserves_valid_ccn_history_and_source_missingness(self):
        _, rows = project(self.workspace, self.directory)
        fields = [(row[0], dict(zip(ROW_FIELDS, row[2:], strict=True))) for row in rows]
        self.assertTrue(
            any(
                source == POS_SOURCE
                and row["certification_status"] == "terminated_provider_code"
                and row["status_effective_date"] == "2020-05-22"
                for source, row in fields
            )
        )
        first = next(
            row
            for source, row in fields
            if source == CARE_SOURCE and row["provider_id"] == "001234"
        )
        self.assertIs(first["reported_emergency_services"], False)
        self.assertEqual(first["program_participation"], ["not_applicable", None])
        self.assertTrue(
            any(
                row["reported_emergency_services"] == ["unknown", None]
                for source, row in fields
                if source == CARE_SOURCE
            )
        )

    def test_rejects_restricted_provenance_and_forged_public_value_before_packing(self):
        for key in ("provenance", "value"):
            with self.subTest(key=key):
                corrupt = copy.deepcopy(self.directory)
                corrupt["observations"][0]["fields"]["street"][key] = (
                    "local restricted record"
                )
                with self.assertRaisesRegex(PipelineError, "pinned CMS"):
                    project(self.workspace, corrupt)
