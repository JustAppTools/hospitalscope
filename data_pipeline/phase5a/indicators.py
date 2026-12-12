"""Versioned CMS indicator definitions, units and exact derivations."""

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Literal

CATALOG_VERSION = "1.0.0"
Scope = Literal[
    "G3_statement",
    "G_balance_sheet",
    "hospital_line14",
    "adults_peds_line1",
    "hospital_and_subproviders",
    "S10_uncompensated",
    "worksheet_cost",
    "payment",
    "wage_index",
]
Unit = Literal[
    "nominal_USD",
    "beds",
    "days",
    "discharges",
    "FTE",
    "percent",
    "ratio",
    "days_per_discharge",
]
State = Literal[
    "reported",
    "derived",
    "missing",
    "invalid",
    "unknown",
    "not_applicable",
    "conflicting",
    "unverified",
]
NUMERIC = re.compile(r"[+-]?[0-9]{1,18}(?:\.[0-9]{1,12})?", re.ASCII)


@dataclass(frozen=True, slots=True)
class Indicator:
    id: str
    column: str
    worksheet: str
    unit: Unit
    scope: Scope


INDICATORS = (
    Indicator(
        "inpatient_revenue",
        "Inpatient Revenue",
        "G2 I 28/1",
        "nominal_USD",
        "G3_statement",
    ),
    Indicator(
        "outpatient_revenue",
        "Outpatient Revenue",
        "G2 I 28/2",
        "nominal_USD",
        "G3_statement",
    ),
    Indicator(
        "gross_patient_revenue",
        "Total Patient Revenue",
        "G3 1/1",
        "nominal_USD",
        "G3_statement",
    ),
    Indicator(
        "revenue_deductions",
        "Less Contractual Allowance and Discounts on Patients' Accounts",
        "G3 2/1",
        "nominal_USD",
        "G3_statement",
    ),
    Indicator(
        "net_patient_revenue",
        "Net Patient Revenue",
        "G3 3/1",
        "nominal_USD",
        "G3_statement",
    ),
    Indicator(
        "operating_expense",
        "Less Total Operating Expense",
        "G3 4/1",
        "nominal_USD",
        "G3_statement",
    ),
    Indicator(
        "patient_service_income",
        "Net Income from Service to Patients",
        "G3 5/1",
        "nominal_USD",
        "G3_statement",
    ),
    Indicator(
        "other_income", "Total Other Income", "G3 25/1", "nominal_USD", "G3_statement"
    ),
    Indicator(
        "total_income_subtotal",
        "Total Income",
        "G3 26/1",
        "nominal_USD",
        "G3_statement",
    ),
    Indicator(
        "other_expense",
        "Total Other Expenses",
        "G3 28/1",
        "nominal_USD",
        "G3_statement",
    ),
    Indicator("net_income", "Net Income", "G3 29/1", "nominal_USD", "G3_statement"),
    Indicator(
        "salary_expense",
        "Total Salaries From Worksheet A",
        "A 200/1",
        "nominal_USD",
        "worksheet_cost",
    ),
    Indicator(
        "depreciation",
        "Depreciation Cost",
        "A7 III 3/9",
        "nominal_USD",
        "worksheet_cost",
    ),
    Indicator(
        "total_cost", "Total Costs", "C I 202/3", "nominal_USD", "worksheet_cost"
    ),
    Indicator(
        "total_gross_charges",
        "Combined Outpatient + Inpatient Total Charges",
        "C I 202/8",
        "nominal_USD",
        "worksheet_cost",
    ),
    Indicator(
        "cash_on_hand_and_in_banks",
        "Cash on Hand and in Banks",
        "G 1/1–4",
        "nominal_USD",
        "G_balance_sheet",
    ),
    Indicator(
        "accounts_receivable",
        "Accounts Receivable",
        "G 4/1–4",
        "nominal_USD",
        "G_balance_sheet",
    ),
    Indicator(
        "current_assets",
        "Total Current Assets",
        "G 11/1–4",
        "nominal_USD",
        "G_balance_sheet",
    ),
    Indicator(
        "fixed_assets",
        "Total Fixed Assets",
        "G 30/1–4",
        "nominal_USD",
        "G_balance_sheet",
    ),
    Indicator(
        "other_assets",
        "Total Other Assets",
        "G 35/1–4",
        "nominal_USD",
        "G_balance_sheet",
    ),
    Indicator("assets", "Total Assets", "G 36/1–4", "nominal_USD", "G_balance_sheet"),
    Indicator(
        "current_liabilities",
        "Total Current Liabilities",
        "G 45/1–4",
        "nominal_USD",
        "G_balance_sheet",
    ),
    Indicator(
        "long_term_liabilities",
        "Total Long Term Liabilities",
        "G 50/1–4",
        "nominal_USD",
        "G_balance_sheet",
    ),
    Indicator(
        "liabilities", "Total Liabilities", "G 51/1–4", "nominal_USD", "G_balance_sheet"
    ),
    Indicator(
        "fund_balances",
        "Total Fund Balances",
        "G 59/1–4",
        "nominal_USD",
        "G_balance_sheet",
    ),
    Indicator(
        "liabilities_and_fund_balances",
        "Total Liabilities and Fund Balances",
        "G 60/1–4",
        "nominal_USD",
        "G_balance_sheet",
    ),
    Indicator(
        "charity_care_cost",
        "Cost of Charity Care",
        "S10 23/3",
        "nominal_USD",
        "S10_uncompensated",
    ),
    Indicator(
        "bad_debt_expense",
        "Total Bad Debt Expense",
        "S10 26/1",
        "nominal_USD",
        "S10_uncompensated",
    ),
    Indicator(
        "non_medicare_uncompensated_cost",
        "Cost of Uncompensated Care",
        "S10 30/1",
        "nominal_USD",
        "S10_uncompensated",
    ),
    Indicator(
        "unreimbursed_uncompensated_cost",
        "Total Unreimbursed and Uncompensated Care",
        "S10 31/1",
        "nominal_USD",
        "S10_uncompensated",
    ),
    Indicator(
        "medicaid_net_revenue",
        "Net Revenue from Medicaid",
        "S10 2/1",
        "nominal_USD",
        "payment",
    ),
    Indicator(
        "medicaid_charges", "Medicaid Charges", "S10 6/1", "nominal_USD", "payment"
    ),
    Indicator(
        "chip_net_revenue",
        "Net Revenue from Stand-Alone CHIP",
        "S10 9/1",
        "nominal_USD",
        "payment",
    ),
    Indicator(
        "medicare_drg_payments",
        "DRG Amounts Other Than Outlier Payments",
        "E A 1/1",
        "nominal_USD",
        "payment",
    ),
    Indicator(
        "medicare_dsh_adjustment",
        "Disproportionate Share Adjustment",
        "E A 34/1",
        "nominal_USD",
        "payment",
    ),
    Indicator(
        "medicare_ime_payment",
        "Total IME Payment",
        "E A 29/1",
        "nominal_USD",
        "payment",
    ),
    Indicator(
        "reported_beds", "Number of Beds", "S3 I 14/2", "beds", "hospital_line14"
    ),
    Indicator(
        "reported_beds_including_subproviders",
        "Number of Beds + Total for all Subproviders",
        "S3 I 27/2",
        "beds",
        "hospital_and_subproviders",
    ),
    Indicator(
        "bed_days", "Total Bed Days Available", "S3 I 14/3", "days", "hospital_line14"
    ),
    Indicator(
        "inpatient_days",
        "Total Days (V + XVIII + XIX + Unknown)",
        "S3 I 14/8",
        "days",
        "hospital_line14",
    ),
    Indicator(
        "medicare_inpatient_days",
        "Total Days Title XVIII",
        "S3 I 14/6",
        "days",
        "hospital_line14",
    ),
    Indicator(
        "medicaid_inpatient_days",
        "Total Days Title XIX",
        "S3 I 14/7",
        "days",
        "hospital_line14",
    ),
    Indicator(
        "discharges",
        "Total Discharges (V + XVIII + XIX + Unknown)",
        "S3 I 14/15",
        "discharges",
        "hospital_line14",
    ),
    Indicator(
        "medicare_discharges",
        "Total Discharges Title XVIII",
        "S3 I 14/13",
        "discharges",
        "hospital_line14",
    ),
    Indicator(
        "medicaid_discharges",
        "Total Discharges Title XIX",
        "S3 I 14/14",
        "discharges",
        "hospital_line14",
    ),
    Indicator(
        "adults_peds_beds",
        "Hospital Number of Beds For Adults & Peds",
        "S3 I 1/2",
        "beds",
        "adults_peds_line1",
    ),
    Indicator(
        "adults_peds_bed_days",
        "Hospital Total Bed Days Available For Adults & Peds",
        "S3 I 1/3",
        "days",
        "adults_peds_line1",
    ),
    Indicator(
        "adults_peds_inpatient_days",
        "Hospital Total Days (V + XVIII + XIX + Unknown) For Adults & Peds",
        "S3 I 1/8",
        "days",
        "adults_peds_line1",
    ),
    Indicator(
        "adults_peds_discharges",
        "Hospital Total Discharges (V + XVIII + XIX + Unknown) For Adults & Peds",
        "S3 I 1/15",
        "discharges",
        "adults_peds_line1",
    ),
    Indicator(
        "payroll_fte",
        "FTE - Employees on Payroll",
        "S3 I 14/10",
        "FTE",
        "hospital_line14",
    ),
    Indicator(
        "approved_intern_resident_fte",
        "Number of Interns and Residents (FTE)",
        "S3 I 27/9",
        "FTE",
        "hospital_and_subproviders",
    ),
    Indicator(
        "direct_care_contract_labor",
        "Contract Labor: Direct Patient Care",
        "S3 II 11/4",
        "nominal_USD",
        "wage_index",
    ),
)
BY_ID = {item.id: item for item in INDICATORS}


