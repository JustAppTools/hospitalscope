"""Census identifiers and vintages shared by the source readers."""

import re
from dataclasses import dataclass
from typing import Literal

from ..sources import PipelineError

Level = Literal["state", "county", "tract", "block_group", "block"]
LEVELS: dict[str, Level] = {
    "040": "state",
    "050": "county",
    "140": "tract",
    "150": "block_group",
    "750": "block",
}
WIDTHS = dict(zip(LEVELS.values(), (2, 5, 11, 12, 15), strict=True))


@dataclass(frozen=True, slots=True)
class Geography:
    vintage: int
    level: Level
    geoid: str

    def __post_init__(self) -> None:
        if (
            type(self.vintage) is not int
            or not 1900 <= self.vintage <= 2100
            or self.level not in WIDTHS
            or not isinstance(self.geoid, str)
            or not re.fullmatch(rf"[0-9]{{{WIDTHS[self.level]}}}", self.geoid)
        ):
            raise PipelineError(f"Invalid Census identity: {self}")

    @property
    def parent(self) -> Geography | None:
        levels = list(WIDTHS)
        index = levels.index(self.level)
        if index == 0:
            return None
        level = levels[index - 1]
        return Geography(self.vintage, level, self.geoid[: WIDTHS[level]])

    def record(self) -> dict:
        parent = self.parent
        return {
            "id": f"census:{self.vintage}:{self.geoid}",
            "geoid": self.geoid,
            "summary_level": next(
                code for code, level in LEVELS.items() if level == self.level
            ),
            "level": self.level,
            "vintage": self.vintage,
            "state_fips": self.geoid[:2],
            "county_fips": self.geoid[2:5] or None,
            "tract_code": self.geoid[5:11] or None,
            "block_group_code": self.geoid[11:12] or None,
            "block_code": self.geoid[11:] if self.level == "block" else None,
            "parent_id": f"census:{parent.vintage}:{parent.geoid}" if parent else None,
        }


def qualified_geoid(value: str, vintage: int) -> Geography:
    if len(value) < 9 or value[:3] not in LEVELS or value[3:9] != "0000US":
        raise PipelineError(f"Invalid full Census GEOID: {value}")
    return Geography(vintage, LEVELS[value[:3]], value[9:])


def require_components(identity: Geography, components: list[str]) -> None:
    widths = (2, 3, 6, 4 if identity.level == "block" else 1)
    expected = []
    start = 0
    for width in widths[: len(components)]:
        expected.append(identity.geoid[start : start + width])
        start += width
    if expected != components:
        raise PipelineError(f"Component fields disagree with GEOID {identity.geoid}")


def natural(value: str, context: str) -> int:
    if not re.fullmatch(r"[0-9]+", value):
        raise PipelineError(f"Expected a nonnegative integer for {context}: {value!r}")
    return int(value)
