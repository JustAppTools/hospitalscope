"""Synthetic tests of the Census publication and display gates."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from shapely import box, coverage_is_valid, from_geojson

from data_pipeline.phase3a.indicators import INDICATORS
from data_pipeline.phase3b.display import collection, simplify
from data_pipeline.phase3b.publish import (
    ACS_FIELDS,
    encoded,
    indicator_catalog,
    pack_estimate,
    publish,
    read_level,
)
from data_pipeline.sources import PipelineError


class PublicationTests(TestCase):
    def test_catalog_uses_specific_universes_and_source_tables(self):
        catalog = {item["key"]: item for item in indicator_catalog()}
        self.assertEqual(len(catalog), 25)
        self.assertEqual(
            catalog["civilian_unemployed"]["denominator_universe"],
            "Civilian labor force",
        )
        self.assertEqual(
            catalog["households_no_vehicle"]["denominator_universe"], "Households"
        )
        self.assertIn(
            "under age 19", catalog["uninsured_under_19"]["denominator_universe"]
        )
        self.assertEqual(catalog["population"]["numerator"], ["B01003_001"])

    def test_cell_annotations_are_retained_and_validated(self):
        median = next(
            item for item in INDICATORS if item.key == "median_household_income"
        )
        source = {
            "value": [250000, ["open_ended_median", None, "***", "-333333333"]],
            "value_method": "published",
        }
        self.assertEqual(
            pack_estimate(source, median), [source["value"], None, None, None]
        )
        with self.assertRaisesRegex(PipelineError, "Unexpected fields"):
            pack_estimate(source | {"restricted_geometry": "example"}, median)
        with self.assertRaisesRegex(PipelineError, "Invalid source values"):
            pack_estimate(
                source | {"value": [250000, ["suppressed", None, "***", "-333333333"]]},
                median,
            )
        with self.assertRaisesRegex(PipelineError, "Invalid source values"):
            pack_estimate(source | {"value": [True, 1]}, median)

    def test_indicator_percentage_checks_bounds_and_methods(self):
        age = next(item for item in INDICATORS if item.key == "age_under_18")
        source = {
            "value": [25, 4],
            "value_method": "approximate_sum",
            "denominator": [100, 8],
            "percentage": [25, 3.5],
            "percentage_moe_method": "approximate_subset",
        }
        self.assertEqual(len(pack_estimate(source, age)), 4)
        with self.assertRaisesRegex(PipelineError, "Invalid source values"):
            pack_estimate(source | {"percentage": [101, 2]}, age)

    def test_source_and_vintage_check_blocks_substituted_rows(self):
        reference = {
            "geography_vintage": 2024,
            "period_start": "2020-01-01",
            "period_end": "2024-12-31",
        }
        row = dict.fromkeys(ACS_FIELDS) | {
            "geoid": "48001",
            "source_id": "acs2024",
            "reference_period": ["2020-01-01", "2024-12-31"],
            "vintage": 2024,
            "level": "county",
            "publication": "local_research_candidate",
            "geographic_flags": [],
            "id": "census:2024:48001",
            "boundary_reference": {
                "artifact": "tl_2024_us_county.zip",
                "geoid": "48001",
            },
            "land_m2": 10000,
            "name": "Fixture county",
        }
        with TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.jsonl"
            path.write_bytes(encoded(row))
            with patch.dict("data_pipeline.phase3b.publish.COUNTS", county=1):
                self.assertIn("48001", read_level(path, "acs2024", "county", reference))
                for mutation in (
                    {"vintage": 2020},
                    {"source_id": "hhsc"},
                    {"facility_coordinates": []},
                ):
                    path.write_bytes(encoded(row | mutation))
                    with self.assertRaisesRegex(
                        PipelineError, "Unexpected publishable"
                    ):
                        read_level(path, "acs2024", "county", reference)

    def test_publication_check_rejects_extra_and_mutated_assets(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            public, pin = root / "population", root / "pin.json"
            files = {"counties.json": encoded({"records": [["48001", 0]]})}
            with (
                patch("data_pipeline.phase3b.publish.ROOT", root),
                patch("data_pipeline.phase3b.publish.PUBLIC", public),
                patch("data_pipeline.phase3b.publish.PIN", pin),
            ):
                publish(files, b"approved", False)
                publish(files, b"approved", True)
                (public / "counties.json").write_bytes(b"changed")
                with self.assertRaisesRegex(PipelineError, "differs"):
                    publish(files, b"approved", True)
                (public / "unexpected.json").write_bytes(b"[]")
                with self.assertRaisesRegex(PipelineError, "Unexpected artifact"):
                    publish(files, b"approved", False)

    def test_shared_display_edges_survive_simplification(self):
        polygons = {"48003": box(-99, 30, -98, 31), "48001": box(-100, 30, -99, 31)}
        features, audit = simplify(polygons, "county")
        self.assertTrue(audit["valid_coverage"])
        self.assertEqual(list(features), ["48001", "48003"])
        self.assertEqual(
            encoded(collection(features.values())),
            encoded(collection(simplify(polygons, "county")[0].values())),
        )
        self.assertTrue(
            coverage_is_valid(
                [from_geojson(encoded(feature)) for feature in features.values()]
            )
        )
        with self.assertRaisesRegex(PipelineError, "shared edges"):
            simplify(polygons | {"48005": box(-100, 30, -98, 31)}, "county")
