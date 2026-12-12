import type { Indicator, Measurement, Report, Scalar } from "./dataset";

export const periodLabels = {
  annual_length: "Annual length",
  short: "Short period",
  extended: "Extended period",
};
export const facilityLabels: Record<string, string> = {
  STH: "Short-term hospital",
  CAH: "Critical access hospital",
  RH: "Rehabilitation hospital",
  PH: "Psychiatric hospital",
  LTCH: "Long-term care hospital",
  CH: "Children’s hospital",
};
export const controlLabels: Record<string, string> = {
  "1": "Voluntary nonprofit · church",
  "2": "Voluntary nonprofit · other",
  "3": "Proprietary · individual",
  "4": "Proprietary · corporation",
  "5": "Proprietary · partnership",
  "6": "Proprietary · other",
  "7": "Federal",
  "8": "Government · city-county",
  "9": "Government · county",
  "10": "Government · state",
  "11": "Government · hospital district",
  "12": "Government · city",
  "13": "Government · other",
};
export const ruralLabels: Record<string, string> = {
  R: "Rural",
  U: "Urban",
  NA: "Unspecified",
};
export const scopeLabels: Record<string, string> = {
  G3_statement: "Financial statement",
  G_balance_sheet: "Balance sheet",
  S10_uncompensated: "Uncompensated care",
  worksheet_cost: "Cost worksheets",
  payment: "Payer-specific measures",
  wage_index: "Wage index",
  hospital_line14: "Hospital · S3 line 14",
  adults_peds_line1: "Adult and pediatric hospital · S3 line 1",
  hospital_and_subproviders: "Hospital and subproviders · S3 line 27",
};
export const unitLabels: Record<Indicator["unit"], string> = {
  nominal_USD: "Nominal USD",
  beds: "Beds",
  days: "Days",
  discharges: "Discharges",
  FTE: "FTE",
  percent: "Percent",
  ratio: "Ratio",
  days_per_discharge: "Days per discharge",
};
export const stateLabels: Record<Measurement["state"], string> = {
  reported: "CMS reported",
  derived: "Derived",
  missing: "Missing",
  invalid: "Invalid inputs",
  unknown: "Unknown",
  not_applicable: "Not applicable",
  conflicting: "Conflicting",
  unverified: "Unverified",
};
const labels: Record<string, string> = {
  patient_service_margin: "Patient-service margin",
  report_total_margin: "Report-total margin",
  current_ratio: "Current ratio",
  liabilities_to_assets: "Liabilities-to-assets ratio",
  patient_revenue_deductions_pct: "Patient revenue deductions",
  historical_occupancy_proxy: "Historical bed occupancy proxy",
  adults_peds_occupancy_proxy: "Adult and pediatric occupancy proxy",
  inpatient_days_per_discharge: "Inpatient days per discharge",
};
export function indicatorLabel(item: Indicator) {
  if ("column" in item) return item.column;
  return labels[item.id] ?? item.id;
}
export function categoryLabel(labels: Record<string, string>, code: string) {
  return (Object.hasOwn(labels, code) ? labels[code] : code) || "Unspecified";
}
export function flagLabel(flag: string) {
  const labels: Record<string, string> = {
    "check_disagreement:balance_sheet_balances": "Balance sheet discrepancy",
    "check_disagreement:inpatient_days_exceeds_bed_days":
      "Hospital inpatient days exceed available bed days",
    "check_disagreement:adults_peds_inpatient_days_exceeds_adults_peds_bed_days":
      "Adult and pediatric inpatient days exceed available bed days",
    fiscal_end_year_differs_from_cohort:
      "Fiscal end year differs from CMS cohort",
    cohort_outside_reported_calendar_years:
      "CMS cohort falls outside both fiscal calendar years",
    fiscal_short: "Fiscal period shorter than 365 days",
    fiscal_extended: "Fiscal period longer than 366 days",
    multiple_reports_in_cohort: "Multiple reports for this CCN and cohort",
    patient_service_margin_absolute_above_100_pct:
      "Absolute patient-service margin above 100%",
    report_total_margin_absolute_above_100_pct:
      "Absolute report-total margin above 100%",
    historical_occupancy_proxy_above_100_pct:
      "Historical occupancy proxy above 100%",
    adults_peds_occupancy_proxy_above_100_pct:
      "Adult and pediatric occupancy proxy above 100%",
  };
  if (Object.hasOwn(labels, flag)) return labels[flag]!;
  if (flag.startsWith("check_disagreement:"))
    return `Review discrepancy · ${flag.split(":")[1]!.replaceAll("_", " ")}`;
  return flag
    .replaceAll("_", " ")
    .replace(/^./, (first) => first.toUpperCase());
}
export function measurementReason(reason: string | null) {
  if (!reason) return "";
  const labels: Record<string, string> = {
    nonpositive_denominator: "The denominator is zero or negative.",
    blank_PUF_cell: "The CMS source cell is blank.",
    input_missing: "A required source value is missing.",
    negative_numerator: "This measure requires a nonnegative numerator.",
    incompatible_scope:
      "The source measurements cover different reporting scopes.",
  };
  return labels[reason] ?? flagLabel(reason);
}

export function formatValue(
  value: Scalar | null,
  unit: Indicator["unit"],
): string {
  if (value === null) return "Unavailable";
  const text = String(value);
  const negative = text.startsWith("-");
  const [whole, decimals] = text.replace(/^-/, "").split(".");
  return [
    negative ? "−" : "",
    unit === "nominal_USD" ? "$" : "",
    whole!.replace(/\B(?=(\d{3})+(?!\d))/g, ","),
    decimals ? `.${decimals}` : "",
    unit === "percent" ? "%" : "",
  ].join("");
}

function scaled(value: Scalar) {
  const text = String(value);
  const [whole, fraction = ""] = text.replace(/^-/, "").split(".");
  return (
    BigInt(`${whole}${fraction.padEnd(12, "0")}`) *
    (text.startsWith("-") ? -1n : 1n)
  );
}

export function quantiles(values: Scalar[]) {
  const sorted = values
    .map((value) => ({ value, order: scaled(value) }))
    .sort((a, b) => (a.order < b.order ? -1 : a.order > b.order ? 1 : 0));
  return [10, 50, 90].map(
    (p) => sorted[Math.ceil((p * sorted.length) / 100) - 1]?.value ?? null,
  );
}

export function comparisonCautions(reports: Report[]) {
  const cautions: string[] = [];
  if (reports.some((report) => report.period !== "annual_length"))
    cautions.push(
      "At least one fiscal period is shorter or longer than an annual-length report.",
    );
  if (new Set(reports.map((report) => report.cohort)).size > 1)
    cautions.push(
      "The selected reports come from multiple CMS cohorts. Dollar amounts are nominal.",
    );
  if (new Set(reports.map(({ start, end }) => `${start}/${end}`)).size > 1)
    cautions.push(
      "Actual fiscal dates differ. Review the reporting windows and durations for each observation.",
    );
  if (new Set(reports.map((report) => report.classification)).size > 1)
    cautions.push("Reported facility classifications differ.");
  if (new Set(reports.map((report) => report.control)).size > 1)
    cautions.push("Reported control categories differ.");
  if (reports.some((report) => report.history.length > 0))
    cautions.push(
      "At least one report has structural comparability flags in its provider history.",
    );
  return cautions;
}