@dataclass(frozen=True, slots=True)
class Measurement:
    state: State
    # Money and fractions use decimal text. Count measurements use integer JSON values.
    value: str | int | None = None
    raw: str | None = None
    reason: str | None = None


def measure(raw: str, unit: Unit) -> Measurement:
    if not isinstance(raw, str):
        return Measurement("invalid", reason="expected_source_text")
    token = raw.strip()
    if not token:
        return Measurement("missing", raw=raw, reason="blank_PUF_cell")
    if token.upper() in {"N/A", "NA", "NOT APPLICABLE"}:
        return Measurement("not_applicable", raw=raw, reason="explicit_source_token")
    if token.upper() in {"UNKNOWN", "UNK"}:
        return Measurement("unknown", raw=raw, reason="explicit_source_token")
    if not NUMERIC.fullmatch(token):
        return Measurement("invalid", raw=raw, reason="not_a_supported_finite_decimal")
    number = Decimal(token)
    if unit in {"beds", "days", "discharges"}:
        if number < 0 or number != number.to_integral_value():
            return Measurement(
                "invalid", raw=raw, reason="invalid_nonnegative_integer_count"
            )
        return Measurement("reported", int(number), raw)
    if unit == "FTE" and number < 0:
        return Measurement("invalid", raw=raw, reason="negative_FTE")
    return Measurement("reported", format(number, "f"), raw)


