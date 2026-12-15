"""Construct explicit historical decisions, fiscal factors and descriptive samples."""

from calendar import monthrange
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction

YEARS = tuple(range(2020, 2025))
METRICS = {
    "net_patient_revenue": "flow",
    "operating_expense": "flow",
    "patient_service_income": "flow",
    "net_income": "flow",
    "assets": "stock",
    "liabilities": "stock",
    "charity_care_cost": "flow",
    "non_medicare_uncompensated_cost": "flow",
    "reported_beds": "original",
    "bed_days": "original",
    "inpatient_days": "original",
    "discharges": "original",
    "payroll_fte": "original",
    "historical_occupancy_proxy": "original",
    "inpatient_days_per_discharge": "original",
    "patient_service_margin": "original",
    "report_total_margin": "original",
    "current_ratio": "original",
    "liabilities_to_assets": "original",
}
MINIMUM = 20
END_WINDOW = 92
CLASS_UNKNOWN = {"", "NA", "UNKNOWN", "N/A"}
ANOMALIES = {
    "historical_occupancy_proxy": "historical_occupancy_proxy_above_100_pct",
    "patient_service_margin": "patient_service_margin_absolute_above_100_pct",
    "report_total_margin": "report_total_margin_absolute_above_100_pct",
}


@dataclass(frozen=True)
class Observation:
    index: int
    id: str
    ccn: str
    cohort: int
    number: str
    start: date
    end: date
    eligible: bool
    classification: str
    control: str
    rurality: str
    beds: int | None
    teaching: bool | None
    flags: tuple[str, ...]
    values: tuple[str | int | None, ...]


def money_round(value: Fraction) -> str:
    cents = round(value * 100)
    whole, change = divmod(abs(cents), 100)
    return f"{'-' if cents < 0 else ''}{whole}.{change:02d}"


def monthly_average(
    start: date, end: date, values: dict[str, str | None]
) -> Fraction | None:
    year, month = start.year, start.month
    weighted = Fraction()
    while (year, month) <= (end.year, end.month):
        month_start = date(year, month, 1)
        month_end = month_start.replace(day=monthrange(year, month)[1])
        days = (min(end, month_end) - max(start, month_start)).days + 1
        value = values.get(f"{year:04d}-{month:02d}")
        if value is None:
            return None
        weighted += Fraction(value) * days
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return weighted / ((end - start).days + 1)


def factors(
    start: date, end: date, months: dict, reference: Fraction
) -> tuple[str | None, str | None]:
    average = monthly_average(start, end, months)
    end_month = months.get(end.isoformat()[:7])
    return (
        str(reference / average) if average else None,
        str(reference / Fraction(end_month)) if end_month else None,
    )


def adjusted(value, factor):
    return (
        money_round(Fraction(value) * Fraction(factor))
        if value is not None and factor
        else None
    )


def change_values(before, after, unit):
    if before is None or after is None:
        return None, None
    first, second = Decimal(before), Decimal(after)
    with localcontext() as ctx:
        ctx.prec = 80
        difference = format(second - first, "f")
    percent = (
        money_round((Fraction(second) - Fraction(first)) * 100 / Fraction(first))
        if unit in {"nominal_USD", "beds", "days", "discharges", "FTE"}
        and first > 0
        and second >= 0
        else None
    )
    return difference, percent


def pair_value_quality(observations, decisions, adjustment, units):
    eligible = [(a, b) for a, b, state, *_ in decisions if state == "structural_only"]
    results = {}
    for i, (metric, treatment) in enumerate(METRICS.items()):
        if treatment == "original":
            modes = ("original",)
        else:
            modes = ("nominal", "real")
        results[metric] = {}
        for mode in modes:
            change, percentages = [], 0
            for earlier, later in eligible:
                prior = observations[earlier].values[i]
                current = observations[later].values[i]
                if mode == "real":
                    column = 0 if treatment == "flow" else 1
                    prior = adjusted(prior, adjustment[earlier][column])
                    current = adjusted(current, adjustment[later][column])
                absolute, percent = change_values(prior, current, units[metric])
                if absolute is not None:
                    change.append(absolute)
                percentages += percent is not None
            results[metric][mode] = {
                "eligible_pairs": len(eligible),
                "valid_absolute": len(change),
                "valid_percentage": percentages,
                "absolute_change_percentiles": rank_values(change),
            }
    return results


