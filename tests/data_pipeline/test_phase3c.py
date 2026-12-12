"""Synthetic Phase 3C verification without network access or large data."""

import json
import math
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from shapely import STRtree, box

from data_pipeline.phase3c import hrsa
from data_pipeline.phase3c.benchmark import reference, synthetic_network
from data_pipeline.phase3c.coverage import search_edge_bounds
from data_pipeline.phase3c.evidence import (
    Claim,
    Position,
    PremisesCheck,
    evaluate,
    publication_gate,
)
from data_pipeline.phase3c.pilot import reviewed_claims
from data_pipeline.phase3c.population import load_region
from data_pipeline.phase3c.proximity import (
    Campus,
    Coverage,
    Point,
    PopulationPoint,
    UnresolvedCampus,
    assign,
    bounds_from_reviewed_cap,
    distances,
    geographic_summaries,
    summarize,
)
from data_pipeline.phase3c.reconcile import (
    ProviderRow,
    address,
    compare,
    hrsa_rows,
    point_counties,
)
from data_pipeline.phase3c.sensitivity import coarsen, removal
from data_pipeline.sources import PipelineError

SERVICE = "acute_inpatient"
ACUTE = frozenset({SERVICE})
POINT = PopulationPoint("990010000011001", Point(-98, 34), 10, 2)
EXHAUSTIVE = Coverage(True, exhaustive=True)


class CaptureTest(unittest.TestCase):
    def source(self, url):
        query = parse_qs(urlsplit(url).query)
        if url.startswith(hrsa.ITEM):
            return hrsa.canonical({"id": hrsa.ITEM.rsplit("/", 1)[1]})
        if url.startswith(hrsa.SERVICE + "?"):
            return hrsa.canonical(
                {
                    "serviceItemId": hrsa.ITEM.rsplit("/", 1)[1],
                    "spatialReference": {"wkid": 4326},
                }
            )
        if url.startswith(hrsa.SERVICE + "/info/"):
            return b"{}"
        layer = int(urlsplit(url).path.split("MapServer/")[1][0])
        if not urlsplit(url).path.endswith("/query"):
            return hrsa.canonical(
                {
                    "name": hrsa.NAMES[layer],
                    "id": layer,
                    "geometryType": "esriGeometryPoint",
                    "maxRecordCount": 1000,
                    "fields": [
                        {
                            "name": field,
                            "type": "esriFieldTypeOID"
                            if index == 0
                            else "esriFieldTypeString",
                        }
                        for index, field in enumerate(hrsa.FIELDS)
                    ],
                }
            )
        self.assertIn("'TX'", query["where"][0])
        if "returnIdsOnly" in query:
            return hrsa.canonical(
                {"objectIdFieldName": "OBJECTID", "objectIds": list(range(202, 0, -1))}
            )
        self.assertEqual(query["outSR"], ["4326"])
        self.assertEqual(query["orderByFields"], ["OBJECTID ASC"])
        requested = list(map(int, query["objectIds"][0].split(",")))
        self.assertLessEqual(len(requested), hrsa.PAGE_SIZE)
        return hrsa.canonical(
            {
                "geometryType": "esriGeometryPoint",
                "spatialReference": {"wkid": 4326},
                "features": [
                    {
                        "attributes": dict.fromkeys(hrsa.FIELDS)
                        | {
                            "OBJECTID": item,
                            "CMS_PROVIDER_STATE_ABBR": "TX",
                            "CMS_PROVIDER_NUM": "999999",
                            "FACILITY_NM": "Synthetic place",
                        },
                        "geometry": {"x": -98, "y": 34},
                    }
                    for item in reversed(requested)
                ],
            }
        )

    def test_complete_paginated_capture_and_tamper_evident_replay(self):
        with TemporaryDirectory() as path, patch.object(hrsa, "fetch", self.source):
            capture = hrsa.acquire(Path(path))
            result = hrsa.replay(capture)
            self.assertEqual(
                [202, 202], [len(layer["features"]) for layer in result["layers"]]
            )
            self.assertEqual(
                202, result["layers"][0]["features"][-1]["attributes"]["OBJECTID"]
            )
            self.assertEqual(capture, hrsa.acquire(Path(path)))
            (capture / "0000.json").write_bytes(b"{}")
            with self.assertRaisesRegex(PipelineError, "failed byte verification"):
                hrsa.replay(capture)

    def test_short_duplicate_and_changed_pages_fail(self):
        for issue in ("short", "duplicate", "changed", "crs", "truncated"):
            with self.subTest(issue=issue):
                page = 0

                def damaged(url, issue=issue):
                    nonlocal page
                    value = json.loads(self.source(url))
                    if "features" in value:
                        page += 1
                        if issue == "short":
                            value["features"].pop()
                        elif issue == "duplicate":
                            value["features"].append(value["features"][0])
                        elif issue == "changed" and page > 4:
                            value["features"][0]["geometry"]["x"] = -99
                        elif issue == "crs":
                            value["spatialReference"]["wkid"] = 2276
                        elif issue == "truncated":
                            value["exceededTransferLimit"] = True
                    return hrsa.canonical(value)

                with self.assertRaises(PipelineError):
                    hrsa.consistent_capture(damaged)

    def test_coordinate_missing_invalid_and_duplicate_points_are_distinct_quality_states(
        self,
    ):
        result = hrsa.sweep(self.source)
        rows = result["layers"][0]["features"]
        rows[0]["geometry"] = None
        rows[1]["geometry"]["x"] = True
        converted = hrsa_rows(result)
        self.assertEqual(
            ["missing", "invalid", "valid_global"],
            [item.coordinate_state for item in converted[:3]],
        )
        self.assertNotEqual(converted[2].ref, converted[3].ref)
        self.assertEqual(converted[2].point, converted[3].point)


class IdentityEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.effective = date(2026, 7, 1)
        self.retrieved = date(2026, 12, 11)

    def claim(self, kind, lineage="A", **values):
        return Claim(
            kind,
            "site",
            f"https://{lineage.lower()}.example.org/item",
            lineage,
            lineage,
            self.effective,
            self.retrieved,
            "cleared",
            **values,
        )

    def test_provider_join_preserves_state_address_and_county_conflicts(self):
        tx = address("42 W Main Street", "Example", "TX", "00001")
        ok = address("42 W Main St.", "Example", "OK", "00001")
        record = ProviderRow(
            "hrsa:0:1", "999999", "Synthetic Hospital", "TX", tx, "critical_access"
        )
        peer = replace(record, address=ok, county="40001")
        disagree = compare(record, [peer], ("48001",))
        self.assertEqual(
            {
                "address": "disagree",
                "name": "agree",
                "classification": "agree",
                "county": "disagree",
            },
            disagree,
        )
        self.assertEqual(
            compare(record, [peer, replace(peer, address=tx)], ())["address"],
            "agree_and_disagree",
        )

    def test_readiness_requires_independent_measured_campus_and_service_evidence(self):
        premises = self.claim("premises", authority="official_premises")
        check = self.claim("premises_crosscheck", "B")
        position = Position(POINT.point, 50, "service_entrance", premises)
        claims = [
            premises,
            check,
            self.claim("identity", "B", subject="999999"),
            self.claim("operating"),
            self.claim("public_access", service=SERVICE),
            self.claim("service", service=SERVICE),
            self.claim("service", service="general_emergency"),
        ]
        result, campus = evaluate(
            "site", "999999", True, position, claims, PremisesCheck(check, 20, 10)
        )
        self.assertEqual(result["service_level_4"], [SERVICE])
        self.assertFalse(result["dated_public_access_usable"]["general_emergency"])
        self.assertEqual(campus.services, ACUTE)
        self.assertEqual(campus.uncertainty_km, 0.05)
        for changed, passes in (
            (PremisesCheck(check, 45, 10), False),
            (PremisesCheck(replace(check, lineage="A"), 20, 10), False),
            (None, False),
        ):
            with self.subTest(changed=changed):
                decision, rejected = evaluate(
                    "site", "999999", True, position, claims, changed
                )
                self.assertTrue(decision["geography_level_2"])
                self.assertEqual(decision["campus_level_3"], passes)
                self.assertIsNone(rejected)
        _, other_provider = evaluate(
            "site", "999998", True, position, claims, PremisesCheck(check, 20, 10)
        )
        self.assertIsNone(other_provider)

    def test_temporal_conflict_staleness_and_restricted_rights(self):
        base = self.claim("operating")
        for positive in (
            replace(base, effective=None),
            replace(base, effective=date(2024, 1, 1)),
            replace(base, through=date(2026, 10, 1)),
            replace(base, rights="restricted"),
        ):
            result, _ = evaluate("site", "999999", True, None, [positive])
            self.assertFalse(result["dated_operation_usable"])
        conflict = replace(base, effective=date(2025, 12, 2), supports=False)
        result, _ = evaluate("site", "999999", True, None, [base, conflict])
        self.assertFalse(result["dated_operation_usable"])
        displaced = replace(base, campus_ref="other-campus")
        with self.assertRaisesRegex(ValueError, "campus-specific"):
            evaluate("site", "999999", True, None, [displaced])

    def test_release_checks_deny_fictional_or_unlicensed_outputs(self):
        approved = dict(
            observed=True,
            facility_evidence_approved=True,
            population_evidence_approved=True,
            field_provenance_complete=True,
            versions_frozen=True,
            rights_and_attribution_cleared=True,
            coverage_validated=True,
            calculations_validated=True,
            reproducible=True,
            content_digests_verified=True,
        )
        self.assertTrue(publication_gate(**approved)["approved"])
        for field in approved:
            result = publication_gate(**(approved | {field: False}))
            self.assertEqual({"approved": False, "unmet": [field]}, result)

    def test_register_is_bound_to_frozen_protocol_and_complete_observation_set(self):
        with TemporaryDirectory() as path:
            folder = Path(path)
            observations = folder / "observations.json"
            observations.write_bytes(
                hrsa.canonical(
                    [
                        {
                            "ref": "synthetic.1",
                            "ccn": "999999",
                            "source": "pos",
                            "name": "Fictional Hospital",
                        },
                    ]
                )
            )
            register = folder / "review.json"
            content = {
                "observations_sha256": hrsa.digest(observations.read_bytes()),
                "protocol_sha256": hrsa.digest(
                    hrsa.canonical(json.loads(hrsa.PROTOCOL.read_bytes()))
                ),
                "sources": {},
                "candidates": [
                    {
                        "observations": ["synthetic.1"],
                        "campus_ref": "site",
                        "ccn": "999999",
                        "provider_level_1": True,
                        "disposition": "reviewed",
                        "claims": [],
                    }
                ],
            }
            register.write_bytes(hrsa.canonical(content))
            decisions, _ = reviewed_claims(register, observations)
            self.assertTrue(decisions[0]["provider_level_1"])
            register.write_bytes(hrsa.canonical(content | {"candidates": []}))
            with self.assertRaisesRegex(PipelineError, "untreated"):
                reviewed_claims(register, observations)
            observations.write_text("[]")
            with self.assertRaisesRegex(PipelineError, "exact source"):
                reviewed_claims(register, observations)


