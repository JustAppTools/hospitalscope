import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import patch

from data_pipeline.__main__ import main
from data_pipeline.inventory import build_inventory
from data_pipeline.output import publish_inventory
from data_pipeline.records import (
    ccn,
    normalize_coordinates,
    normalize_pos,
    text,
    validate_record,
)
from data_pipeline.sources import (
    SOURCE_LOCK,
    PipelineError,
    acquire_artifact,
    file_digest,
    header_digest,
    load_sources,
    raw_file,
    source_rows,
    verify_file,
)

FIXTURES = Path(__file__).with_name("fixtures")


def fixture_inputs():
    names = {"cms-pos-qies": "pos.csv", "cms-care-compare": "care.csv"}
    sources = {}
    for source_id, source in load_sources().items():
        name = names[source_id]
        path = FIXTURES / name
        with path.open(encoding="utf-8", newline="") as csv_file:
            header, *rows = csv.reader(csv_file)
        artifact = replace(
            source.data,
            filename=name,
            bytes=path.stat().st_size,
            sha256=file_digest(path),
        )
        fields = {
            "data": artifact,
            "release": "fixture-only",
            "encoding": "utf-8-sig",
            "record_count": len(rows),
            "header_sha256": header_digest(header),
        }
        metadata = {**source.manifest, **fields, "data": asdict(artifact)}
        sources[source_id] = replace(source, **fields, manifest=metadata)
    return sources, names


def example_inventory():
    sources, names = fixture_inputs()
    pos, care = sources["cms-pos-qies"], sources["cms-care-compare"]
    inventory = build_inventory(
        source_rows(FIXTURES / names[pos.id], pos),
        source_rows(FIXTURES / names[care.id], care),
        pos,
        care,
    )
    return inventory, sources


