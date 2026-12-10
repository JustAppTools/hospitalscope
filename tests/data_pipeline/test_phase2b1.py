import copy
import json
import sqlite3
import struct
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from test_phase2b import ADDRESS, AS_OF, POINT, geography, observation

from data_pipeline.phase2b.geocode import (
    BENCHMARK,
    ENDPOINT,
    VINTAGE,
    GeocodeResult,
    request_id,
)
from data_pipeline.phase2b.model import CARE_SOURCE, normalize_address
from data_pipeline.phase2b.reconcile import reconcile
from data_pipeline.phase2b1.directory import (
    provider_observation,
    validate_provider,
    verify_directory,
)
from data_pipeline.phase2b1.locations import (
    OSM_LICENSE,
    WGS84,
    equivalent,
    hifld_coverage,
    nearby_named_osm,
    osm_name_index,
    parse_osm,
    read_hifld,
)
from data_pipeline.phase2b1.pilot import (
    PROTOCOL,
    assess,
    revised_census,
    select_holdout,
    summarize,
)
from data_pipeline.phase2b1.readiness import evaluate_levels, public_locations
from data_pipeline.phase2b1.usgs import diagnostics
from data_pipeline.sources import PipelineError, load_sources


def care_row():
    return {
        "Facility ID": "450000",
        "Facility Name": "Synthetic Hospital",
        "Hospital Type": "Acute Care Hospitals",
        "Hospital Ownership": "Government",
        "Emergency Services": "No",
        "Address": ADDRESS.street,
        "City/Town": ADDRESS.city,
        "State": "TX",
        "ZIP Code": ADDRESS.zip5,
        "County/Parish": "Synthetic County",
    }


def osm_area(ref="w1", *, tags=None):
    hospital_tags = {
        "amenity": "hospital",
        "name": "Synthetic Hospital",
        "addr:housenumber": "10",
        "addr:street": "Model Street",
    }
    square = [[-101, 31], [-101, 32], [-100, 32], [-100, 31], [-101, 31]]
    return {
        "id": ref,
        "tags": hospital_tags | (tags or {}),
        "geometry": {"type": "MultiPolygon", "coordinates": [[square]]},
    }


def osm_payload(*features):
    return {"crs": WGS84, "license": OSM_LICENSE, "features": features}


def federal_site(address=ADDRESS):
    (site,) = reconcile(
        [
            observation(
                "cms-pos-qies:release:2",
                address=address,
                county="48001",
                classification="general_acute_short_term",
            ),
            observation(
                "cms-care-compare:release:2",
                CARE_SOURCE,
                address=address,
                emergency=True,
            ),
        ]
    ).candidates
    return site


def source_census(address=ADDRESS):
    label = ", ".join((address.street, address.city, address.state, address.zip5))
    return GeocodeResult(
        request_id(address),
        label,
        "match",
        "Exact",
        label,
        "-100.5,31.5",
        POINT,
        "48001",
    )


class DirectoryTests(unittest.TestCase):
    def test_independent_reported_observation_preserves_no_and_address_only(self):
        sources = load_sources()
        record = provider_observation(sources[CARE_SOURCE], 2, care_row())
        validate_provider(record, sources)
        fields = record["fields"]
        self.assertIs(fields["reported_emergency_services"]["value"], False)
        self.assertEqual(
            fields["reported_emergency_services"]["provenance"]["input_fields"],
            ["Emergency Services"],
        )
        self.assertEqual(
            fields["certification_status"]["provenance"]["method"],
            "not_reported_in_release",
        )
        self.assertNotIn("coordinate", fields)
        self.assertNotIn("service_eligibility", fields)

    def test_directory_rejects_state_provenance_and_even_forged_federal_value_on_replay(
        self,
    ):
        sources = load_sources()
        record = provider_observation(sources[CARE_SOURCE], 2, care_row())
        changed = copy.deepcopy(record)
        changed["fields"]["street"]["provenance"]["source_id"] = "texas-hhsc"
        with self.assertRaisesRegex(PipelineError, "provenance"):
            validate_provider(changed, sources)
        forged = copy.deepcopy(record)
        forged["fields"]["street"]["value"] = "20 Restricted Street"
        with patch(
            "data_pipeline.phase2b1.directory.build_directory",
            return_value=({"observations": [record]}, []),
        ):
            verify_directory({"observations": [record]}, Path("synthetic"))
            with self.assertRaisesRegex(PipelineError, "pinned CMS"):
                verify_directory({"observations": [forged]}, Path("synthetic"))


