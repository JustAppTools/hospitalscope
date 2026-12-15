import type {
  Cell,
  Indicator,
  Observation,
  Pair,
  PopulationManifest,
  Profile,
} from "./dataset";

export const unavailable: Pair = [
  ["unavailable", null, null, null],
  ["unavailable", null, null, null],
];
export const density: Indicator = {
  key: "density",
  label: "Population density",
  unit: "people",
  table: "B01003",
  table_universe: "Total population and TIGER/Line land area",
  denominator_universe: "Land area in square kilometers",
  numerator: ["B01003_001"],
  denominator: [],
  artifact: "acsdt5y2024-b01003.dat",
};

export function getObservation(
  profile: Profile,
  manifest: PopulationManifest,
  definition: Indicator,
): Observation {
  if (definition.key !== "density") {
    const position = manifest.indicators.findIndex(
      (item) => item.key === definition.key,
    );
    return profile[4][position] ?? [unavailable, null, null, null];
  }
  const population = profile[4][0]?.[0];
  const land = profile[2];
  if (!population || !land) return [unavailable, null, null, null];
  const scale = (cell: Cell): Cell =>
    typeof cell === "number" ? (1_000_000 * cell) / land : cell;
  return [[scale(population[0]), scale(population[1])], null, null, null];
}

export function medianBound(pair: Pair): boolean {
  return (
    (typeof pair[0] !== "number" && pair[0][0] === "open_ended_median") ||
    (typeof pair[1] !== "number" && pair[1][0] === "open_ended_median")
  );
}

export function numeric(pair: Pair): number | null {
  return typeof pair[0] === "number" && !medianBound(pair) ? pair[0] : null;
}

export function interval(pair: Pair, unit: string): [number, number] | null {
  const estimate = numeric(pair);
  if (estimate === null || typeof pair[1] !== "number") return null;
  const margin = pair[1];
  return [
    unit === "usd" ? estimate - margin : Math.max(0, estimate - margin),
    unit === "percent" ? Math.min(100, estimate + margin) : estimate + margin,
  ];
}

export function unitOf(indicator: Indicator, percentage = false) {
  if (percentage) return "percent";
  if (indicator.key === "density") return "density";
  return indicator.unit === "2024_usd" ? "usd" : indicator.unit;
}

export function formatMeasure(
  value: number,
  unit: string,
  margin = false,
): string {
  const digits = unit === "percent" || unit === "density" ? 1 : 0;
  const number = new Intl.NumberFormat("en-US", {
    maximumFractionDigits: digits,
  }).format(value);
  if (unit === "percent") return `${number}${margin ? " pp" : "%"}`;
  if (unit === "density") return `${number} / km²`;
  if (unit === "usd") return `$${number}`;
  return number;
}

const unavailableStates = {
  missing: "Missing value",
  missing_table_row: "Missing source row",
  unavailable_geography: "Unavailable at this geographic level",
  incomplete_components: "Incomplete source values",
  invalid_denominator_or_subset: "Unavailable for this denominator",
  unavailable: "Unavailable",
  suppressed: "Suppressed",
  not_applicable_or_unavailable: "Inapplicable or unavailable",
  controlled: "Controlled estimate",
  open_ended_median: "Open-ended median",
};

export function estimateText(pair: Pair, unit: string): string {
  if (medianBound(pair)) {
    const [estimate, margin] = pair;
    if (typeof estimate !== "number" && estimate[2])
      return `Open-ended median (${estimate[2]})`;
    return `Open-ended median${typeof estimate === "number" ? ` (reported bound ${formatMeasure(estimate, unit)})` : ""}${typeof margin !== "number" && margin[2] ? ` ${margin[2]}` : ""}`;
  }
  const [estimate] = pair;
  return typeof estimate === "number"
    ? formatMeasure(estimate, unit)
    : unavailableStates[estimate[0]];
}

export function marginText(pair: Pair, unit: string): string {
  const [, margin] = pair;
  if (typeof margin === "number")
    return `±${formatMeasure(margin, unit, true)}`;
  return `${unavailableStates[margin[0]]}${margin[2] ? ` (${margin[2]})` : ""}`;
}

export const palette = ["#eee5f4", "#cebbdf", "#ad91c4", "#805b9f", "#4e326e"];
export function classIndex(value: number, cuts: number[]) {
  const index = cuts.findIndex((cut) => value <= cut);
  return index === -1 ? cuts.length : index;
}

export function profileName(row: { 1: string }) {
  return row[1].replace(/, (?:Texas|Oklahoma|Louisiana)$/, "");
}

export function searchProfiles(rows: Profile[], search: string) {
  const query = search.trim().toLocaleLowerCase("en-US");
  return rows.filter((row) =>
    `${profileName(row)} ${row[0]}`.toLocaleLowerCase("en-US").includes(query),
  );
}