class SourceTests(unittest.TestCase):
    def setUp(self):
        staging = tempfile.TemporaryDirectory()
        self.addCleanup(staging.cleanup)
        self.root = Path(staging.name)
        self.pos = fixture_inputs()[0]["cms-pos-qies"]

    def test_source_lock_has_checksums_dates_and_required_columns(self):
        sources = load_sources()
        self.assertEqual(sources["cms-pos-qies"].record_count, 13_598)
        self.assertEqual(
            sources["cms-care-compare"].manifest["published_on"], "2026-11-12"
        )
        for source in sources.values():
            self.assertEqual(len(source.data.sha256), 64)
            self.assertEqual(source.dictionary.format, "pdf")

    def test_source_lock_rejects_unsafe_name_or_missing_metadata(self):
        lock = self.root / "test-lock.json"
        for name, given in (
            ("filename", "../something.csv"),
            ("sha256", "unverified"),
            ("url", "http://data.cms.gov/x"),
        ):
            document = json.loads(SOURCE_LOCK.read_text(encoding="utf-8"))
            document["sources"][0]["data"][name] = given
            lock.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaisesRegex(PipelineError, "artifact pin"):
                load_sources(lock)
        del document["sources"][0]["terms"]
        lock.write_text(json.dumps(document), encoding="utf-8")
        with self.assertRaisesRegex(PipelineError, "terms"):
            load_sources(lock)

    def test_expected_checksum_verifies_and_same_length_corruption_fails(self):
        path = self.root / "test.csv"
        data = (FIXTURES / "pos.csv").read_bytes()
        path.write_bytes(data)
        verify_file(path, self.pos.data)
        path.write_bytes(b"x" + data[1:])
        with self.assertRaisesRegex(PipelineError, "SHA-256 mismatch"):
            verify_file(path, self.pos.data)

    def test_truncated_download_and_csv_record_count_disagreement(self):
        path = self.root / "test.csv"
        path.write_bytes((FIXTURES / "pos.csv").read_bytes()[:-20])
        with self.assertRaisesRegex(PipelineError, "size"):
            verify_file(path, self.pos.data)
        with self.assertRaisesRegex(PipelineError, "expected 11 CSV records"):
            list(source_rows(FIXTURES / "pos.csv", replace(self.pos, record_count=11)))

    def test_missing_column_column_order_and_ragged_row_are_diagnosed(self):
        path = self.root / "test.csv"
        data = (FIXTURES / "pos.csv").read_text(encoding="utf-8")
        header, entries = data.split("\n", 1)
        path.write_text(
            data.replace("FAC_NAME", "RENAMED_FACILITY", 1), encoding="utf-8"
        )
        with self.assertRaisesRegex(PipelineError, "missing required.*FAC_NAME"):
            list(source_rows(path, self.pos))
        order = header.split(",")
        order[0], order[1] = order[1], order[0]
        path.write_text(",".join(order) + "\n" + entries, encoding="utf-8")
        with self.assertRaisesRegex(PipelineError, "unexpected CSV header"):
            list(source_rows(path, self.pos))
        path.write_text(header + "\n" + "a,b\n", encoding="utf-8")
        with self.assertRaisesRegex(PipelineError, "wrong column count at record 1"):
            list(source_rows(path, self.pos))

    def test_download_produces_receipt_and_repeat_uses_verified_cache(self):
        data = (FIXTURES / "pos.csv").read_bytes()

        class Response(io.BytesIO):
            def geturl(self):
                return "https://data.cms.gov/example.csv"

        with patch(
            "data_pipeline.sources._fetch", return_value=Response(data)
        ) as fetch:
            path = acquire_artifact(self.root, self.pos, self.pos.data)
            self.assertEqual(path, acquire_artifact(self.root, self.pos, self.pos.data))
            self.assertEqual(fetch.call_count, 1)
        receipt = (
            self.root / "intermediate" / "acquisitions" / self.pos.id / "pos.csv.json"
        )
        document = json.loads(receipt.read_text(encoding="utf-8"))
        self.assertEqual(document["sha256"], self.pos.data.sha256)
        self.assertRegex(document["retrieved_at_utc"], r"\+00:00$")

    def test_corrupt_network_response_cannot_replace_or_publish_raw_file(self):
        data = (FIXTURES / "pos.csv").read_bytes()

        class Response(io.BytesIO):
            def geturl(self):
                return "https://data.cms.gov/example.csv"

        with (
            patch("data_pipeline.sources._fetch", return_value=Response(data[:-1])),
            self.assertRaisesRegex(PipelineError, "incomplete"),
        ):
            acquire_artifact(self.root, self.pos, self.pos.data)
        self.assertFalse(raw_file(self.root, self.pos, self.pos.data).exists())

    def test_receipt_write_failure_leaves_download_retryable(self):
        data = (FIXTURES / "pos.csv").read_bytes()

        class Response(io.BytesIO):
            def geturl(self):
                return "https://data.cms.gov/example.csv"

        receipt = (
            self.root / "intermediate" / "acquisitions" / self.pos.id / "pos.csv.json"
        )
        receipt.mkdir(parents=True)
        with patch(
            "data_pipeline.sources._fetch", side_effect=lambda *_: Response(data)
        ) as fetch:
            with self.assertRaisesRegex(PipelineError, "Could not acquire"):
                acquire_artifact(self.root, self.pos, self.pos.data)
            self.assertFalse(raw_file(self.root, self.pos, self.pos.data).exists())
            receipt.rmdir()
            acquire_artifact(self.root, self.pos, self.pos.data)
            self.assertEqual(fetch.call_count, 2)

        document = json.loads(receipt.read_text(encoding="utf-8"))
        self.assertEqual(document["sha256"], self.pos.data.sha256)
        self.assertRegex(document["retrieved_at_utc"], r"\+00:00$")

    def test_network_error_reports_source_without_creating_a_receipt(self):
        with (
            patch("data_pipeline.sources._fetch", side_effect=OSError("offline")),
            self.assertRaisesRegex(PipelineError, "Could not acquire.*offline"),
        ):
            acquire_artifact(self.root, self.pos, self.pos.data)
        self.assertFalse((self.root / "intermediate").exists())