class PopulationTest(unittest.TestCase):
    def test_loader_enforces_geoid_weights_unique_rows_and_excluded_denominator(self):
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "geography").mkdir()
            (folder / "normalized").mkdir()
            (folder / "geography/block-points.csv").write_text(
                "geoid,longitude,latitude,P1_001N,P5_001N\n990010000011001,-98,34,10,2\n"
            )
            exclusions = folder / "geography/excluded-positive-block-points.csv"
            exclusions.write_text("geoid,reason,P1_001N\n990010000011002,water,3\n")
            (folder / "normalized/pl2020-county.jsonl").write_text(
                json.dumps(
                    {
                        "geoid": "99001",
                        "name": "Fictional County",
                        "reference_period": ["2020-04-01"] * 2,
                        "resident_population": 13,
                        "group_quarters_population": 3,
                    }
                )
            )
            result = load_region(folder, {"99001"})
            self.assertEqual([POINT], result.points)
            self.assertEqual(13, result.totals()["enumerated"])
            self.assertEqual(3, result.totals()["excluded"])
            exclusions.write_text("geoid,reason,P1_001N\n990010000011001,water,3\n")
            with self.assertRaisesRegex(PipelineError, "repeated"):
                load_region(folder, {"99001"})

    def test_geographic_spatial_index_and_boundaries_agree_with_brute_force(self):
        counties = {"first": box(-99, 33, -98, 35), "second": box(-98, 33, -97, 35)}
        index = STRtree(list(counties.values()))
        self.assertEqual(
            point_counties(POINT.point, counties, index), ("first", "second")
        )
        self.assertEqual(point_counties(Point(-97.5, 34), counties, index), ("second",))


