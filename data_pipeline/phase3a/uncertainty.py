"""Preserve published ACS values and implement documented 90% MOE approximations."""

import math
import re
from dataclasses import dataclass

from ..sources import PipelineError

CONFIDENCE = 0.90
Z90 = 1.645
ANNOTATIONS = {
    "-666666666": ("unavailable", "-"),
    "-999999999": ("suppressed", "N"),
    "-888888888": ("not_applicable_or_unavailable", "(X)"),
    "-222222222": ("unavailable", "**"),
    "-333333333": ("open_ended_median", "***"),
    "-555555555": ("controlled", "*****"),
}


@dataclass(frozen=True, slots=True)
class Cell:
    value: int | float | None
    state: str = "known"
    annotation: str | None = None
    source_token: str | None = None

    def compact(self) -> int | float | list:
        if self.state == "known" and self.annotation is None:
            return self.value
        return [self.state, self.value, self.annotation, self.source_token]


@dataclass(frozen=True, slots=True)
class Estimate:
    estimate: Cell
    moe: Cell

    def compact(self) -> list:
        return [self.estimate.compact(), self.moe.compact()]


def parse_cell(raw: str, *, margin: bool = False, signed: bool = False) -> Cell:
    if not raw:
        return Cell(None, "missing")
    if raw in ANNOTATIONS:
        state, annotation = ANNOTATIONS[raw]
        if (margin and raw == "-666666666") or (
            not margin and raw in {"-222222222", "-333333333", "-555555555"}
        ):
            raise PipelineError(f"Unexpected ACS sentinel for this column: {raw}")
        return Cell(None, state, annotation, raw)
    if signed and not margin and (bounds := re.fullmatch(r"([0-9]+)([-+])", raw)):
        return Cell(int(bounds[1]), "open_ended_median", raw, raw)
    if not re.fullmatch(r"-?[0-9]+" if signed and not margin else "[0-9]+", raw):
        raise PipelineError(f"Unexpected ACS value: {raw!r}")
    return Cell(int(raw))


def unavailable(reason: str) -> Estimate:
    return Estimate(Cell(None, reason), Cell(None, reason))


def numeric_margin(value: Estimate) -> float | None:
    if value.moe.state == "controlled" and value.estimate.state == "known":
        return 0
    return value.moe.value if value.moe.state == "known" else None


def sum_estimates(values: list[Estimate]) -> Estimate:
    if len(values) == 1:
        return values[0]
    states = {item.estimate.state for item in values}
    if len(states) == 1 and states <= {"unavailable_geography", "missing_table_row"}:
        return unavailable(states.pop())
    if states != {"known"}:
        return unavailable("incomplete_components")
    total = Cell(sum(item.estimate.value for item in values))
    margins = [numeric_margin(item) for item in values]
    if any(margin is None for margin in margins):
        return Estimate(total, Cell(None, "incomplete_components"))
    return Estimate(total, Cell(math.hypot(*margins)))


def proportion(numerator: Estimate, denominator: Estimate) -> tuple[Estimate, str]:
    """Approximate a percentage of its own universe, including the Census fallback."""
    if numerator.estimate.state != "known" or denominator.estimate.state != "known":
        return unavailable("incomplete_components"), "unavailable"
    num, den = numerator.estimate.value, denominator.estimate.value
    if den <= 0 or not 0 <= num <= den:
        return unavailable("invalid_denominator_or_subset"), "unavailable"
    ratio = num / den
    n_moe, d_moe = numeric_margin(numerator), numeric_margin(denominator)
    estimate = Cell(100 * ratio)
    if n_moe is None or d_moe is None:
        return Estimate(estimate, Cell(None, "incomplete_components")), "unavailable"
    radicand = n_moe**2 - (ratio * d_moe) ** 2
    method = "approximate_subset"
    if radicand < 0:
        radicand = n_moe**2 + (ratio * d_moe) ** 2
        method = "approximate_ratio_fallback"
    return Estimate(estimate, Cell(100 * math.sqrt(radicand) / den)), method


def interval(
    value: Estimate, *, lower: float | None = 0, upper: float | None = None
) -> tuple[float, float] | None:
    margin = numeric_margin(value)
    if value.estimate.state != "known" or margin is None:
        return None
    low, high = value.estimate.value - margin, value.estimate.value + margin
    return (
        max(lower, low) if lower is not None else low,
        min(upper, high) if upper is not None else high,
    )


def coefficient_of_variation(value: Estimate) -> float | None:
    """Standard error relative to a positive estimate, as a fraction."""
    margin = numeric_margin(value)
    if value.estimate.state != "known" or value.estimate.value <= 0 or margin is None:
        return None
    return margin / (Z90 * value.estimate.value)