class NormalizationTests(unittest.TestCase):
    def test_leading_zero_and_explicit_missing_states(self):
        self.assertEqual(ccn("001234"), {"state": "known", "value": "001234"})
        self.assertEqual(ccn("00a123"), {"state": "known", "value": "00A123"})
        self.assertEqual(ccn("1234")["state"], "unverified")
        self.assertEqual(text("")["state"], "missing")
        self.assertEqual(text("Not Available")["state"], "unknown")
        self.assertEqual(text("Not applicable")["state"], "not_applicable")
        self.assertEqual(text("0")["value"], "0")

    def test_coordinates_validate_ranges_and_report_missing_and_region(self):
        for lat, lon, flag in (
            ("", "", "missing_coordinates"),
            ("30", "", "missing_coordinates"),
            ("NaN", "-97", "invalid_coordinates"),
            ("90.1", "-97", "invalid_coordinates"),
            ("30", "181", "invalid_coordinates"),
            ("40", "-100", "coordinates_outside_texas_envelope"),
            ("30", "-97", None),
        ):
            with self.subTest(lat=lat, lon=lon):
                record, flags = normalize_coordinates(
                    lat, lon, source_name="fixture", precision="address_range"
                )
                self.assertEqual(flags, [] if flag is None else [flag])
                self.assertEqual(record["precision"]["value"], "address_range")

    def test_output_invariants_reject_verified_campus_or_wrong_state(self):
        sources, _ = fixture_inputs()
        pos = sources["cms-pos-qies"]
        row_number, raw = next(source_rows(FIXTURES / "pos.csv", pos))
        record = normalize_pos(raw, row_number, pos)
        validate_record(record)
        record["address"]["state"] = "OK"
        with self.assertRaisesRegex(PipelineError, "Invalid normalized"):
            validate_record(record)

    def test_output_invariants_reject_a_value_for_a_missing_measurement(self):
        inventory, _ = example_inventory()
        record = inventory.records[0]
        record["emergency_services"] = {"state": "missing", "value": False}
        with self.assertRaisesRegex(PipelineError, "Invalid normalized value state"):
            validate_record(record)

    def test_classification_preserves_unknowns_and_includes_non_acute_hospitals(self):
        inventory, _ = example_inventory()
        classes = inventory.quality["pos"]["normalized_classifications"]
        self.assertEqual(
            classes,
            {
                "general_acute_short_term": 1,
                "critical_access": 2,
                "(missing)": 1,
                "rehabilitation": 1,
                "rural_emergency": 1,
                "transplant_specialty": 1,
            },
        )
        self.assertTrue(
            all(
                item["simulation_eligibility"] == "not_assessed"
                for item in inventory.records
            )
        )

    def test_status_and_address_disagreement_preserve_evidence(self):
        inventory, _ = example_inventory()
        delta = next(
            item for item in inventory.records if item["ccn"]["value"] == "450004"
        )
        self.assertEqual(delta["certification_status"]["state"], "conflicting")
        self.assertEqual(delta["address"]["street"]["state"], "unverified")
        self.assertEqual(delta["source"]["original"]["TRMNTN_EXPRTN_DT"], "20250101")
        self.assertEqual(
            delta["initial_certification_survey_date"]["value"], "2024-03-03"
        )