@dataclass(frozen=True, slots=True)
class Formula:
    id: str
    numerator: str
    denominator: tuple[str, ...]
    unit: Unit
    scope: Scope
    interpretation: str
    nonnegative_numerator: bool = False


FORMULAS = (
    Formula(
        "patient_service_margin",
        "patient_service_income",
        ("net_patient_revenue",),
        "percent",
        "G3_statement",
        "Worksheet G3 patient-service income per net patient revenue",
    ),
    Formula(
        "report_total_margin",
        "net_income",
        ("net_patient_revenue", "other_income"),
        "percent",
        "G3_statement",
        "Report net income per net patient revenue plus other income. G3 line 26 is an income subtotal.",
    ),
    Formula(
        "current_ratio",
        "current_assets",
        ("current_liabilities",),
        "ratio",
        "G_balance_sheet",
        "Reported current assets per current liabilities",
        True,
    ),
    Formula(
        "liabilities_to_assets",
        "liabilities",
        ("assets",),
        "ratio",
        "G_balance_sheet",
        "Reported total liabilities per total assets",
        True,
    ),
    Formula(
        "patient_revenue_deductions_pct",
        "revenue_deductions",
        ("gross_patient_revenue",),
        "percent",
        "G3_statement",
        "G3 deductions per gross patient revenue. The deductions include more than contractual allowances.",
    ),
    Formula(
        "historical_occupancy_proxy",
        "inpatient_days",
        ("bed_days",),
        "percent",
        "hospital_line14",
        "Same-worksheet inpatient days per reported available bed days over the fiscal period",
        True,
    ),
    Formula(
        "inpatient_days_per_discharge",
        "inpatient_days",
        ("discharges",),
        "days_per_discharge",
        "hospital_line14",
        "Same-scope fiscal-period days per discharge. Admissions can cross fiscal boundaries.",
        True,
    ),
    Formula(
        "adults_peds_occupancy_proxy",
        "adults_peds_inpatient_days",
        ("adults_peds_bed_days",),
        "percent",
        "adults_peds_line1",
        "Adult and pediatric hospital inpatient days per same-scope available bed days",
        True,
    ),
)


def derive(
    formula: Formula, reported: dict[str, Measurement], period_available: bool
) -> Measurement:
    keys = (formula.numerator, *formula.denominator)
    if not all(BY_ID[key].scope == formula.scope for key in keys):
        return Measurement("invalid", reason="incompatible_scope")
    if not period_available:
        return Measurement("unverified", reason="fiscal_period_unavailable")
    values = [reported[key] for key in keys]
    for state in (
        "invalid",
        "conflicting",
        "unverified",
        "unknown",
        "not_applicable",
        "missing",
    ):
        if any(item.state == state for item in values):
            return Measurement(state, reason="input_" + state)
    if any(item.state != "reported" for item in values):
        return Measurement("invalid", reason="unexpected_input_state")
    with localcontext() as context:
        context.prec = 60
        numerator, *denominators = (Decimal(item.value) for item in values)
        denominator = sum(denominators)
        if denominator <= 0:
            return Measurement("invalid", reason="nonpositive_denominator")
        if formula.nonnegative_numerator and numerator < 0:
            return Measurement("invalid", reason="negative_numerator")
        value = numerator / denominator * (100 if formula.unit == "percent" else 1)
        text = format(value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN), "f")
    return Measurement("derived", text)
