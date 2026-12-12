"""Deterministic data quality, descriptive distributions, and history diagnostics."""

from collections import Counter, defaultdict
from decimal import Decimal

from .indicators import FORMULAS, INDICATORS
from .reports import COHORT_CONFLICT, CONFLICTS, Report, checks, pair_flags

DESCRIPTIVE = (
    "net_patient_revenue",
    "operating_expense",
    "total_cost",
    "net_income",
    "reported_beds",
    "inpatient_days",
    "discharges",
    "payroll_fte",
    "charity_care_cost",
    "non_medicare_uncompensated_cost",
    "patient_service_margin",
    "report_total_margin",
    "current_ratio",
    "historical_occupancy_proxy",
)


def distribution(values: list[Decimal]) -> dict:
    ordered = sorted(values)
    return {
        "available": len(ordered),
        **{
            f"p{p}": format(ordered[(p * len(ordered) + 99) // 100 - 1], "f")
            if ordered
            else None
            for p in (10, 25, 50, 75, 90)
        },
    }


def cohort_quality(reports: list[Report]) -> dict:
    groups = defaultdict(Counter)
    dates = []
    collected = defaultdict(list)
    derived_reasons = defaultdict(Counter)
    indicators = defaultdict(Counter)
    flags = Counter()
    ratios = Counter()
    descriptive_denominator = 0
    for report in reports:
        descriptive = (
            report.fiscal.classification == "annual_length"
            and not (report.flags & CONFLICTS)
            and COHORT_CONFLICT not in report.flags
            and bool(report.provider_ccn)
            and bool(report.report_number)
        )
        descriptive_denominator += descriptive
        flags.update(report.flags)
        groups["fiscal_classes"][report.fiscal.classification] += 1
        groups["start_date_states"][report.fiscal.start_state] += 1
        groups["end_date_states"][report.fiscal.end_state] += 1
        if report.fiscal.days is not None:
            dates.append(report.fiscal.days)
        for key in ("ccn_facility_type", "provider_type", "control", "rural_urban"):
            groups[key][report.identity[key].strip() or "(blank)"] += 1
        for key, state in checks(report).items():
            groups[f"check:{key}"][state] += 1
            if state == "disagreement":
                report.flags.add("check_disagreement:" + key)
        for key, item in (report.reported | report.derived).items():
            indicators[key][item.state] += 1
            if item.reason:
                derived_reasons[key][item.reason] += 1
            if item.value is None:
                continue
            value = Decimal(item.value)
            if value == 0:
                indicators[key][
                    "literal_zero_value"
                    if item.state == "reported"
                    else "derived_zero_value"
                ] += 1
            if value < 0:
                indicators[key]["negative_value"] += 1
            if key.endswith("occupancy_proxy") and value > 100:
                ratios[key + "_above_100_pct"] += 1
                report.flags.add(key + "_above_100_pct")
            if (
                key in {"patient_service_margin", "report_total_margin"}
                and abs(value) > 100
            ):
                ratios[key + "_absolute_above_100_pct"] += 1
                report.flags.add(key + "_absolute_above_100_pct")
            if key in DESCRIPTIVE and descriptive:
                collected[key].append(value)
    return {
        "report_denominator": len(reports),
        "historically_descriptive_denominator": descriptive_denominator,
        "distinct_valid_provider_ccns": len(
            {item.provider_ccn for item in reports if item.provider_ccn}
        ),
        "selected_state_multiple_reports_per_ccn": sum(
            count > 1
            for count in Counter(
                item.provider_ccn for item in reports if item.provider_ccn
            ).values()
        ),
        "identity_and_period_flags": dict(flags),
        "source_classes": groups,
        "duration_days": {
            "minimum": min(dates, default=None),
            "maximum": max(dates, default=None),
        },
        "measurement_states": indicators,
        "measurement_reasons": derived_reasons,
        "ratio_flags": dict(ratios),
        "descriptive_nearest_rank_annual_length_nonoverlapping": {
            key: distribution(collected[key]) for key in DESCRIPTIVE
        },
    }


def compare_histories(histories: dict[str, list[Report]]) -> tuple[dict, list[dict]]:
    pairs = []
    reasons = Counter()
    coverage = Counter()
    available_for_comparison = Counter()
    metric_ids = [item.id for item in (*INDICATORS, *FORMULAS)]
    for provider, observations in histories.items():
        coverage[len({row.cohort for row in observations})] += 1
        sorted_rows = sorted(
            (row for row in observations if row.fiscal.days is not None),
            key=lambda row: (row.fiscal.start, row.fiscal.end, row.observation_id),
        )
        for first, second in zip(sorted_rows, sorted_rows[1:], strict=False):
            flags = pair_flags(first, second)
            available = []
            if not flags:
                old = first.reported | first.derived
                new = second.reported | second.derived
                available = [
                    key
                    for key in metric_ids
                    if old[key].value is not None and new[key].value is not None
                ]
                available_for_comparison.update(available)
            pairs.append(
                {
                    "ccn": provider,
                    "earlier": first.observation_id,
                    "later": second.observation_id,
                    "structural_candidate": not flags,
                    "flags": sorted(flags),
                    "available_inds": available,
                }
            )
            reasons.update(flags)
    return {
        "providers_by_number_of_cohorts": dict(coverage),
        "ordered_pair_denominator": len(pairs),
        "structural_comparison_candidate_pairs": sum(
            item["structural_candidate"] for item in pairs
        ),
        "flags": dict(reasons),
        "both_values_available_among_structural_candidates": dict(
            available_for_comparison
        ),
        "interpretation": "Structural screening only. Observations retain nominal values and require reporting-entity review.",
    }, pairs