class InventoryTests(unittest.TestCase):
    def test_national_ccn_collisions_block_linkage_with_texas_only_duplicate_counts(
        self,
    ):
        sources, _ = fixture_inputs()
        pos, care = sources["cms-pos-qies"], sources["cms-care-compare"]
        pos_number, pos_row = next(source_rows(FIXTURES / "pos.csv", pos))
        care_number, care_row = next(source_rows(FIXTURES / "care.csv", care))
        inventory = build_inventory(
            [(pos_number, pos_row), (2, {**pos_row, "STATE_CD": "OK"})],
            [(care_number, care_row), (2, {**care_row, "State": "OK"})],
            pos,
            care,
        )

        self.assertEqual(inventory.records[0]["cross_check"]["status"], "ambiguous_ccn")
        self.assertIn("duplicate_pos_ccn", inventory.records[0]["flags"])
        self.assertIn("duplicate_care_compare_ccn", inventory.records[0]["flags"])
        for metrics in (inventory.quality["pos"], inventory.quality["care_compare"]):
            self.assertEqual(metrics["unique_ids"], 1)
            self.assertEqual(metrics["duplicate_id_groups"], 0)
            self.assertEqual(metrics["observations_in_duplicate_groups"], 0)

    def test_texas_inclusion_and_exclusions_account_for_source_records(self):
        inventory, _ = example_inventory()
        self.assertEqual(inventory.quality["pos"]["source_records"], 10)
        self.assertEqual(inventory.quality["pos"]["texas_records"], 8)
        self.assertEqual(len(inventory.records), 7)
        self.assertEqual(
            inventory.quality["pos"]["excluded_by_reason"],
            {
                "non_hospital_category": 1,
                "outside_texas": 1,
                "missing_state": 1,
            },
        )
        self.assertEqual(
            {row["reference"]["record_number"] for row in inventory.excluded},
            {4, 5, 10},
        )

    def test_quality_reports_distinct_providers_and_reconciliation_denominators(self):
        inventory, _ = example_inventory()
        quality = inventory.quality
        self.assertEqual(quality["pos"]["unique_ids"], 5)
        self.assertEqual(quality["pos"]["duplicate_id_groups"], 1)
        self.assertEqual(quality["pos"]["observations_in_duplicate_groups"], 2)
        self.assertEqual(quality["pos"]["missing_id_records"], 1)
        self.assertEqual(quality["care_compare"]["duplicate_id_groups"], 1)
        self.assertEqual(quality["care_compare"]["texas_records_uniquely_linked"], 2)
        self.assertEqual(
            quality["field_completeness"]["complete_address"],
            {"count": 5, "denominator": 7},
        )
        self.assertEqual(quality["geometry"]["missing_coordinate_pairs"], 7)

    def test_unique_exact_ccn_records_comparison_without_overwriting_pos(self):
        inventory, _ = example_inventory()
        alpha = next(
            item for item in inventory.records if item["ccn"]["value"] == "001234"
        )
        self.assertIsNotNone(alpha)
        self.assertEqual(alpha["cross_check"]["status"], "exact_ccn")
        self.assertEqual(
            alpha["cross_check"]["differences"],
            ["classification", "name", "ownership", "street"],
        )
        self.assertEqual(alpha["name"]["value"], "Fixture Alpha Hospital")
        self.assertEqual(
            alpha["emergency_services"], {"state": "unverified", "value": False}
        )
        self.assertEqual(alpha["identity_status"], "unresolved")

    def test_duplicate_and_unmatched_records_are_never_merged(self):
        inventory, _ = example_inventory()
        beta = [
            record for record in inventory.records if record["ccn"]["value"] == "450002"
        ]
        self.assertEqual(len(beta), 2)
        self.assertTrue(
            all(record["cross_check"]["status"] == "ambiguous_ccn" for record in beta)
        )
        self.assertNotEqual(beta[0]["record_id"], beta[1]["record_id"])
        self.assertEqual(beta[0]["provider_key"], beta[1]["provider_key"])
        unlinked = [
            x
            for x in inventory.unresolved
            if x["reason"] == "care_no_included_texas_pos_record"
        ]
        self.assertEqual(len(unlinked), 1)
        self.assertTrue(
            any(x["reason"] == "no_care_compare_record" for x in inventory.unresolved)
        )

    def test_serialization_is_reproducible_and_rejects_a_changed_prior_snapshot(self):
        inventory, sources = example_inventory()
        with (
            tempfile.TemporaryDirectory() as left,
            tempfile.TemporaryDirectory() as right,
        ):
            first = publish_inventory(Path(left), inventory, sources)
            second = publish_inventory(Path(right), inventory, sources)
            self.assertEqual(first.name, second.name)
            self.assertEqual(first, publish_inventory(Path(left), inventory, sources))
            for path in first.iterdir():
                self.assertEqual(path.read_bytes(), (second / path.name).read_bytes())
            (first / "inventory.csv").write_text("corrupted", encoding="utf-8")
            with self.assertRaisesRegex(PipelineError, "snapshot failed verification"):
                publish_inventory(Path(left), inventory, sources)

    def test_cli_build_is_offline_and_emits_json_csv_and_provenance(self):
        sources, names = fixture_inputs()
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary)
            for source_id, source in sources.items():
                path = raw_file(workspace, source, source.data)
                path.write_bytes((FIXTURES / names[source_id]).read_bytes())
            with (
                patch("data_pipeline.__main__.load_sources", return_value=sources),
                patch(
                    "data_pipeline.sources._fetch",
                    side_effect=AssertionError("unwanted network"),
                ),
                redirect_stdout(io.StringIO()) as output,
            ):
                self.assertEqual(main(["--workspace", temporary, "build"]), 0)
            self.assertIn("Wrote 7 Texas provider observations", output.getvalue())
            [snapshot] = (workspace / "normalized").iterdir()
            self.assertEqual(
                {path.name for path in snapshot.iterdir()},
                {
                    "inventory.csv",
                    "inventory.json",
                    "quality.md",
                    "quality.json",
                    "excluded.jsonl",
                    "unresolved.jsonl",
                    "provenance.json",
                },
            )
            provenance = json.loads(
                (snapshot / "provenance.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                provenance["output_sha256"]["inventory.csv"],
                file_digest(snapshot / "inventory.csv"),
            )

    def test_cli_rejects_build_in_application_public_folder(self):
        with redirect_stderr(io.StringIO()) as error:
            self.assertEqual(main(["--workspace", "public/data", "build"]), 1)
        self.assertIn("Use .hospital-data", error.getvalue())


if __name__ == "__main__":
    unittest.main()