class LocationTests(unittest.TestCase):
    def test_geo_package_validates_geometry_metadata_and_separates_archive_license(
        self,
    ):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.gpkg"
            db = sqlite3.connect(path)
            fields = "fid geom source_ID NAME ALT_NAME ADDRESS CITY STATE ZIP COUNTYFIPS LONGITUDE LATITUDE SOURCE SOURCEDATE VAL_METHOD VAL_DATE STATUS TYPE".split()
            try:
                db.executescript("""
                    CREATE TABLE gpkg_geometry_columns(table_name, column_name, geometry_type_name, srs_id, z, m);
                    INSERT INTO gpkg_geometry_columns VALUES('hospitals-3', 'geom', 'POINT', 4326, 0, 0);
                """)
                db.execute(f'CREATE TABLE "hospitals-3"({", ".join(fields)})')
                geom = b"GP\x00\x01" + struct.pack("<iBIdd", 4326, 1, 1, *POINT)
                row = (
                    1,
                    geom,
                    "0001",
                    "Synthetic Hospital",
                    "NOT AVAILABLE",
                    ADDRESS.street,
                    ADDRESS.city,
                    "TX",
                    ADDRESS.zip5,
                    "48001",
                    *POINT,
                    "https://www.hhs.texas.gov/example",
                    "2024-01-01",
                    "IMAGERY",
                    "2024-01-18",
                    "OPEN",
                    "SPECIAL",
                )
                db.execute(
                    f'INSERT INTO "hospitals-3" VALUES({", ".join("?" for _ in fields)})',
                    row,
                )
                db.commit()
                (place,) = places = read_hifld(path, "synthetic", 1)
                self.assertEqual(place.point, POINT)
                self.assertTrue(place.source_ref.endswith(":0001"))
                self.assertEqual(hifld_coverage(places)["state_source_observations"], 1)
                self.assertIn("local_only", hifld_coverage(places)["publication"])
                db.execute('UPDATE "hospitals-3" SET LONGITUDE=-110')
                db.commit()
                with self.assertRaisesRegex(PipelineError, "coordinate fields"):
                    read_hifld(path, "synthetic", 1)
            finally:
                db.close()

    def test_osm_requires_reviewed_osm_license_and_distinguishes_buildings(self):
        with self.assertRaisesRegex(PipelineError, "ODbL"):
            parse_osm(osm_payload(osm_area()) | {"license": "MIT"})
        place, building = parse_osm(
            osm_payload(osm_area(), osm_area("w2", tags={"building": "hospital"}))
        )
        self.assertEqual(place.kind, "mapped_hospital_area")
        self.assertEqual(building.kind, "building_footprint")
        self.assertEqual(place.offset_m(POINT), 0)
        self.assertGreater(place.offset_m((-99.9, 31.5)), 9000)
        self.assertEqual(
            len(
                nearby_named_osm(
                    federal_site(), osm_name_index([place, building]), geography()
                )
            ),
            2,
        )

    def test_routing_aliases_preserve_house_number_direction_units_and_zip(self):
        first = normalize_address(
            "10 Farm-to-Market Road 99 SW Suite 5", ADDRESS.city, "TX", ADDRESS.zip5
        )
        second = replace(first, street="10 FM 99 SW SUITE 5")
        self.assertTrue(equivalent(first, second))
        self.assertFalse(
            equivalent(first, replace(second, street="11 FM 99 SW SUITE 5"))
        )
        self.assertFalse(equivalent(first, replace(second, street="10 FM 99 SUITE 5")))
        self.assertFalse(
            equivalent(first, replace(second, street="10 FM 99 SW SUITE 6"))
        )
        self.assertFalse(equivalent(first, replace(second, zip5="73001")))