def decide(
    first: Observation, second: Observation, base: dict, events: list
) -> tuple[str, list[str], list[int]]:
    if first.ccn != second.ccn or (base["earlier"], base["later"]) != (
        first.id,
        second.id,
    ):
        raise ValueError("Historical pair identity differs from the Phase 5A ledger")
    event_indices = [
        i
        for i, entry in enumerate(events)
        if first.start.isoformat() <= entry[0] <= second.end.isoformat()
    ]
    reasons = list(base["flags"])
    if event_indices:
        reasons.append("dated_chow_transaction")
    if event_indices:
        state = "documented_change"
    elif "competing_reports" in reasons:
        state = "competing_reports"
    elif any(
        reason.endswith("_changed") and reason != "fiscal_cycle_changed"
        for reason in reasons
    ):
        state = "possible_entity_change"
    elif set(reasons).intersection(
        {
            "cohort_outside_reported_calendar_years",
            "fiscal_cycle_changed",
            "nonannual_or_invalid_period",
            "gap_between_periods",
            "overlap_between_periods",
        }
    ):
        state = "incompatible_period"
    elif reasons:
        state = "insufficient_evidence"
    else:
        state = "structural_only"
    return state, reasons, event_indices


def rank_values(values: list) -> list:
    if not values:
        return [None] * 5
    ordered = sorted(values, key=Decimal)
    return [ordered[(p * len(ordered) + 99) // 100 - 1] for p in (10, 25, 50, 75, 90)]


def calculate_panels(observations, decisions, adjustments):
    annual_groups = defaultdict(list)
    coverage = defaultdict(set)
    for row in observations:
        coverage[row.ccn].add(row.cohort)
        if row.eligible and row.end.year in YEARS:
            annual_groups[row.ccn, row.end.year].append(row)
    unique = defaultdict(dict)
    for (ccn, year), entries in annual_groups.items():
        if len(entries) == 1:
            unique[ccn][year] = entries[0]
    valid_pairs = {
        (first, second)
        for first, second, state, *_ in decisions
        if state == "structural_only"
    }
    balanced = {
        ccn: series
        for ccn, series in unique.items()
        if all(year in series for year in YEARS)
        and all(
            (series[year].index, series[year + 1].index) in valid_pairs
            for year in YEARS[:-1]
        )
    }
    sizes = {
        "all_cohorts": sum(len(years) == len(YEARS) for years in coverage.values()),
        "balanced": len(balanced),
        "unbalanced": len(unique),
        "ambiguous_provider_years": sum(
            len(rows) > 1 for rows in annual_groups.values()
        ),
        "annual_outside_study": sum(
            row.eligible and row.end.year not in YEARS for row in observations
        ),
        "year_eligible": [
            sum(year in series for series in unique.values()) for year in YEARS
        ],
    }
    panels = {}
    for j, (metric, treatment) in enumerate(METRICS.items()):
        modes = ("nominal", "real") if treatment != "original" else ("nominal",)
        panels[metric] = {}
        for mode in modes:
            if mode == "real":
                column = 0 if treatment == "flow" else 1
                values = [
                    adjusted(row.values[j], adjustments[row.index][column])
                    for row in observations
                ]
            else:
                values = [row.values[j] for row in observations]
            complete = [
                series
                for series in balanced.values()
                if all(values[series[year].index] is not None for year in YEARS)
            ]
            panels[metric][mode] = {}
            for name, series in (
                ("balanced", complete),
                ("unbalanced", list(unique.values())),
            ):
                aggregate = []
                for year in YEARS:
                    selected = [
                        values[row[year].index]
                        for row in series
                        if year in row and values[row[year].index] is not None
                    ]
                    aggregate.append(
                        [
                            year,
                            len(balanced)
                            if name == "balanced"
                            else sizes["year_eligible"][year - YEARS[0]],
                            len(selected),
                            *rank_values(selected),
                        ]
                    )
                panels[metric][mode][name] = aggregate
    return sizes, panels


def scale(value):
    return None if value is None else 0 if value < 50 else 1 if value < 200 else 2


def peer_sample(
    subject,
    candidates,
    index,
    criteria=(),
    window=END_WINDOW,
    minimum=MINIMUM,
    exclude_flagged=False,
):
    metric = tuple(METRICS)[index]
    cohort_counts = Counter((row.ccn, row.cohort) for row in candidates)
    reason = None
    if not subject.eligible or cohort_counts[subject.ccn, subject.cohort] != 1:
        reason = "ineligible_subject_period"
    elif subject.classification in CLASS_UNKNOWN:
        reason = "unknown_subject_classification"
    fields = {
        "rurality": lambda row: row.rurality,
        "control": lambda row: row.control,
        "beds": lambda row: scale(row.beds),
        "teaching": lambda row: row.teaching,
    }
    if reason:
        return {"reason": reason, "eligible": 0, "valid": 0}
    possible = [
        row
        for row in candidates
        if row.ccn != subject.ccn
        and row.cohort == subject.cohort
        and row.end.year == subject.end.year
    ]
    screened = [
        row
        for row in possible
        if row.eligible
        and cohort_counts[row.ccn, row.cohort] == 1
        and row.classification == subject.classification
        and abs((row.end - subject.end).days) <= window
        and all(
            fields[key](row) not in (None, *CLASS_UNKNOWN)
            and fields[key](row) == fields[key](subject)
            for key in criteria
        )
    ]
    flag = ANOMALIES.get(metric)
    eligible = [
        row for row in screened if not (exclude_flagged and flag and flag in row.flags)
    ]
    values = [row.values[index] for row in eligible if row.values[index] is not None]
    subject_value = subject.values[index]
    result = {
        "eligible": len(eligible),
        "valid": len(values),
        "excluded": len(possible) - len(eligible),
        "unusual": sum(flag in row.flags for row in eligible),
        "subject": subject_value,
        "reason": "insufficient_valid_peers" if len(values) < minimum else None,
    }
    if len(values) < minimum:
        return result
    ranks = rank_values(values)
    result.update(
        {"quantiles": ranks, "iqr": format(Decimal(ranks[3]) - Decimal(ranks[1]), "f")}
    )
    if subject_value is not None:
        value = Decimal(subject_value)
        lower = sum(Decimal(row) < value for row in values)
        tied = sum(Decimal(row) == value for row in values)
        result.update(
            {
                "midrank": money_round(Fraction((2 * lower + tied) * 50, len(values))),
                "median_difference": format(value - Decimal(ranks[2]), "f"),
            }
        )
    return result


def sensitivity(observations, decisions, adjustments, market, peer_subjects=None):
    samples = {}
    cases = [
        ("default", {}),
        ("minimum_10", {"minimum": 10}),
        ("minimum_30", {"minimum": 30}),
        ("window_183_days", {"window": 183}),
        ("same_rurality", {"criteria": ("rurality",)}),
        ("same_bed_scale", {"criteria": ("beds",)}),
        ("remove_indicator_flags", {"exclude_flagged": True}),
    ]
    if peer_subjects is None:
        peer_subjects = [
            max(
                (
                    item
                    for item in observations
                    if item.ccn == ccn and item.cohort == 2024
                ),
                key=lambda item: item.end,
            )
            for ccn in ("450024", "451323")
        ]
    for subject in peer_subjects:
        samples[subject.ccn] = {
            metric: {
                label: peer_sample(
                    subject, observations, tuple(METRICS).index(metric), **options
                )
                for label, options in cases
            }
            for metric in (
                "net_patient_revenue",
                "patient_service_margin",
                "reported_beds",
            )
        }
    year_market = {
        key: market[f"{key[:4]}-Q{(int(key[5:]) - 1) // 3 + 1}"]
        for year in range(2019, 2026)
        for month in range(1, 13)
        if (key := f"{year}-{month:02d}")
    }
    market_reference = sum(Fraction(market[f"2024-Q{i}"]) for i in range(1, 5)) / 4
    expense_index = tuple(METRICS).index("operating_expense")
    timing = []
    expense_differences = []
    for row in observations:
        value = row.values[expense_index]
        flow, stock = adjustments[row.index]
        if not row.eligible or value is None or flow is None or stock is None:
            continue
        first = Fraction(adjusted(value, flow))
        timing.append(money_round(abs(first - Fraction(adjusted(value, stock)))))
        if row.classification == "STH":
            average = monthly_average(row.start, row.end, year_market)
            if average is None:
                continue
            expense_differences.append(
                money_round(
                    abs(
                        first
                        - Fraction(adjusted(value, str(market_reference / average)))
                    )
                )
            )
    return {
        "peer_examples": samples,
        "pair_states": dict(Counter(row[2] for row in decisions)),
        "flow_timing_expense": {
            "n": len(timing),
            "absolute_differences": rank_values(timing),
        },
        "local_market_sensitivity": {
            "n": len(expense_differences),
            "absolute_differences": rank_values(expense_differences),
        },
    }
