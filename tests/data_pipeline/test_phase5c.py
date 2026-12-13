"""Synthetic source, fiscal and analytical reference cases."""

import csv
import json
import unittest
from dataclasses import replace
from datetime import date
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from data_pipeline.phase5a.workflow import canonical
from data_pipeline.phase5c.analysis import (
    METRICS,
    Observation,
    adjusted,
    calculate_panels,
    change_values,
    decide,
    factors,
    peer_sample,
)
from data_pipeline.phase5c.sources import (
    REQUIRED_CHOW,
    read_chow,
    read_cpi,
    url_allowed,
)
from data_pipeline.sources import Artifact, PipelineError, Source, header_digest


def observation(index: int, ccn: str, year: int, value: str | None) -> Observation:
    return Observation(
        index,
        f"report-{index}",
        ccn,
        year,
        f"{index:06d}",
        date(year, 1, 1),
        date(year, 12, 31),
        True,
        "STH",
        "4",
        "R",
        51,
        False,
        (),
        (value,) + (None,) * (len(METRICS) - 1),
    )


class FinancialHistoryTest(unittest.TestCase):
    def test_cross_year_day_weights_stocks_and_exact_cents(self):
        months = {"2023-12": "100.000", "2024-01": "200.000"}
        start, end = date(2023, 12, 30), date(2024, 1, 1)
        flow, stock = factors(start, end, months, Fraction(300))
        self.assertEqual((flow, stock), ("9/4", "3/2"))
        self.assertEqual(adjusted("19.05", flow), "42.86")
        self.assertEqual(adjusted("19.05", stock), "28.58")
        self.assertEqual(adjusted("-2.125", "1"), "-2.12")
        self.assertEqual(adjusted("9007199254740993.01", "1"), "9007199254740993.01")
        self.assertEqual(
            factors(start, end, {"2024-01": "200.000"}, Fraction(300)), (None, "3/2")
        )

    def test_cpi_pin_binds_selection_and_ignores_response_timing(self):
        raw = {
            "status": "REQUEST_SUCCEEDED",
            "responseTime": 1,
            "Results": {
                "series": [
                    {
                        "seriesID": "CUUR0000SA0",
                        "data": [
                            {"year": "2024", "period": "M01", "value": "308.417"},
                            {"year": "2024", "period": "M13", "value": "313.689"},
                        ],
                    }
                ]
            },
        }
        expected = {"months": {"2024-01": "308.417"}, "reference": "313.689"}
        pin = {
            "series": "CUUR0000SA0",
            "month_bounds": ["2024-01", "2024-01"],
            "reference": "313.689",
            "observations_sha256": sha256(canonical(expected)).hexdigest(),
        }
        self.assertEqual(read_cpi(json.dumps(raw).encode(), pin), expected)
        raw["responseTime"] = 7
        self.assertEqual(read_cpi(json.dumps(raw).encode(), pin), expected)
        raw["Results"]["series"][0]["data"][0]["value"] = "308.418"
        with self.assertRaisesRegex(PipelineError, "approved CPI observations differ"):
            read_cpi(json.dumps(raw).encode(), pin)

    def test_transaction_in_either_period_blocks_structure_and_preserves_other_reasons(
        self,
    ):
        earlier, later = (
            observation(0, "001234", 2022, "10"),
            observation(1, "001234", 2023, "20"),
        )
        base = {"earlier": earlier.id, "later": later.id, "flags": []}
        self.assertEqual(decide(earlier, later, base, [])[0], "structural_only")
        blocked = decide(
            earlier, later, base, [["2022-01-01", "CH"], ["2024-01-01", "AM"]]
        )
        self.assertEqual(
            blocked, ("documented_change", ["dated_chow_transaction"], [0])
        )
        self.assertEqual(
            decide(earlier, later, base | {"flags": ["gap_between_periods"]}, [])[0],
            "incompatible_period",
        )
        self.assertEqual(
            decide(earlier, later, base | {"flags": ["name_changed"]}, [])[0],
            "possible_entity_change",
        )
        with self.assertRaisesRegex(ValueError, "pair identity"):
            decide(earlier, replace(later, ccn="001235"), base, [])

    def test_changes_preserve_units_and_withhold_growth_on_zero_and_loss(self):
        for before in ("0", "-5"):
            self.assertIsNone(change_values(before, "5", "nominal_USD")[1])
        self.assertEqual(change_values("5", "-5", "nominal_USD"), ("-10", None))
        self.assertEqual(change_values("5", "6", "percent"), ("1", None))
        self.assertEqual(change_values("6", "7", "beds"), ("1", "16.67"))

    def test_balanced_panel_uses_indicator_complete_series(self):
        rows = [
            observation(i, "001234", year, "10")
            for i, year in enumerate(range(2020, 2025))
        ]
        rows += [
            observation(i + 5, "001235", year, None if i == 2 else "20")
            for i, year in enumerate(range(2020, 2025))
        ]
        pairs = [[i, i + 1, "structural_only"] for i in (0, 1, 2, 3, 5, 6, 7, 8)]
        sizes, samples = calculate_panels(rows, pairs, [("1", "1")] * len(rows))
        self.assertEqual(sizes["balanced"], 2)
        self.assertEqual(
            [row[2] for row in samples["net_patient_revenue"]["nominal"]["balanced"]],
            [1] * 5,
        )
        self.assertEqual(
            [row[2] for row in samples["net_patient_revenue"]["nominal"]["unbalanced"]],
            [2, 2, 1, 2, 2],
        )
        duplicate = observation(10, "001234", 2024, "1000000")
        self.assertEqual(
            calculate_panels([*rows, duplicate], pairs, [("1", "1")] * 11)[0][
                "ambiguous_provider_years"
            ],
            1,
        )

    def test_peer_subject_overlap_ties_and_minimum(self):
        subject = observation(0, "001234", 2024, "100")
        rows = [
            subject,
            observation(1, "001235", 2024, "100"),
            observation(2, "001236", 2024, "100"),
            observation(3, "001237", 2024, None),
            observation(4, "001237", 2024, "0"),
        ]
        stats = peer_sample(subject, rows, 0, minimum=2)
        self.assertEqual(
            (
                stats["eligible"],
                stats["valid"],
                stats["midrank"],
                stats["median_difference"],
            ),
            (2, 2, "50.00", "0"),
        )
        self.assertEqual(
            peer_sample(subject, rows, 0, minimum=3)["reason"],
            "insufficient_valid_peers",
        )

    def test_chow_links_only_subject_ccns_and_checks_strict_dates(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"
            row = dict.fromkeys(REQUIRED_CHOW, "")
            row.update(
                {
                    "CHOW TYPE CODE": "CH",
                    "CHOW TYPE TEXT": "CHANGE OF OWNERSHIP",
                    "EFFECTIVE DATE": "01/01/2023",
                    "CCN - BUYER": "001234",
                    "CCN - SELLER": "001235",
                }
            )
            blob = Artifact(
                "sample.csv", "https://data.cms.gov/sample.csv", "0" * 64, 1, "csv"
            )
            source = Source(
                "chow-fixture",
                "fictional",
                blob,
                blob,
                "ascii",
                header_digest(list(row)),
                tuple(row),
                1,
                {"effective_period": ["2023-01-01", "2023-01-01"]},
            )

            def write():
                with path.open("w", newline="", encoding="ascii") as stream:
                    writer = csv.DictWriter(stream, row)
                    writer.writeheader()
                    writer.writerow(row)

            write()
            events, counts = read_chow(path, source, {"001234"})
            self.assertEqual(
                dict(events),
                {("001234", "2023-01-01", "CH", "buyer"): [("chow-fixture", 1)]},
            )
            self.assertEqual(counts["different_ccn"], 1)
            row["EFFECTIVE DATE"] = "02/29/2023"
            write()
            with self.assertRaisesRegex(PipelineError, "effective date"):
                read_chow(path, source, {"001234"})
        self.assertFalse(url_allowed("https://data.cms.gov.example/record.csv"))
        self.assertFalse(url_allowed("https://owner@data.cms.gov/record.csv"))
