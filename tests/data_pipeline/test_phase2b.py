import csv
import io
import json
import tempfile
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from data_pipeline.phase2b.__main__ import _candidate_rows, _save_bundle, run
from data_pipeline.phase2b.geocode import (
    batch_csv,
    cached_geocode,
    parse_response,
    request_id,
)
from data_pipeline.phase2b.geography import (
    Geography,
    Polygon,
    ReferencePoint,
    global_point,
    make_ring,
    read_polygons,
)
from data_pipeline.phase2b.model import (
    CARE_SOURCE,
    HHSC_SOURCE,
    POS_SOURCE,
    Address,
    Observation,
    normalize_address,
)
from data_pipeline.phase2b.pilot import classify, duplicate_points, measure, select
from data_pipeline.phase2b.reconcile import phase2a_review, reconcile, registered_id
from data_pipeline.phase2b.services import evaluate, publication_reasons
from data_pipeline.phase2b.sources import HHSC_COLUMNS, read_hhsc
from data_pipeline.sources import PipelineError, file_digest

AS_OF = date(2026, 11, 16)
ADDRESS = Address("10 MODEL ST", "TEST CITY", "TX", "73000")
SECOND = replace(ADDRESS, street="20 MODEL ST")
POINT = (-100.5, 31.5)


def observation(
    ref, source=POS_SOURCE, *, ccn="450000", license_id=None, address=ADDRESS, **fields
):
    defaults = (
        {"program_status": "active_provider_code"} if source == POS_SOURCE else {}
    )
    if source == HHSC_SOURCE:
        defaults = {"effective": date(2026, 1, 1), "expires": date(2026, 12, 31)}
    return Observation(
        ref,
        source,
        AS_OF,
        "Synthetic Hospital",
        ccn,
        license_id,
        (address.street, address.city, address.state, address.zip5),
        **(defaults | fields),
    )


def rectangle(min_x, min_y, max_x, max_y):
    return make_ring(
        [(min_x, min_y), (min_x, max_y), (max_x, max_y), (max_x, min_y), (min_x, min_y)]
    )


def geography():
    county = Polygon("48001", (rectangle(-102, 30, -99, 33),), ())
    return Geography(Polygon("48", county.rings, ()), {county.id: county}, {}, {})


def census_row(address, *, xy="-100.5,31.5", status="Match", match_type="Exact"):
    parts = address.street, address.city, address.state, address.zip5
    echo = ", ".join(parts)
    if status != "Match":
        return [request_id(address), echo, status]
    return [
        request_id(address),
        echo,
        status,
        match_type,
        echo,
        xy,
        "23",
        "L",
        "48",
        "001",
        "000100",
        "",
    ]


def csv_bytes(*rows):
    stream = io.StringIO(newline="")
    csv.writer(stream).writerows(rows)
    return stream.getvalue().encode()


