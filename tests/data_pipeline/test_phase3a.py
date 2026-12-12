"""Synthetic-only Phase 3A tests."""

import csv
import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import shapefile
from shapely import Point, Polygon, box

from data_pipeline.phase3a.__main__ import main
from data_pipeline.phase3a.acs import read_acs, read_table
from data_pipeline.phase3a.decennial import conservation, read_decennial
from data_pipeline.phase3a.geography import (
    NAD83_WKT,
    Boundary,
    coordinates,
    geographic_flags,
    read_boundaries,
    tiger_filename,
)
from data_pipeline.phase3a.identity import Geography, require_components
from data_pipeline.phase3a.indicators import Indicator
from data_pipeline.phase3a.inputs import LOCK, archive, ensure_cache, load_lock
from data_pipeline.phase3a.uncertainty import (
    Cell,
    Estimate,
    coefficient_of_variation,
    interval,
    parse_cell,
    proportion,
    sum_estimates,
)
from data_pipeline.phase3a.workflow import (
    block_point,
    build_snapshot,
    exclude_earlier_duplicates,
    population_row,
    verify_snapshot,
)
from data_pipeline.sources import Artifact, PipelineError, file_digest

STATE = "01"
CODES = {
    "state": ("040", "01"),
    "county": ("050", "01001"),
    "tract": ("140", "01001000100"),
    "block_group": ("150", "010010001001"),
    "block": ("750", "010010001001001"),
}


def write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream, delimiter="|").writerows(rows)


def pl_archive(path, *, broken=False):
    blocks = [*CODES.values(), ("750", "010010001001002")]
    parts = {"algeo2020.pl": [], "al000012020.pl": [], "al000032020.pl": []}
    for index, (summary, geoid) in enumerate(blocks, 1):
        logical = f"{index:07}"
        count = 12 if index <= 5 else 0
        geo = [""] * 97
        geo[:10] = [
            "PLST",
            "AL",
            summary,
            "00",
            "00",
            "000",
            "00",
            logical,
            f"{summary}0000US{geoid}",
            geoid,
        ]
        for offset, value in [
            (12, geoid[:2]),
            (14, geoid[2:5]),
            (32, geoid[5:11]),
            (33, geoid[11:12]),
            (34, geoid[11:]),
            (87, "Synthetic geography"),
            (90, str(count)),
        ]:
            geo[offset] = value
        parts["algeo2020.pl"].append("|".join(geo))
        parts["al000012020.pl"].append(
            "|".join(["PLST", "AL", "000", "01", logical, str(count)] + ["0"] * 143)
        )
        parts["al000032020.pl"].append(
            "|".join(["PLST", "AL", "000", "03", logical, "0"] + ["0"] * 9)
        )
    with ZipFile(path, "w") as bundle:
        for file, rows in parts.items():
            if broken and file == "al000012020.pl":
                rows.pop()
            bundle.writestr(file, "\n".join(rows) + "\n")


def tiger_archive(root, vintage, level):
    filename = tiger_filename(vintage, STATE, level)
    stem = root / Path(filename).stem
    suffix = "20" if level == "block" else ""
    summary, geoid = CODES[level]
    with shapefile.Writer(str(stem), shapeType=shapefile.POLYGON) as writer:
        field_values = {"GEOID" + suffix: geoid}
        components = [
            "STATEFP",
            "COUNTYFP",
            "TRACTCE",
            "BLOCKCE" if suffix else "BLKGRPCE",
        ]
        for name, value in zip(
            components, [geoid[:2], geoid[2:5], geoid[5:11], geoid[11:]], strict=True
        ):
            if value:
                field_values[name + suffix] = value
        field_values["NAME" + suffix if level in {"state", "block"} else "NAMELSAD"] = (
            "Synthetic geography"
        )
        if vintage == 2024:
            field_values["GEOIDFQ"] = f"{summary}0000US{geoid}"
        field_values.update({"ALAND" + suffix: 100, "AWATER" + suffix: 0})
        field_values["INTPTLON" + suffix] = "-90.5"
        field_values["INTPTLAT" + suffix] = "+30.5"
        if level == "block":
            field_values["POP20"] = 12
        for name, value in field_values.items():
            writer.field(name, "C" if isinstance(value, str) else "N", size=32)
        writer.poly([[[-91, 30], [-91, 31], [-90, 31], [-90, 30], [-91, 30]]])
        writer.record(**field_values)
    with ZipFile(root / filename, "w") as bundle:
        bundle.writestr(stem.name + ".prj", NAD83_WKT)
        for ext in (".shp", ".shx", ".dbf"):
            member = stem.with_suffix(ext)
            bundle.write(member, member.name)
            member.unlink()
    return root / filename


