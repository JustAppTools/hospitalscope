import { hasMeasure } from "./dataset";
import type { Provider, Report } from "./dataset";

export const defaultFilters = {
  query: "",
  classification: "",
  control: "",
  rurality: "",
  critical: "",
  cohort: "",
  period: "",
  beds: "",
  teaching: "",
  reports: "",
  indicator: "",
  availability: "present",
  quality: "",
};
export type Filters = typeof defaultFilters;
export type Match = { provider: Provider; reports: Report[] };
export type SortKey = "name" | "ccn" | "city" | "reports";

export function bedScale(beds: number | null) {
  if (beds === null) return "unknown";
  if (beds < 50) return "small";
  if (beds < 200) return "medium";
  return "large";
}

function matchesQuality(report: Report, filter: string) {
  switch (filter) {
    case "":
      return true;
    case "any":
      return report.flags.length + report.history.length + report.invalid > 0;
    case "invalid":
      return report.invalid > 0;
    case "missing_financial":
      return (report.available & ((1n << 36n) - 1n)) !== (1n << 36n) - 1n;
    case "missing_operational":
      return ((report.available >> 36n) & 0xffffn) !== 0xffffn;
    case "history":
      return report.history.length > 0;
    default:
      return report.flags.includes(filter);
  }
}

export function filterInventory(
  providers: Provider[],
  filters: Filters,
): Match[] {
  const terms = filters.query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const matches: Match[] = [];
  for (const provider of providers) {
    const reports = provider.reports.filter((report) => {
      const search =
        `${report.name} ${report.ccn} ${report.city}`.toLowerCase();
      return (
        terms.every((word) => search.includes(word)) &&
        (!filters.classification ||
          report.classification === filters.classification) &&
        (!filters.control || report.control === filters.control) &&
        (!filters.rurality || report.rurality === filters.rurality) &&
        (!filters.cohort || Number(filters.cohort) === report.cohort) &&
        (!filters.period || report.period === filters.period) &&
        (!filters.beds || bedScale(report.beds) === filters.beds) &&
        (!filters.critical ||
          (report.classification
            ? String(report.classification === "CAH")
            : "unknown") === filters.critical) &&
        (!filters.teaching || String(report.teaching) === filters.teaching) &&
        (!filters.indicator ||
          hasMeasure(report, Number(filters.indicator)) ===
            (filters.availability === "present")) &&
        matchesQuality(report, filters.quality)
      );
    });
    if (
      !reports.length ||
      (filters.reports === "one" && reports.length !== 1) ||
      (filters.reports === "multiple" && reports.length < 2)
    )
      continue;
    matches.push({ provider, reports });
  }
  return matches;
}

export function distinct(
  reports: Report[],
  field: "name" | "city" | "classification" | "control" | "rurality",
) {
  return [...new Set(reports.map((report) => report[field]))].sort((a, b) =>
    a.localeCompare(b),
  );
}

export function sortInventory(
  matches: Match[],
  key: SortKey,
  descending: boolean,
) {
  const labels =
    key === "name" || key === "city"
      ? new Map(
          matches.map(({ provider, reports }) => [
            provider.ccn,
            distinct(reports, key)[0]!,
          ]),
        )
      : null;
  return [...matches].sort((left, right) => {
    const ccn = left.provider.ccn.localeCompare(right.provider.ccn);
    const order =
      key === "ccn"
        ? ccn
        : key === "reports"
          ? left.reports.length - right.reports.length
          : labels!
              .get(left.provider.ccn)!
              .localeCompare(labels!.get(right.provider.ccn)!);
    return (descending ? -1 : 1) * (order || ccn);
  });
}

export function countBy(
  reports: Report[],
  key: (report: Report) => string | string[],
) {
  const counts = new Map<string, number>();
  for (const report of reports) {
    const value = key(report);
    for (const category of typeof value === "string"
      ? [value]
      : new Set(value)) {
      counts.set(category, (counts.get(category) ?? 0) + 1);
    }
  }
  return [...counts].sort(([left], [right]) => left.localeCompare(right));
}