class ProximityTest(unittest.TestCase):
    def test_search_edge_bounds_are_conservative_and_handle_exterior_and_holes(self):
        area = box(-99, 33, -97, 35)
        western_edge = Point(-99, POINT.point.lat)
        self.assertLess(
            search_edge_bounds([POINT], area)[POINT.geoid],
            reference(POINT.point, western_edge),
        )
        self.assertGreater(search_edge_bounds([POINT], area)[POINT.geoid], 85)
        self.assertEqual(
            search_edge_bounds([POINT], box(-102, 33, -99, 35))[POINT.geoid], 0
        )
        self.assertEqual(
            search_edge_bounds([POINT], area.difference(box(-98.1, 33.9, -97.9, 34.1)))[
                POINT.geoid
            ],
            0,
        )

    def test_matrix_matches_independent_reference_including_global_edges(self):
        points, sites = synthetic_network(130)
        destinations = [site.point for site in sites] + [
            Point(179.999999, 0),
            Point(180, 89.99999),
        ]
        origins = [row.point for row in points] + [Point(0, 0), Point(-179.99, 89.9999)]
        for row, origin in zip(distances(origins, destinations), origins, strict=True):
            for actual, site in zip(row, destinations, strict=True):
                self.assertAlmostEqual(reference(origin, site), actual, places=8)
        for invalid in ((True, 30), (200, 30), (-98, math.nan), (-98, "30")):
            with self.assertRaises(ValueError):
                Point(*invalid)

    def test_ties_chunking_and_reproducibility(self):
        points, sites = synthetic_network(130)
        self.assertEqual(
            assign(points, sites, SERVICE, EXHAUSTIVE, chunk_size=7),
            assign(
                reversed(points), reversed(sites), SERVICE, EXHAUSTIVE, chunk_size=111
            ),
        )
        sites = [
            Campus("b", Point(-98.1, 34), 0, ACUTE),
            Campus("a", Point(-97.9, 34), 0, ACUTE),
        ]
        self.assertEqual(assign([POINT], sites, SERVICE, EXHAUSTIVE)[0].campus_id, "a")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            assign([POINT, POINT], sites, SERVICE, EXHAUSTIVE)

    def test_weighted_ecdf_denominators_and_unavailable_network(self):
        first = Campus("site", POINT.point, 0, ACUTE)
        remote = PopulationPoint("990010000011002", Point(-96, 34), 11)
        boundary = PopulationPoint("990010000011003", POINT.point, 7)
        summarized = summarize(
            assign(
                [POINT, remote, boundary],
                [first],
                SERVICE,
                Coverage(True, {POINT.geoid: 300, remote.geoid: 300}),
            ),
            4,
            [10],
        )
        self.assertEqual(
            (32, 28, 21, 7, 4),
            tuple(
                summarized[key]
                for key in (
                    "enumerated",
                    "represented",
                    "assigned",
                    "unresolved",
                    "excluded",
                )
            ),
        )
        self.assertAlmostEqual(
            reference(remote.point, first.point),
            summarized["assigned_weighted_median_km"],
        )
        self.assertAlmostEqual(
            reference(remote.point, first.point) * 11 / 21,
            summarized["assigned_weighted_mean_km"],
        )
        self.assertEqual(
            {
                "denominator": 32,
                "excluded": 4,
                "within": 10,
                "beyond": 11,
                "unassigned": 0,
                "unresolved": 7,
            },
            summarized["thresholds"][10],
        )
        for coverage, state in (
            (EXHAUSTIVE, "unassigned"),
            (Coverage(False), "unresolved"),
        ):
            result = summarize(assign([POINT], [], SERVICE, coverage), 3, [10])
            self.assertEqual(result[state], 10)
            self.assertEqual(result["distance_summary_status"], "unavailable")
            self.assertIsNone(result["assigned_weighted_median_km"])
            self.assertEqual(result["enumerated"], 13)

    def test_cross_border_candidate_coverage_and_coordinate_uncertainty(self):
        south = Campus("synthetic-south", Point(-98, 33.8), 0, ACUTE)
        north = Campus("synthetic-north", Point(-98, 34.01), 0.2, ACUTE)
        self.assertEqual(
            assign([POINT], [south, north], SERVICE, EXHAUSTIVE)[0].campus_id,
            north.campus_id,
        )
        boundary = bounds_from_reviewed_cap([POINT], POINT.point, 2)
        self.assertEqual(
            assign([POINT], [south, north], SERVICE, Coverage(True, boundary))[
                0
            ].status,
            "assigned",
        )
        self.assertEqual(
            assign([POINT], [south, north], SERVICE, Coverage(False, boundary))[
                0
            ].status,
            "unresolved",
        )
        unknown = UnresolvedCampus("other", ACUTE)
        self.assertEqual(
            assign([POINT], [north], SERVICE, EXHAUSTIVE, [unknown])[0].reason,
            "unresolved_candidate",
        )
        outside = replace(unknown, point=south.point, uncertainty_km=1)
        self.assertEqual(
            assign([POINT], [north], SERVICE, EXHAUSTIVE, [outside])[0].status,
            "assigned",
        )
        tied = replace(south, point=north.point)
        self.assertEqual(
            assign([POINT], [tied, north], SERVICE, EXHAUSTIVE)[0].reason,
            "coordinate_uncertainty",
        )
        result = summarize(assign([POINT], [north], SERVICE, EXHAUSTIVE), 0, [1.1])
        self.assertEqual(result["thresholds"][1.1]["unresolved"], 10)

    def test_resolution_and_removal_conserve_weights_and_cannot_improve_minimum(self):
        points, sites = synthetic_network(130)
        first = assign(points, sites, SERVICE, EXHAUSTIVE)
        for site in sites:
            after = assign(
                points,
                [alternative for alternative in sites if alternative != site],
                SERVICE,
                EXHAUSTIVE,
            )
            self.assertGreaterEqual(
                removal(first, after, site.campus_id)["distance_increased"], 0
            )
        for level in ("block_group", "tract", "county"):
            aggregate = coarsen(points, level)
            self.assertEqual(
                sum(p.weight for p in aggregate), sum(p.weight for p in points)
            )
        summaries = geographic_summaries(
            assign(
                [POINT], [Campus("only", POINT.point, 0, ACUTE)], SERVICE, EXHAUSTIVE
            ),
            {"990010000011004": 5},
            [10],
        )
        self.assertEqual(summaries["tract"]["99001000001"]["enumerated"], 15)
        self.assertEqual(summaries["county"]["99001"]["excluded"], 5)