class ReconciliationTests(unittest.TestCase):
    def test_conservative_address_normalization(self):
        self.assertEqual(
            normalize_address(
                "120 North Cedar Street, SUITE B", "Test City", "tx", "73000-0000"
            ),
            Address("120 N CEDAR ST SUITE B", "TEST CITY", "TX", "73000"),
        )
        self.assertNotEqual(
            normalize_address("120 N Cedar St Suite A", "Test City", "TX", "73000"),
            normalize_address("120 N Cedar St Suite B", "Test City", "TX", "73000"),
        )
        for street in ("P.O. BOX 10", "CEDAR STREET", "RR 1 BOX 23", "123"):
            with self.subTest(street=street):
                self.assertIsNone(normalize_address(street, "Test City", "TX", "73000"))
        self.assertIsNone(normalize_address(ADDRESS.street, "Test City", "OK", "73000"))

    def test_many_to_many_links_preserve_ambiguous_address_groups(self):
        rows = [
            observation("f1"),
            observation("f2", address=SECOND, ccn="450001"),
            observation("s1", HHSC_SOURCE, license_id="0007"),
            observation(
                "s2", HHSC_SOURCE, license_id="0007", ccn="450001", address=SECOND
            ),
            observation("s3", HHSC_SOURCE, license_id="0008", address=SECOND),
        ]
        first = reconcile(rows)
        self.assertEqual(first, reconcile(rows[::-1]))
        self.assertEqual(
            first.provider_locations["450000"], {ADDRESS.work_key, SECOND.work_key}
        )
        self.assertEqual(
            first.license_locations["0007"], {ADDRESS.work_key, SECOND.work_key}
        )
        self.assertEqual(
            [site.identity for site in first.candidates],
            ["corroborated_site", "conflicting_identifier_evidence"],
        )
        self.assertIsNone(first.candidates[1].campus_anchor)
        self.assertEqual(first.candidates[1].ccn_ids, ("450000", "450001"))
        self.assertIn("provider_multiple_source_addresses", first.candidates[0].flags)

    def test_licenses_without_ccn_cannot_establish_provider_link(self):
        (site,) = reconcile(
            [
                observation("pos"),
                observation("state", HHSC_SOURCE, ccn=None, license_id="002"),
            ]
        ).candidates
        self.assertEqual(site.identity, "candidate_match")
        self.assertIsNone(site.campus_anchor)

    def test_conflicting_address_unmatched_provider_and_temporal_evidence(self):
        historical = observation("history", program_status="terminated_provider_code")
        state = observation(
            "state", HHSC_SOURCE, license_id="0007", expires=date(2026, 10, 1)
        )
        current = observation("pos", address=SECOND)
        care = observation("care", CARE_SOURCE, ccn="451234")
        rows = [historical, state, current, care]
        result = reconcile(rows)
        self.assertEqual(
            [site.identity for site in result.candidates],
            ["unmatched_site_observation"] * 2,
        )
        self.assertTrue(
            any(
                row["identity"] == "unmatched_contemporary_provider"
                for row in result.decisions
            )
        )
        reviewed = phase2a_review(
            [{"record_id": "history", "flags": ["unverified_address"]}], rows, result
        )
        self.assertEqual(
            reviewed[1]["period_role"], "historical_or_conflicting_program_evidence"
        )
        self.assertEqual(reviewed[1]["same_ccn_state_refs"], ["state"])
        self.assertIsNone(reviewed[1]["candidate_key"])

    def test_same_provider_at_different_supported_addresses_not_auto_merged(self):
        rows = [observation("pos"), observation("care", CARE_SOURCE, address=SECOND)]
        network = reconcile(rows)
        self.assertEqual(
            {site.identity for site in network.candidates},
            {"multiple_possible_campuses"},
        )
        self.assertEqual(len(network.provider_locations["450000"]), 2)
        old_id = registered_id("immutable-release-observation", {})
        self.assertEqual(
            registered_id(
                "next-release-observation", {"next-release-observation": old_id}
            ),
            old_id,
        )
        self.assertNotEqual(registered_id("new-site-observation", {}), old_id)