class PilotAndReadinessTests(unittest.TestCase):
    def setUp(self):
        self.policy = json.loads(PROTOCOL.read_text(encoding="utf-8"))
        self.site = federal_site()
        self.geocodes = {request_id(ADDRESS): source_census()}

    def test_heldout_excludes_original_address_and_never_uses_locator_data_to_pick_cases(
        self,
    ):
        other = federal_site(replace(ADDRESS, street="20 MODEL ST"))
        selected = select_holdout([self.site, other], [], {self.site.key}, self.policy)
        self.assertEqual(selected, {other.key: "other"})
        self.assertEqual(
            selected,
            select_holdout([other, self.site], [], {self.site.key}, self.policy),
        )

    def test_revised_screen_only_clears_equivalent_route_for_dual_cms(self):
        route = replace(ADDRESS, street="10 STATE HWY 99")
        alternate = replace(ADDRESS, street="10 TX 99")
        response = replace(source_census(alternate), match_type="Non_Exact")
        legacy = {
            "spatial_screen_passed": False,
            "flags": ["matched_address_disagrees", "non_exact_address_match"],
        }
        self.assertEqual(
            revised_census(federal_site(route), response, legacy),
            (True, ("federal_route_alias",)),
        )
        (single,) = reconcile([observation("pos", address=route)]).candidates
        self.assertFalse(revised_census(single, response, legacy)[0])
        self.assertFalse(
            revised_census(
                federal_site(route),
                response,
                legacy | {"flags": [*legacy["flags"], "source_county_disagreement"]},
            )[0]
        )

    def test_one_mapped_footprint_does_not_clear_small_sample_or_ambiguity(self):
        selection = {self.site.key: "other"}
        (row,) = assess(
            [self.site],
            selection,
            self.geocodes,
            geography(),
            parse_osm(osm_payload(osm_area())),
            [],
            self.policy,
        )
        self.assertEqual(row["census_footprint_offset_m"], 0)
        stats = summarize([row], self.policy)
        self.assertEqual(stats["census_to_osm_footprint_accepted"]["pairs"], 1)
        self.assertIn("insufficient_footprint_pairs", stats["blockers"])
        (ambiguous,) = assess(
            [self.site],
            selection,
            self.geocodes,
            geography(),
            parse_osm(osm_payload(osm_area(), osm_area("w2"))),
            [],
            self.policy,
        )
        self.assertIsNone(ambiguous["osm_footprint"])

    def test_geo_projection_uses_only_federal_values_and_needs_global_gate(self):
        (row,) = assess(
            [self.site],
            {self.site.key: "other"},
            self.geocodes,
            geography(),
            [],
            [],
            self.policy,
        )
        receipt = {
            "endpoint": ENDPOINT,
            "benchmark": BENCHMARK,
            "vintage": VINTAGE,
            "crs": 4269,
            "response_sha256": "synthetic",
            "retrieved_at_utc": "2026-12-10T03:00:00Z",
        }
        self.assertEqual(public_locations([row], [receipt], False), [])
        (actual,) = public_locations(
            [row | {"osm_footprint": "w123", "hifld_matches": ["state-derived"]}],
            [receipt],
            True,
        )
        self.assertEqual(actual["coordinate"], POINT)
        self.assertNotIn("w123", json.dumps(actual))
        with self.assertRaisesRegex(PipelineError, "Non-federal"):
            public_locations(
                [
                    row
                    | {"federal_refs": [*row["federal_refs"], "texas-hhsc:fixture:1"]}
                ],
                [receipt],
                True,
            )

    def test_campus_and_service_require_separate_dated_evidence(self):
        (row,) = assess(
            [self.site],
            {self.site.key: "other"},
            self.geocodes,
            geography(),
            [],
            [],
            self.policy,
        )
        day = AS_OF.isoformat()
        authority = {
            "source_url": "https://example.gov/published-premises",
            "source_ref": "survey:synthetic:1",
            "source_basis": "official_premises_geometry",
            "observed_on": day,
            "reviewed_on": day,
            "provider_id": "450000",
            "request_id": request_id(ADDRESS),
            "crs": 4269,
            "coordinate": POINT,
        }
        unreviewed = evaluate_levels(self.site, row, geography=geography())
        self.assertFalse(unreviewed["independently_corroborated"])
        campus = evaluate_levels(
            self.site, row, verification=authority, geography=geography()
        )
        self.assertTrue(campus["independently_corroborated"])
        self.assertEqual(campus["eligible_services"], [])
        operation = {
            "source_url": "https://example.gov/operating-review",
            "source_ref": "operations:synthetic:1",
            "status": "verified_operating",
            "observed_on": day,
            "reviewed_on": day,
            "request_id": request_id(ADDRESS),
        }
        result = evaluate_levels(
            self.site,
            row,
            verification=authority,
            geography=geography(),
            operation=operation,
        )
        self.assertEqual(result["eligible_services"], ["acute_inpatient", "emergency"])
        self.assertEqual(result["campus_id"], campus["campus_id"])

    def test_usgs_centroid_is_only_a_supplemental_comparison(self):
        (row,) = assess(
            [self.site],
            {self.site.key: "other"},
            self.geocodes,
            geography(),
            [],
            [],
            self.policy,
        )
        item = {
            "permanent_identifier": "synthetic-1",
            "state": "TX",
            "city": ADDRESS.city,
            "address": ADDRESS.street,
            "zipcode": ADDRESS.zip5,
            "name": "Synthetic Hospital",
            "pointlocationtype": 1,
            "source_originator": "U.S. Geological Survey",
            "loaddate": 1780963200000,
        }
        fixture = {
            "geometryType": "esriGeometryPoint",
            "spatialReference": {"wkid": 4269},
            "features": [
                {"attributes": item, "geometry": {"x": POINT[0], "y": POINT[1]}}
            ],
        }
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "usgs.json"
            path.write_text(json.dumps(fixture))
            stats, _details = diagnostics(
                path, "synthetic", 1, [self.site], [row], geography()
            )
            self.assertEqual(stats["heldout_unique_matches"], 1)
            self.assertEqual(stats["census_to_usgs_centroid"]["median_m"], 0)
            self.assertFalse(summarize([row], self.policy)["location_pilot_accepted"])
            fixture["spatialReference"]["wkid"] = 3857
            path.write_text(json.dumps(fixture))
            with self.assertRaisesRegex(PipelineError, "CRS"):
                diagnostics(path, "synthetic", 1, [self.site], [row], geography())


if __name__ == "__main__":
    unittest.main()
