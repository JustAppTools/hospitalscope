"""Report identity, fiscal periods, and structural comparability."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, localcontext
from typing import Literal

from ..records import ccn
from ..sources import Source
from .indicators import FORMULAS, INDICATORS, Measurement, derive, measure

IDENTITY_COLUMNS = {
    "report_number": "rpt_rec_num",
    "ccn": "Provider CCN",
    "name": "Hospital Name",
    "street": "Street Address",
    "city": "City",
    "state": "State Code",
    "zip": "Zip Code",
    "county": "County",
    "cbsa": "Medicare CBSA Number",
    "rural_urban": "Rural Versus Urban",
    "ccn_facility_type": "CCN Facility Type",
    "provider_type": "Provider Type",
    "control": "Type of Control",
    "period_start": "Fiscal Year Begin Date",
    "period_end": "Fiscal Year End Date",
}
PeriodClass = Literal["annual_length", "short", "extended", "missing", "invalid"]


def parse_date(raw: str) -> date | None:
    token = raw.strip()
    if not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", token):
        return None
    try:
        return datetime.strptime(token, "%m/%d/%Y").date()
    except ValueError:
        return None


@dataclass(frozen=True, slots=True)
class FiscalPeriod:
    start: date | None
    end: date | None
    days: int | None
    classification: PeriodClass
    start_state: str
    end_state: str


def fiscal_period(begin: str, finish: str) -> FiscalPeriod:
    start, end = parse_date(begin), parse_date(finish)
    start_state = "reported" if start else "invalid" if begin.strip() else "missing"
    end_state = "reported" if end else "invalid" if finish.strip() else "missing"
    if "invalid" in (start_state, end_state) or (start and end and start > end):
        return FiscalPeriod(start, end, None, "invalid", start_state, end_state)
    if start is None or end is None:
        return FiscalPeriod(start, end, None, "missing", start_state, end_state)
    days = (end - start).days + 1
    classification = (
        "short" if days < 365 else "extended" if days > 366 else "annual_length"
    )
    return FiscalPeriod(start, end, days, classification, start_state, end_state)


def valid_report_number(raw: str) -> str | None:
    token = raw.strip()
    return token if re.fullmatch(r"[0-9]{1,18}", token) and token.strip("0") else None


@dataclass(slots=True)
class Report:
    observation_id: str
    cohort: int
    edition: str
    digest: str
    ordinal: int
    provider_ccn: str | None
    report_number: str | None
    fiscal: FiscalPeriod
    identity: dict[str, str]
    reported: dict[str, Measurement]
    derived: dict[str, Measurement]
    flags: set[str] = field(default_factory=set)


def normalize(row: dict[str, str], year: int, source: Source, ordinal: int) -> Report:
    identity = {key: row[column] for key, column in IDENTITY_COLUMNS.items()}
    provider = ccn(identity["ccn"])
    provider_id = provider["value"] if provider["state"] == "known" else None
    number = valid_report_number(identity["report_number"])
    period = fiscal_period(identity["period_start"], identity["period_end"])
    flags = (
        {f"fiscal_{period.classification}"}
        if period.classification != "annual_length"
        else set()
    )
    if period.start and period.end and not period.start.year <= year <= period.end.year:
        flags.add("cohort_outside_reported_calendar_years")
    if period.end and period.end.year != year:
        flags.add("fiscal_end_year_differs_from_cohort")
    if not provider_id:
        flags.add("missing_ccn" if not identity["ccn"].strip() else "unverified_ccn")
    if not number:
        flags.add(
            "missing_report_number"
            if not identity["report_number"].strip()
            else "invalid_report_number"
        )
    reported = {item.id: measure(row[item.column], item.unit) for item in INDICATORS}
    derived = {
        formula.id: derive(formula, reported, period.days is not None)
        for formula in FORMULAS
    }
    return Report(
        f"cms-cost-report:{source.release}:{number or 'unavailable'}:{ordinal}",
        year,
        source.release,
        source.data.sha256,
        ordinal,
        provider_id,
        number,
        period,
        identity,
        reported,
        derived,
        flags,
    )


def periods_by_identity(
    reports: list[Report], national_ids: Counter
) -> dict[str, list[Report]]:
    histories = defaultdict(list)
    for report in reports:
        if report.report_number and national_ids[report.report_number] > 1:
            report.flags.add("repeated_source_report_number")
        if report.provider_ccn:
            histories[report.provider_ccn].append(report)
    for records in histories.values():
        intervals = sorted(
            (r for r in records if r.fiscal.days is not None),
            key=lambda r: (r.fiscal.start, r.fiscal.end, r.observation_id),
        )
        for index, left in enumerate(intervals):
            for right in intervals[index + 1 :]:
                if right.fiscal.start > left.fiscal.end:
                    break
                identical = (
                    left.fiscal.start == right.fiscal.start
                    and left.fiscal.end == right.fiscal.end
                )
                flag = (
                    "same_fiscal_period" if identical else "overlapping_fiscal_period"
                )
                left.flags.add(flag)
                right.flags.add(flag)
    return dict(sorted(histories.items()))


IDENTITY_COMPARISONS = (
    "state",
    "control",
    "provider_type",
    "ccn_facility_type",
    "rural_urban",
    "street",
    "name",
)
CONFLICTS = {
    "repeated_source_report_number",
    "same_fiscal_period",
    "overlapping_fiscal_period",
}
COHORT_CONFLICT = "cohort_outside_reported_calendar_years"
UNKNOWN_TEXT = {"", "NA", "N/A", "UNKNOWN", "NOT AVAILABLE", "NOT APPLICABLE"}


def pair_flags(first: Report, second: Report) -> set[str]:
    flags = set()
    if first.provider_ccn is None or first.provider_ccn != second.provider_ccn:
        flags.add("different_or_unknown_ccn")
    if (
        first.fiscal.classification != "annual_length"
        or second.fiscal.classification != "annual_length"
    ):
        flags.add("nonannual_or_invalid_period")
    if first.flags & CONFLICTS or second.flags & CONFLICTS:
        flags.add("competing_reports")
    if COHORT_CONFLICT in first.flags or COHORT_CONFLICT in second.flags:
        flags.add(COHORT_CONFLICT)
    if first.fiscal.end and second.fiscal.start:
        gap = (second.fiscal.start - first.fiscal.end).days
        if gap != 1:
            flags.add("gap_between_periods" if gap > 1 else "overlap_between_periods")
    if (
        first.fiscal.start
        and second.fiscal.start
        and (first.fiscal.start.month, first.fiscal.start.day)
        != (second.fiscal.start.month, second.fiscal.start.day)
    ):
        flags.add("fiscal_cycle_changed")
    for key in IDENTITY_COMPARISONS:
        a, b = (" ".join(row.identity[key].upper().split()) for row in (first, second))
        if a in UNKNOWN_TEXT or b in UNKNOWN_TEXT:
            flags.add(key + "_unknown")
        elif a != b:
            flags.add(key + "_changed")
    return flags


# Each equation is defined by its PUF worksheet and uses reported values only.
ACCOUNTING = {
    "gross_revenue_components": (
        "gross_patient_revenue",
        ("inpatient_revenue", "outpatient_revenue"),
        (),
    ),
    "net_patient_revenue": (
        "net_patient_revenue",
        ("gross_patient_revenue",),
        ("revenue_deductions",),
    ),
    "patient_service_income": (
        "patient_service_income",
        ("net_patient_revenue",),
        ("operating_expense",),
    ),
    "total_income_subtotal": (
        "total_income_subtotal",
        ("patient_service_income", "other_income"),
        (),
    ),
    "net_income": ("net_income", ("total_income_subtotal",), ("other_expense",)),
    "reported_assets_components": (
        "assets",
        ("current_assets", "fixed_assets", "other_assets"),
        (),
    ),
    "reported_liabilities_components": (
        "liabilities",
        ("current_liabilities", "long_term_liabilities"),
        (),
    ),
    "reported_liabilities_and_funds_components": (
        "liabilities_and_fund_balances",
        ("liabilities", "fund_balances"),
        (),
    ),
    "balance_sheet_balances": ("assets", ("liabilities_and_fund_balances",), ()),
}
ACCOUNTING_TOLERANCE = Decimal("2")


def checks(report: Report) -> dict[str, str]:
    def number(key: str) -> Decimal | None:
        item = report.reported[key]
        return Decimal(item.value) if item.state == "reported" else None

    result = {}
    with localcontext() as context:
        context.prec = 60
        for key, (total, positive, negative) in ACCOUNTING.items():
            value = number(total)
            addends = [number(item) for item in positive]
            deductions = [number(item) for item in negative]
            comparable = value is not None and None not in (*addends, *deductions)
            result[key] = (
                (
                    "within_tolerance"
                    if abs(value - (sum(addends) - sum(deductions)))
                    <= ACCOUNTING_TOLERANCE
                    else "disagreement"
                )
                if comparable
                else "insufficient"
            )
    for left, right in (
        ("inpatient_days", "bed_days"),
        ("adults_peds_inpatient_days", "adults_peds_bed_days"),
        ("medicare_discharges", "discharges"),
        ("medicaid_discharges", "discharges"),
    ):
        numerator, denominator = number(left), number(right)
        result[f"{left}_exceeds_{right}"] = (
            "insufficient"
            if numerator is None or denominator is None
            else "disagreement"
            if numerator > denominator
            else "within_tolerance"
        )
    return result