class GeocodingTests(unittest.TestCase):
    def test_batch_deduplication_and_response_order_independence(self):
        payload, requests = batch_csv([SECOND, ADDRESS, SECOND])
        self.assertEqual(payload, batch_csv([ADDRESS, SECOND])[0])
        decoded = parse_response(
            csv_bytes(census_row(SECOND, status="Tie"), census_row(ADDRESS)), requests
        )
        self.assertEqual(decoded[request_id(ADDRESS)].point, POINT)
        self.assertEqual(decoded[request_id(SECOND)].status, "tie")
        self.assertNotIn(b"Synthetic Hospital", payload)

    def test_malformed_ids_echo_schema_and_missing_rows_are_rejected(self):
        _, requests = batch_csv([ADDRESS])
        row = census_row(ADDRESS)
        for rows in (
            [row, row],
            [],
            [["unknown", *row[1:]]],
            [row[:-1]],
            [[row[0], "Different address", *row[2:]]],
            [[*census_row(ADDRESS, status="Tie"), "Exact", row[4], row[5]]],
        ):
            with self.subTest(rows=rows), self.assertRaises(PipelineError):
                parse_response(csv_bytes(*rows), requests)

    def test_missing_invalid_swapped_and_interpolation_address_flags(self):
        identifier = request_id(ADDRESS)
        _, requests = batch_csv([ADDRESS])
        for xy, flag in (
            ("", "missing_coordinate_pair"),
            ("NaN,31", "invalid_coordinates"),
            ("31.5,-100.5", "coordinate_order_swapped"),
        ):
            with self.subTest(xy=xy):
                result = parse_response(
                    csv_bytes(census_row(ADDRESS, xy=xy)), requests
                )[identifier]
                self.assertIsNone(result.point)
                self.assertIn(flag, result.flags)
        row = census_row(ADDRESS, match_type="Non_Exact")
        row[4] = ", ".join((SECOND.street, SECOND.city, SECOND.state, SECOND.zip5))
        result = parse_response(csv_bytes(row), requests)[identifier]
        self.assertEqual(
            result.flags, ("matched_address_disagrees", "non_exact_address_match")
        )
        self.assertIsNone(global_point(-181, 31))
        self.assertIsNone(global_point(True, False))

    def test_cache_replay_and_tamper_detection(self):
        response = csv_bytes(census_row(ADDRESS))
        with (
            tempfile.TemporaryDirectory() as folder,
            patch(
                "data_pipeline.phase2b.geocode._submit",
                return_value=response,
            ) as submit,
        ):
            cache = Path(folder)
            with self.assertRaisesRegex(PipelineError, "cache missing"):
                cached_geocode(cache, [ADDRESS], online=False)
            online = cached_geocode(cache, [ADDRESS], online=True)
            self.assertEqual(online, cached_geocode(cache, [ADDRESS], online=False))
            submit.assert_called_once()
            batch = cache / online[1]["cache_key"]
            (batch / "response.csv").write_bytes(response + b"\n")
            with self.assertRaisesRegex(PipelineError, "checksum"):
                cached_geocode(cache, [ADDRESS], online=False)

    def test_polygon_holes_boundary_centroids_and_county_checks(self):
        tx = Polygon(
            "48", (rectangle(-102, 30, -99, 33), rectangle(-101, 31, -100, 32)), ()
        )
        county = Polygon("48001", (tx.rings[0],), (POINT,))
        self.assertEqual(tx.relation(POINT), 0)
        self.assertEqual(tx.relation((-100, 31.5)), 2)
        self.assertEqual(tx.relation((-100, 32.5)), 1)
        check = Geography(
            tx, {county.id: county}, {ADDRESS.city: [POINT]}, {ADDRESS.zip5: POINT}
        )
        flags, counties = check.validate(ADDRESS, POINT, {"48003"}, "48005")
        self.assertEqual(counties, ["48001"])
        self.assertEqual(
            set(flags),
            {
                "outside_texas_polygon",
                "source_county_disagreement",
                "response_county_disagreement",
                "near_county_representative_point",
                "near_place_representative_point",
                "near_zcta_representative_point",
            },
        )

    def test_unexpected_boundary_projection_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "polygons.json"
            path.write_text(
                json.dumps({"spatialReference": {"wkid": 3857}, "features": []})
            )
            with self.assertRaisesRegex(PipelineError, "schema, CRS"):
                read_polygons(path, 0)

    def test_reference_disagreement_duplicates_and_coordinate_quality(self):
        (site,) = reconcile([observation("site")]).candidates
        _, requests = batch_csv([ADDRESS, SECOND])
        results = parse_response(
            csv_bytes(census_row(ADDRESS), census_row(SECOND)), requests
        )
        reference = ReferencePoint(
            "ref", "450000", ADDRESS, POINT, "POINTADDRESS", "20240101", ""
        )
        no_ref = classify(site, results, geography(), {}, set())
        self.assertEqual(no_ref["quality"], "approximate_street_interpolated_location")
        near = classify(site, results, geography(), {ADDRESS: [reference]}, set())
        self.assertEqual(near["quality"], "suitable_address_level_estimate")
        self.assertFalse(near["verified_campus_coordinates"])
        moved = replace(reference, point=(-101.5, 32))
        far = classify(
            site, results, geography(), {ADDRESS: [moved]}, duplicate_points(results)
        )
        self.assertEqual(far["quality"], "conflicting_geographic_evidence")
        self.assertEqual(
            far["flags"],
            ["duplicate_coordinate_across_addresses", "reference_mismatch_over_500m"],
        )

    def test_pilot_selection_and_quality_denominators(self):
        network = reconcile(
            [observation("site"), observation("site2", address=SECOND, ccn="450001")]
        )
        first = select(network.candidates, [], {"450000"})
        self.assertEqual(first, select(network.candidates[::-1], [], {"450000"}))
        self.assertEqual(first[0], {ADDRESS.work_key: "phase2a_address_discrepancy"})
        selection = {str(index): "synthetic" for index in range(20)}
        clean = {
            "census": {"status": "match"},
            "spatial_screen_passed": True,
            "quality": "estimate",
            "flags": [],
        }
        rows = {
            key: {**clean, "locator_disagreement_m": index * 10}
            for index, key in enumerate(selection)
        }
        summary = measure(selection, ["held"], rows)
        self.assertTrue(summary["accepted_for_address_level_expansion"])
        self.assertEqual(
            (
                summary["selected"],
                summary["submitted"],
                summary["p95_locator_disagreement_m"],
            ),
            (21, 20, 180),
        )
        rows["19"]["locator_disagreement_m"] = None
        self.assertIn(
            "insufficient_reference_pairs",
            measure(selection, [], rows)["review_reasons"],
        )


