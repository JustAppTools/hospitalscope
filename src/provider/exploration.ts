import { CARE, sourceNames } from "./dataset";
import type {
  Directory,
  Evidence,
  FieldName,
  Observation,
  SourceId,
} from "./dataset";

export const valueStates: Record<Evidence["state"], string> = {
  known: "Reported",
  missing: "Missing",
  unknown: "Unknown",
  not_applicable: "Not applicable",
  conflicting: "Conflicting",
  unverified: "Unverified",
};

const reportLabels: Record<string, string> = {
  active_provider_code: "Active CMS code",
  terminated_provider_code: "Terminated CMS code",
  general_acute_short_term: "General acute / short-term",
  critical_access: "Critical access",
  childrens: "Children’s",
  childrens_psychiatric: "Children’s psychiatric",
  rural_emergency: "Rural emergency hospital",
  medicare_only: "Medicare only",
  medicaid_only: "Medicaid only",
  medicare_and_medicaid: "Medicare and Medicaid",
};

export function reportedLabel(value: string) {
  return (
    reportLabels[value] ??
    (value.includes("_")
      ? value.charAt(0).toUpperCase() + value.slice(1).replaceAll("_", " ")
      : value)
  );
}

export function evidenceLabel(field: Evidence, titleCase = false): string {
  const { state, value } = field;
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (value !== null)
    return `${titleCase ? reportedLabel(value) : value}${state === "unverified" ? " (unverified)" : ""}`;
  return valueStates[state];
}

export type History = "recent" | "all" | "terminated" | "review";
export type SortKey = "name" | "ccn" | "city" | "classification" | "date";
type Direction = "asc" | "desc";
export type DirectoryFilters = {
  search: string;
  history: History;
  source: "" | SourceId;
  classification: string;
  ownership: string;
  status: string;
  emergency: string;
};
export const defaultFilters: DirectoryFilters = {
  search: "",
  history: "recent",
  source: "",
  classification: "",
  ownership: "",
  status: "",
  emergency: "",
};

