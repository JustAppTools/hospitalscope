"""Read Texas P.L. 94-171 legacy summary-file P1 and P5."""

import csv
import re
from collections import Counter
from dataclasses import dataclass
from io import TextIOWrapper
from pathlib import Path

from ..sources import PipelineError
from .identity import (
    LEVELS,
    WIDTHS,
    Level,
    natural,
    qualified_geoid,
    require_components,
)
from .inputs import archive


@dataclass(frozen=True, slots=True)
class Count:
    name: str
    total: int
    group_quarters: int
    logical_record: str


CountLevels = dict[Level, dict[str, Count]]


def read_decennial(
    path: Path, *, vintage: int, state_fips: str, abbreviation: str
) -> tuple[CountLevels, int]:
    geo_name = f"{abbreviation.lower()}geo2020.pl"
    p1_name = f"{abbreviation.lower()}000012020.pl"
    p5_name = f"{abbreviation.lower()}000032020.pl"
    required = {geo_name, p1_name, p5_name}
    levels: CountLevels = {level: {} for level in WIDTHS}
    with archive(
        path, required, required | {f"{abbreviation.lower()}000022020.pl"}
    ) as bundle:
        with (
            TextIOWrapper(
                bundle.open(geo_name), encoding="iso-8859-1", newline=""
            ) as geography,
            TextIOWrapper(
                bundle.open(p1_name), encoding="iso-8859-1", newline=""
            ) as segment_1,
            TextIOWrapper(
                bundle.open(p5_name), encoding="iso-8859-1", newline=""
            ) as segment_3,
        ):
            streams = [
                csv.reader(stream, delimiter="|", quoting=csv.QUOTE_NONE, strict=True)
                for stream in (geography, segment_1, segment_3)
            ]
            try:
                row_count = 0
                for row_count, (geo, p1, p5) in enumerate(
                    zip(*streams, strict=True), 1
                ):
                    if [len(geo), len(p1), len(p5)] != [97, 149, 15]:
                        raise PipelineError(
                            f"P.L. 94-171 schema mismatch on row {row_count}"
                        )
                    logrec = f"{row_count:07}"
                    header = ["PLST", abbreviation.upper()]
                    if (
                        geo[:2] != header
                        or geo[7] != logrec
                        or p1[:5] != [*header, "000", "01", logrec]
                        or p5[:5] != [*header, "000", "03", logrec]
                    ):
                        raise PipelineError(
                            f"P.L. 94-171 LOGRECNO mismatch at row {row_count}"
                        )
                    if geo[2] not in LEVELS or geo[3:5] != ["00", "00"]:
                        continue
                    identity = qualified_geoid(geo[8], vintage)
                    if (
                        identity.geoid != geo[9]
                        or geo[2] != geo[8][:3]
                        or not identity.geoid.startswith(state_fips)
                    ):
                        raise PipelineError(
                            f"P.L. 94-171 inconsistent geography at {logrec}"
                        )
                    indices = {
                        "state": (12,),
                        "county": (12, 14),
                        "tract": (12, 14, 32),
                        "block_group": (12, 14, 32, 33),
                        "block": (12, 14, 32, 34),
                    }[identity.level]
                    require_components(identity, [geo[index] for index in indices])
                    if (
                        identity.level == "block"
                        and geo[33]
                        and geo[33] != identity.geoid[11]
                    ):
                        raise PipelineError(
                            f"P.L. 94-171 inconsistent block group at {logrec}"
                        )
                    count = natural(p1[5], "P1_001N")
                    group_quarters = natural(p5[5], "P5_001N")
                    if count != natural(geo[90], "POP100") or group_quarters > count:
                        raise PipelineError(
                            f"P.L. 94-171 contradictory population at {logrec}"
                        )
                    level = levels[identity.level]
                    if (
                        identity.geoid in level
                        or not geo[87].strip()
                        or not re.fullmatch("[0-9]{7}", logrec)
                    ):
                        raise PipelineError(
                            f"P.L. 94-171 duplicate or incomplete record at {logrec}"
                        )
                    level[identity.geoid] = Count(
                        geo[87], count, group_quarters, logrec
                    )
            except (ValueError, csv.Error) as error:
                raise PipelineError(
                    f"P.L. 94-171 segment row alignment failed: {error}"
                ) from error
    if not all(levels.values()):
        raise PipelineError("P.L. 94-171 is missing a required geography level")
    return levels, row_count


def conservation(levels: CountLevels, checks: dict) -> dict:
    blocks = levels["block"]
    comparisons = {}
    for level in ("state", "county", "tract", "block_group"):
        block_totals: Counter[str] = Counter()
        for geoid, count in blocks.items():
            block_totals[geoid[: WIDTHS[level]]] += count.total
        published = levels[level]
        comparisons[level] = {
            "published_units": len(published),
            "summed_block_total": sum(block_totals.values()),
            "published_total": sum(count.total for count in published.values()),
            "differing_published_units": {
                geoid: {"published": count.total, "block_sum": block_totals[geoid]}
                for geoid, count in sorted(published.items())
                if count.total != block_totals[geoid]
            },
            "unpublished_parent_ids": {
                geoid: block_totals[geoid]
                for geoid in sorted(block_totals.keys() - published.keys())
            },
        }
    return {
        "block_total": sum(record.total for record in blocks.values()),
        "independent_state_total": checks["resident_population"],
        "independent_count_differences": {
            level: len(levels[level]) - expected
            for level, expected in checks["units"].items()
        },
        "block_sums": comparisons,
    }