class PopulationTests(unittest.TestCase):
    def test_source_lock_and_byte_verification(self):
        document, pins = load_lock()
        self.assertEqual(len(pins), 24)
        self.assertEqual(document["sources"]["pl2020"]["period_start"], "2020-04-01")
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            invalid = workspace / "lock.json"
            data = json.loads(LOCK.read_text(encoding="utf-8"))
            data["sources"]["acs2024"]["files"].pop()
            invalid.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(PipelineError, "missing artifact pin"):
                load_lock(invalid)
            raw = workspace / "raw"
            raw.mkdir()
            path = raw / "example.dat"
            path.write_bytes(b"source")
            pin = Artifact(
                path.name,
                "https://www2.census.gov/programs-surveys/example.dat",
                file_digest(path),
                6,
                "dat",
            )
            self.assertEqual(ensure_cache(workspace, {path.name: pin}), raw)
            path.write_bytes(b"tamper")
            with self.assertRaisesRegex(PipelineError, "SHA-256"):
                ensure_cache(workspace, {path.name: pin})

    def test_archive_rejects_unexpected_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.zip"
            with ZipFile(path, "w") as bundle:
                bundle.writestr("../unexpected.dat", "record")
            with (
                self.assertRaisesRegex(PipelineError, "unsafe"),
                archive(path, {"file.dat"}, {"file.dat"}),
            ):
                self.fail("The archive should not have opened")

    def test_geography_components_and_vintages(self):
        geo = Geography(2020, "block", "010010001001002")
        self.assertEqual(geo.parent.geoid, "010010001001")
        self.assertEqual(geo.record()["block_code"], "1002")
        with self.assertRaisesRegex(PipelineError, "disagree"):
            require_components(geo, ["01", "003", "000100", "1002"])
        with self.assertRaisesRegex(PipelineError, "Invalid Census identity"):
            Geography(2020, "block", "10010001001002")
        boundary = Boundary(geo, "tiger.zip", "block", 100, 0, 1.0, 2.0, 0, ())
        with self.assertRaisesRegex(PipelineError, "vintage"):
            population_row(
                Geography(2024, "block", geo.geoid), "pl2020", {}, None, boundary
            )

    def test_decennial_population_joins_and_conserves_true_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "al2020.pl.zip"
            pl_archive(path)
            dec, rows = read_decennial(
                path, vintage=2020, state_fips=STATE, abbreviation="AL"
            )
            self.assertEqual(rows, 6)
            self.assertEqual(dec["block"]["010010001001002"].total, 0)
            report = conservation(
                dec, {"resident_population": 12, "units": {"block": 2, "state": 1}}
            )
            self.assertEqual(report["block_total"], 12)
            self.assertEqual(
                report["independent_count_differences"], {"block": 0, "state": 0}
            )
            self.assertEqual(
                report["block_sums"]["tract"]["differing_published_units"], {}
            )
            pl_archive(path, broken=True)
            with self.assertRaisesRegex(PipelineError, "alignment"):
                read_decennial(path, vintage=2020, state_fips=STATE, abbreviation="AL")

    def test_uncertainty_and_known_zero(self):
        self.assertEqual(parse_cell("0"), Cell(0))
        self.assertEqual(parse_cell("-999999999").state, "suppressed")
        self.assertEqual(parse_cell("-555555555", margin=True).annotation, "*****")
        self.assertEqual(
            parse_cell("-888888888").state, "not_applicable_or_unavailable"
        )
        self.assertEqual(parse_cell("2500+", signed=True).state, "open_ended_median")
        with self.assertRaisesRegex(PipelineError, "Unexpected ACS value"):
            parse_cell("-1")
        one = Estimate(Cell(3), Cell(4))
        two = Estimate(Cell(2), Cell(3))
        self.assertEqual(sum_estimates([one, two]), Estimate(Cell(5), Cell(5)))
        self.assertEqual(interval(one), (0, 7))
        self.assertAlmostEqual(coefficient_of_variation(one), 4 / (1.645 * 3))
        self.assertEqual(proportion(two, one)[1], "approximate_subset")
        self.assertEqual(
            proportion(one, Estimate(Cell(3), Cell(10)))[1],
            "approximate_ratio_fallback",
        )
        self.assertEqual(
            proportion(one, Estimate(Cell(0), Cell(0)))[0].estimate.state,
            "invalid_denominator_or_subset",
        )
        invalid = Estimate(parse_cell("-999999999"), Cell(0))
        self.assertEqual(
            sum_estimates([one, invalid]).estimate.state, "incomplete_components"
        )

    def test_missing_acs_column_or_unexpected_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "b01003.dat"
            write_rows(path, [["GEO_ID", "B01003_E001"], ["0400000US01", "10"]])
            with self.assertRaisesRegex(PipelineError, "missing required variables"):
                list(read_table(path, "B01003", [1], STATE, 2024))
            write_rows(
                path, [["GEO_ID", "B01003_E001", "B01003_M001"], ["0400000US01", "10"]]
            )
            with self.assertRaisesRegex(PipelineError, "invalid field count"):
                list(read_table(path, "B01003", [1], STATE, 2024))

    def test_polygons_point_containment_and_input_types(self):
        self.assertEqual(coordinates("-90.5", 30.5), (-90.5, 30.5))
        for bad in [True, "NaN", 181]:
            with self.assertRaises(ValueError):
                coordinates(bad, 0)
        bounds = box(0, 0, 2, 2)
        flags = geographic_flags(
            bounds,
            Point(4, 4),
            box(0, 0, 1, 1),
            parent_required=True,
            test_polygon_nesting=True,
        )
        self.assertEqual(
            flags,
            [
                "internal_point_outside_boundary",
                "internal_point_outside_parent",
                "polygon_not_fully_covered_by_parent",
            ],
        )
        broken = Polygon([(0, 0), (1, 1), (0, 1), (1, 0)])
        self.assertEqual(
            geographic_flags(
                broken, None, None, parent_required=False, test_polygon_nesting=False
            ),
            ["invalid_polygon"],
        )

    def test_geographic_validation_and_block_point_exclusions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            layer = tiger_archive(root, 2020, "block")
            metrics = {}
            parent = box(-92, 29, -89, 32)
            rows = list(
                read_boundaries(
                    layer, root, 2020, STATE, "block", {"010010001001": parent}, metrics
                )
            )
            boundary, _ = rows[0]
            self.assertEqual(metrics["texas_unique_geoids"], 1)
            self.assertEqual(block_point(boundary, 0), ("zero_population", None))
            self.assertEqual(
                block_point(boundary, 10), ("tiger_population_disagrees", None)
            )
            self.assertEqual(
                block_point(boundary, 12),
                ("retained", ["010010001001001", -90.5, 30.5, 12]),
            )
            with self.assertRaisesRegex(PipelineError, "vintage"):
                list(read_boundaries(layer, root, 2024, STATE, "block", {}, {}))

    def test_duplicate_shapes_exclude_earlier_block_weights(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            points = folder / "block-points.csv"
            points.write_text(
                "geoid,longitude,latitude,P1_001N,P5_001N\n01,-90,30,12,0\n02,-90,30,3,0\n",
                encoding="utf-8",
            )
            excluded = folder / "excluded-positive-block-points.csv"
            excluded.write_text("geoid,reason,P1_001N\n", encoding="utf-8")
            joins = {
                "levels": {
                    "block": {"issues_by_geoid": {"01": {"same_geometry_as": ["03"]}}}
                }
            }
            weights = {
                "counts": {"retained": 2, "geographic_validation_failed": 0},
                "population_weights": {
                    "retained": 15,
                    "geographic_validation_failed": 0,
                },
            }
            exclude_earlier_duplicates(folder, joins, weights)
            self.assertEqual(
                weights["population_weights"],
                {"retained": 3, "geographic_validation_failed": 12},
            )
            self.assertIn(
                "01,duplicate_geometry,12", excluded.read_text(encoding="utf-8")
            )
            self.assertNotIn("01,-90,30", points.read_text(encoding="utf-8"))

    def test_acs_table_geographic_availability_differs_from_a_missing_row(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            write_rows(
                root / "ACS20245YR_Table_Shells.txt",
                [
                    ["Table ID", "Unique ID", "Label", "Title", "Universe", "Type"],
                    [
                        "B01003",
                        "B01003_001",
                        "Total",
                        "Total Population",
                        "Total population",
                        "int",
                    ],
                ],
            )
            write_rows(
                root / "Geos20245YR.txt",
                [
                    [
                        "SUMLEVEL",
                        "COMPONENT",
                        "STATE",
                        "COUNTY",
                        "TRACT",
                        "BLKGRP",
                        "GEO_ID",
                        "NAME",
                    ],
                    [
                        "050",
                        "00",
                        "01",
                        "001",
                        "",
                        "",
                        "0500000US01001",
                        "Synthetic County",
                    ],
                    [
                        "150",
                        "00",
                        "01",
                        "001",
                        "000100",
                        "1",
                        "1500000US010010001001",
                        "Synthetic Block Group",
                    ],
                    ["040", "00", "01", "", "", "", "0400000US01", "Synthetic State"],
                ],
            )
            write_rows(
                root / "acsdt5y2024-b01003.dat",
                [
                    ["GEO_ID", "B01003_E001", "B01003_M001"],
                    ["0400000US01", "15", "-555555555"],
                    ["0500000US02001", "12", "4"],
                ],
            )

            @contextmanager
            def discard(_name):
                yield lambda _record: None

            catalog = (Indicator("population", "B01003", "Total population", (1,)),)
            data, report, _ = read_acs(root, 2024, STATE, discard, catalog)
            self.assertEqual(
                data["county"]["01001"]["estimates"]["population"]["value"][0][0],
                "missing_table_row",
            )
            self.assertEqual(
                data["block_group"]["010010001001"]["estimates"]["population"]["value"][
                    0
                ][0],
                "unavailable_geography",
            )
            self.assertEqual(
                report["tables"]["B01003"]["annotation_tokens"], {"moe.-555555555": 1}
            )

    def test_synthetic_snapshot_replays_and_never_targets_public(self):
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            raw = workspace / "raw"
            raw.mkdir()
            pl_archive(raw / "al2020.pl.zip")
            for year in (2020, 2024):
                for name in CODES:
                    if year == 2020 or name != "block":
                        tiger_archive(raw, year, name)
            write_rows(
                raw / "ACS20245YR_Table_Shells.txt",
                [
                    ["Table ID", "Unique ID", "Label", "Title", "Universe", "Type"],
                    [
                        "B01003",
                        "B01003_001",
                        "Total",
                        "Total Population",
                        "Total population",
                        "int",
                    ],
                ],
            )
            geo_rows = [
                [
                    summary,
                    "00",
                    geoid[:2],
                    geoid[2:5],
                    geoid[5:11],
                    geoid[11:],
                    f"{summary}0000US{geoid}",
                    "Synthetic geography",
                ]
                for summary, geoid in list(CODES.values())[:-1]
            ]
            write_rows(
                raw / "Geos20245YR.txt",
                [
                    [
                        "SUMLEVEL",
                        "COMPONENT",
                        "STATE",
                        "COUNTY",
                        "TRACT",
                        "BLKGRP",
                        "GEO_ID",
                        "NAME",
                    ],
                    *geo_rows,
                ],
            )
            write_rows(
                raw / "acsdt5y2024-b01003.dat",
                [
                    ["GEO_ID", "B01003_E001", "B01003_M001"],
                    *[[row[6], "13", "3"] for row in geo_rows],
                ],
            )
            source = {
                "period_start": "2020-04-01",
                "period_end": "2020-04-01",
                "geography_vintage": 2020,
                "files": [{"filename": "al2020.pl.zip"}],
            }
            lock = {
                "state_fips": STATE,
                "state_abbreviation": "AL",
                "independent_decennial": {
                    "resident_population": 12,
                    "units": {"block": 2},
                },
                "sources": {
                    "pl2020": source,
                    "acs2024": source | {"geography_vintage": 2024},
                },
            }
            catalog = (Indicator("population", "B01003", "Total population", (1,)),)

            def synthetic_acs(*args):
                return read_acs(*args, catalog=catalog)

            with patch("data_pipeline.phase3a.workflow.read_acs", synthetic_acs):
                digest = build_snapshot(workspace, raw, lock)
                self.assertEqual(build_snapshot(workspace, raw, lock), digest)
            snapshot = workspace / "snapshots" / f"snapshot-{digest}"
            verify_snapshot(snapshot)
            quality = json.loads(
                (snapshot / "quality.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                quality["block_points"]["population_weights"]["retained"], 12
            )
            self.assertEqual(
                quality["joins"]["pl2020"]["levels"]["block"][
                    "population_without_boundaries"
                ],
                ["010010001001002"],
            )
            self.assertEqual(quality["status"], "local_research_candidate")
            (snapshot / "quality.md").write_text("tampered", encoding="utf-8")
            with self.assertRaisesRegex(PipelineError, "differs"):
                verify_snapshot(snapshot)
        self.assertEqual(main(["--workspace", "public", "build"]), 1)


if __name__ == "__main__":
    unittest.main()