class EligibilityAndOutputTests(unittest.TestCase):
    def test_acute_inpatient_and_emergency_evidence_are_independent(self):
        pos = observation("pos", classification="general_acute_short_term")
        care = observation("care", CARE_SOURCE, emergency=False)
        (site,) = reconcile([pos, care]).candidates
        unverified = evaluate(site)
        self.assertEqual(unverified["acute_inpatient"]["eligibility"], "unknown")
        self.assertEqual(unverified["emergency"]["evidence"], "negative")
        accepted = evaluate(
            site,
            operation="verified_operating",
            operation_as_of=AS_OF,
            operation_evidence="ref",
            campus_verified=True,
            geographic_eligible=True,
        )
        self.assertEqual(accepted["acute_inpatient"]["eligibility"], "eligible")
        self.assertEqual(accepted["emergency"]["eligibility"], "ineligible")

    def test_reh_excludes_inpatient_and_can_have_emergency_evidence(self):
        reh = observation("pos", classification="rural_emergency")
        care = observation("care", CARE_SOURCE, emergency=True)
        (site,) = reconcile([reh, care]).candidates
        decision = evaluate(site, campus_verified=True)
        self.assertEqual(decision["acute_inpatient"]["eligibility"], "ineligible")
        self.assertEqual(decision["emergency"]["evidence"], "positive")
        self.assertEqual(decision["emergency"]["eligibility"], "unknown")

    def test_conflicting_and_absent_service_evidence(self):
        pos = observation("pos", classification="psychiatric")
        care = observation("care", CARE_SOURCE, service_class="Acute Care Hospitals")
        (site,) = reconcile([pos, care]).candidates
        decision = evaluate(site, operation="verified_operating")
        self.assertEqual(decision["operational_status"], "unverified")
        self.assertEqual(decision["acute_inpatient"]["eligibility"], "conflicting")
        self.assertEqual(decision["emergency"]["reasons"], ["missing_service_evidence"])

    def test_gates_separate_local_map_accessibility_and_publication(self):
        (site,) = reconcile(
            [observation("pos"), observation("state", HHSC_SOURCE, license_id="0007")]
        ).candidates
        geo = {
            "census": {"point": POINT},
            "flags": [],
            "source_ids": ["census_geocoder"],
            "quality": "suitable_address_level_estimate",
            "spatial_screen_passed": True,
            "verified_campus_coordinates": False,
        }
        (row,) = _candidate_rows(
            [site], {site.key: geo}, "federal_plus_state", {}, False
        )
        self.assertIsNotNone(row["campus_id"])
        self.assertTrue(row["local_research_map_eligible"])
        self.assertFalse(row["geographic_accessibility_eligible"])
        self.assertFalse(row["publication"]["eligible"])
        trusted = {
            "source_ids": [POS_SOURCE],
            "scope": "federal_only",
            "campus_id": row["campus_id"],
            "identity": "verified_campus",
            "geography": {"quality": "independently_supported_campus_location"},
            "services": {"operational_status": "verified_operating"},
        }
        self.assertEqual(publication_reasons(trusted, pilot_accepted=True), [])
        trusted["source_ids"].append(HHSC_SOURCE)
        self.assertEqual(
            publication_reasons(trusted, pilot_accepted=True),
            ["restricted_or_unreviewed_source"],
        )

    def test_deterministic_content_addressed_output_detects_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            data = {"records.json": {"b": [2], "a": [AS_OF]}}
            first = _save_bundle(directory, data, "Synthetic report\n")
            self.assertEqual(first, _save_bundle(directory, data, "Synthetic report\n"))
            (first / "quality.md").write_text("Different report")
            with self.assertRaisesRegex(PipelineError, "changed bytes"):
                _save_bundle(directory, data, "Synthetic report\n")