function searchText(text: string) {
  return text
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toUpperCase()
    .replace(/[’']/g, "")
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();
}

export function historyGroup(
  observation: Observation,
): "recent" | "terminated" | "review" {
  if (
    observation.source === CARE ||
    observation.certification_status.value === "active_provider_code"
  )
    return "recent";
  return observation.certification_status.value === "terminated_provider_code"
    ? "terminated"
    : "review";
}

type Facet = "classification" | "ownership";
export function facetKey(row: Observation, field: Facet) {
  const value = row[field];
  return `${row.source}|${value.state}|${value.value ?? ""}`;
}

export function facetLabel(row: Observation, field: Facet) {
  return `${evidenceLabel(row[field], true)} · ${sourceNames[row.source]}`;
}

export function statusKey(row: Observation) {
  return row.certification_status.value ?? row.certification_status.state;
}

export function emergencyKey(row: Observation) {
  const field = row.reported_emergency_services;
  return field.value === null ? field.state : field.value ? "yes" : "no";
}

const sortText = new Intl.Collator("en-US", {
  sensitivity: "base",
  numeric: true,
});

export function directoryFacets(observations: Observation[], field: Facet) {
  const options = new Map(
    observations.map((row) => [facetKey(row, field), facetLabel(row, field)]),
  );
  return [...options].sort((a, b) => sortText.compare(a[1], b[1]));
}

export function filterObservations(
  index: { row: Observation; query: string }[],
  filters: DirectoryFilters,
) {
  const tokens = searchText(filters.search).split(" ").filter(Boolean);
  return index
    .filter(
      ({ row, query }) =>
        (filters.history === "all" || filters.history === historyGroup(row)) &&
        (!filters.source || filters.source === row.source) &&
        (!filters.classification ||
          filters.classification === facetKey(row, "classification")) &&
        (!filters.ownership ||
          filters.ownership === facetKey(row, "ownership")) &&
        (!filters.status || filters.status === statusKey(row)) &&
        (!filters.emergency || filters.emergency === emergencyKey(row)) &&
        tokens.every((token) => query.includes(token)),
    )
    .map(({ row }) => row);
}

export function indexObservations(rows: Observation[]) {
  return rows.map((row) => ({
    row,
    query: searchText(
      [row.name, row.provider_id, row.city.value, row.postal_code.value]
        .filter(Boolean)
        .join(" "),
    ),
  }));
}

export function sortObservations(
  rows: Observation[],
  key: SortKey,
  direction: Direction,
  sources: Directory["sources"],
) {
  const value = (row: Observation) => {
    switch (key) {
      case "name":
        return row.name;
      case "ccn":
        return row.provider_id;
      case "city":
        return row.city.value;
      case "classification":
        return row.classification.value;
      case "date":
        return sources[row.source].as_of;
    }
  };
  return [...rows].sort((left, right) => {
    const a = value(left);
    const b = value(right);
    if (a === null && b !== null) return 1;
    if (b === null && a !== null) return -1;
    return (
      (direction === "asc" ? 1 : -1) * sortText.compare(a ?? "", b ?? "") ||
      sortText.compare(left.id, right.id)
    );
  });
}

export function pageOf(rows: Observation[], requested: number, size: number) {
  const pages = Math.max(1, Math.ceil(rows.length / size));
  const page = Math.min(Math.max(requested, 1), pages);
  const start = (page - 1) * size;
  return {
    page,
    pages,
    start,
    end: Math.min(start + size, rows.length),
    rows: rows.slice(start, start + size),
  };
}

export function tally<T>(items: T[], key: (item: T) => string) {
  const counts = new Map<string, number>();
  for (const item of items) {
    const label = key(item);
    counts.set(label, (counts.get(label) ?? 0) + 1);
  }
  return [...counts].sort(
    (a, b) => b[1] - a[1] || sortText.compare(a[0], b[0]),
  );
}

export function summarizeDirectory(rows: Observation[]) {
  const sources = new Map<string, Set<SourceId>>();
  for (const row of rows) {
    const existing = sources.get(row.provider_id) ?? new Set<SourceId>();
    existing.add(row.source);
    sources.set(row.provider_id, existing);
  }
  return {
    unique: sources.size,
    overlap: [...sources.values()].filter((ids) => ids.size === 2).length,
  };
}

export const fieldLabels: Record<FieldName, string> = {
  provider_id: "CMS Certification Number (CCN)",
  name: "Reported provider name",
  street: "Reported street",
  city: "Reported city",
  state: "State",
  postal_code: "Postal code",
  county: "County / county code",
  classification: "Facility classification",
  ownership: "Ownership",
  program_participation: "Program participation",
  certification_status: "CMS program status",
  initial_certification_survey_date: "Initial certification survey date",
  status_effective_date: "Program termination date",
  reported_emergency_services: "Reported emergency services",
  reporting_period: "Source reporting period",
};

export function observationField(
  row: Observation,
  field: Exclude<FieldName, "reporting_period">,
): Evidence {
  if (field === "state")
    return { state: "known", value: row.reportedState ?? "TX" };
  if (field === "name" || field === "provider_id")
    return { state: "known", value: row[field] };
  return row[field];
}

export function qualityFlags(row: Observation) {
  const flags: string[] = [];
  if (
    [row.street, row.city, row.postal_code].some(
      (part) => part.state !== "known",
    )
  )
    flags.push("Reported address needs review");
  if (row.classification.state !== "known")
    flags.push("Facility classification is unresolved");
  if (historyGroup(row) === "review")
    flags.push("CMS program status needs review");
  if (
    historyGroup(row) === "terminated" &&
    row.status_effective_date.state !== "known"
  )
    flags.push("Termination date unavailable or unverified");
  if (row.source === CARE && row.reported_emergency_services.state !== "known")
    flags.push("Emergency reporting is incomplete");
  return flags;
}

export type Comparison =
  | "Agrees"
  | "Different reported values"
  | "Incomplete evidence"
  | "Source definitions differ"
  | "Separate release dates";
const categorical = new Set<FieldName>([
  "county",
  "classification",
  "ownership",
]);

export function compareFields(
  left: Observation,
  right: Observation,
  field: FieldName,
): Comparison {
  if (field === "reporting_period") return "Separate release dates";
  const a = observationField(left, field);
  const b = observationField(right, field);
  if (a.state !== "known" || b.state !== "known") return "Incomplete evidence";
  if (left.source !== right.source && categorical.has(field))
    return "Source definitions differ";
  const normalize = (value: string | boolean | null) =>
    typeof value === "string"
      ? field === "postal_code"
        ? value.slice(0, 5)
        : value.trim().replace(/\s+/g, " ").toUpperCase()
      : value;
  return normalize(a.value) === normalize(b.value)
    ? "Agrees"
    : "Different reported values";
}