class FixtureWorkflowTests(unittest.TestCase):
    def test_pinned_workbook_preserves_license_and_rejects_corrupt_bytes(self):
        fields = sorted(HHSC_COLUMNS)
        input_values = {
            "NAME": "Synthetic Hospital",
            "CCN_NUMBER": "450000",
            "LICENSE_NUMBER": "0007",
            "EFFECTIVE_DATE": "1/1/2026",
            "EXPIRATION_DATE": "12/31/2026",
            "ADDRESS": ADDRESS.street,
            "CITY": ADDRESS.city,
            "STATE": ADDRESS.state,
            "ZIP": ADDRESS.zip5,
            "COUNTY": "Example",
            "TYPE_OFFACILITY": "General Hospital",
        }
        ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        sheet_rows = []
        for number, values in enumerate(
            (fields, [input_values[field] for field in fields]), start=3
        ):
            cells = [
                f'<c r="{letter}{number}" t="inlineStr"><is><t>{value}</t></is></c>'
                for letter, value in zip("ABCDEFGHIJK", values, strict=True)
            ]
            sheet_rows.append(f'<row r="{number}">{"".join(cells)}</row>')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "synthetic.xlsx"
            with ZipFile(path, "w") as workbook:
                workbook.writestr("xl/sharedStrings.xml", f"<sst {ns}/>")
                workbook.writestr(
                    "xl/worksheets/sheet1.xml",
                    f"<worksheet {ns}><sheetData>{''.join(sheet_rows)}</sheetData></worksheet>",
                )
            pin = {
                "sha256": file_digest(path),
                "bytes": path.stat().st_size,
                "as_of": AS_OF.isoformat(),
                "records": 1,
            }
            (row,) = read_hhsc(path, pin)
            self.assertTrue(row.contemporary)
            self.assertEqual(
                (row.reported_identifier, row.license_id, row.reported_county),
                ("450000", "0007", "Example"),
            )
            self.assertTrue(row.ref.endswith(":4"))
            path.write_bytes(b"fixture checksum mismatch")
            with self.assertRaisesRegex(PipelineError, "pinned Phase 2B artifact"):
                read_hhsc(path, pin)

    def test_synthetic_run_replays_the_bundle_and_holds_restricted_output(self):
        geographic_fixture = geography()
        federal = [observation("pos", county="48001"), observation("care", CARE_SOURCE)]
        state = [observation("state", HHSC_SOURCE, license_id="0007")]
        inventory = [
            {
                "record_id": "pos",
                "ccn": {"value": "450000", "state": "known"},
                "flags": ["cross_source_address_difference"],
                "certification_status": {"value": "active_provider_code"},
            }
        ]
        reference = ReferencePoint(
            "synthetic", "450000", ADDRESS, POINT, "POINTADDRESS", "20240101", ""
        )
        pins = {
            "artifacts": {
                name: {"sha256": "synthetic", "records": 1}
                for name in ("dshs-general.json", "dshs-psychiatric.json")
            }
        }
        with (
            tempfile.TemporaryDirectory() as folder,
            patch(
                "data_pipeline.phase2b.__main__.read_polygons",
                side_effect=[
                    {"48": geographic_fixture.state},
                    geographic_fixture.counties,
                ]
                * 2,
            ),
            patch(
                "data_pipeline.phase2b.__main__.read_representatives",
                return_value=({}, {}),
            ),
            patch(
                "data_pipeline.phase2b.__main__.read_references",
                side_effect=[[reference], []] * 2,
            ),
            patch(
                "data_pipeline.phase2b.geocode._submit",
                return_value=csv_bytes(census_row(ADDRESS)),
            ) as submit,
        ):
            campus = Path(folder)
            args = (campus, campus / "inputs", pins, federal, state, inventory)
            first = run(*args, online=True, registry={})
            second = run(*args, online=False, registry={})
            self.assertEqual(first, second)
            submit.assert_called_once()
            report = json.loads((second / "quality.json").read_text(encoding="utf-8"))
            self.assertEqual(report["federal_plus_state"]["verified_campuses"], 1)
            self.assertEqual(report["federal_only"]["verified_campuses"], 0)
            self.assertFalse(report["pilot"]["accepted_for_address_level_expansion"])
            self.assertEqual(report["public_review_candidates"], 0)


if __name__ == "__main__":
    unittest.main()
