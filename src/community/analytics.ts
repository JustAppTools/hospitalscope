import type {
  Cell,
  Pair,
  PopulationManifest,
  Profile,
} from "../population/dataset";
import { interval, numeric, profileName } from "../population/measures";
import type { Configuration } from "./configuration";
import {
  catalog,
  intersects,
  overlap,
  protocol,
  type Definition,
} from "./protocol";

type SourceId = "acs2024" | "pl2020" | "tiger2024";
export type Measure = {
  definition: Definition;
  unit: string;
  source: SourceId;
  supportingSource: SourceId | null;
  period: string;
  vintage: number;
  universe: string;
  value: Pair;
  numerator: Pair | null;
  denominator: Pair | null;
  count: number;
  coverage: number;
  marginCoverage: number;
  method: string;
  exclusion: string | null;
  interval: [number, number] | null;
};

export type AreaResult = {
  label: string;
  ids: string[];
  members: {
    id: string;
    name: string;
    decennialName: string;
    censusRecord: string;
  }[];
  measures: Measure[];
};

export const acsPeriod = "2020–2024 ACS five-year";
const date2020 = "April 1, 2020";
const missing: Cell = ["incomplete_components", null, null, null];
const unavailableMargin: Cell = ["unavailable", null, null, null];

export function getProfiles(ids: string[], profiles: Map<string, Profile>) {
  if (!ids.length || ids.length > protocol.geography.maxMembers || overlap(ids))
    throw new Error(
      "Choose a nonempty area without duplicate or nested geographic identifiers.",
    );
  return ids.map((id) => {
    const profile = profiles.get(id);
    if (!profile || profile[0] !== id)
      throw new Error(
        `Geography ${id} is absent from the approved population release.`,
      );
    return profile;
  });
}

function sumPairs(pairs: Pair[]): Pair {
  const estimates = pairs.map(numeric);
  const margins = pairs.map((pair) => pair[1]);
  return [
    estimates.every((value) => value !== null)
      ? estimates.reduce((sum, value) => sum + value, 0)
      : missing,
    estimates.every((value) => value !== null) &&
    margins.every((value) => typeof value === "number")
      ? Math.hypot(...margins)
      : unavailableMargin,
  ];
}

function share(
  numerator: Pair,
  denominator: Pair,
): { value: Pair; method: string; exclusion: string | null } {
  const n = numeric(numerator);
  const d = numeric(denominator);
  if (n === null || d === null || d <= 0 || n > d)
    return {
      value: [missing, unavailableMargin],
      method: "ratio_of_sums",
      exclusion:
        n === null || d === null
          ? "A numerator or denominator is unavailable for a selected geography."
          : "The combined denominator is zero or the numerator exceeds it.",
    };
  const ratio = n / d;
  const a = numerator[1];
  const b = denominator[1];
  if (typeof a !== "number" || typeof b !== "number")
    return {
      value: [ratio * 100, unavailableMargin],
      method: "ratio_of_sums",
      exclusion: null,
    };
  const radicand = a ** 2 - (ratio * b) ** 2;
  const margin =
    (100 * Math.sqrt(radicand < 0 ? a ** 2 + (ratio * b) ** 2 : radicand)) / d;
  return {
    value: [ratio * 100, margin],
    method:
      radicand < 0
        ? "ratio_of_sums_approximate_ratio_fallback"
        : "ratio_of_sums_approximate_subset",
    exclusion: null,
  };
}

export function measure(
  definition: Definition,
  members: Profile[],
  manifest: PopulationManifest,
): Measure {
  const { kind } = definition;
  const isCensus = kind === "decennial";
  const isLand = kind === "land";
  const isDensity = kind === "density";
  const source = isCensus ? "pl2020" : isLand ? "tiger2024" : "acs2024";
  const unit =
    kind === "proportion"
      ? "percent"
      : kind === "median"
        ? "usd"
        : isDensity
          ? "density"
          : definition.unit;
  const index = manifest.indicators.findIndex(
    (item) => item.key === (isDensity ? "population" : definition.key),
  );
  const observations = members.map((profile) => profile[4][index]);
  const numerators: Pair[] = members.map((profile, i) =>
    isCensus
      ? [
          profile[3][definition.key === "census_population" ? 2 : 3],
          unavailableMargin,
        ]
      : isLand
        ? [profile[2] / 1e6, unavailableMargin]
        : (observations[i]?.[0] ?? [missing, unavailableMargin]),
  );
  const denominators: Pair[] = isDensity
    ? members.map((profile) => [profile[2] / 1e6, unavailableMargin])
    : kind === "proportion"
      ? observations.map(
          (observation) => observation?.[1] ?? [missing, unavailableMargin],
        )
      : [];
  const coverage = numerators.filter((pair, i) => {
    const n = numeric(pair);
    if (n === null) return false;
    if (!denominators.length) return true;
    const d = numeric(denominators[i]!);
    return d !== null && d >= 0 && (isDensity || n <= d);
  }).length;
  const marginCoverage = numerators.filter(
    (pair, i) =>
      numeric(pair) !== null &&
      typeof pair[1] === "number" &&
      (kind !== "proportion" || typeof denominators[i]![1] === "number"),
  ).length;
  const single = members.length === 1;
  const numerator = single
    ? numerators[0]!
    : kind === "median"
      ? null
      : sumPairs(numerators);
  const denominator = denominators.length
    ? single
      ? denominators[0]!
      : sumPairs(denominators)
    : null;
  let value: Pair = numerator ?? [missing, unavailableMargin];
  let method = single
    ? "published"
    : isCensus || isLand
      ? "sum_published_counts_or_land"
      : "sum_with_approximate_moe";
  let exclusion: string | null = null;
  if (kind === "median" && !single) {
    method = "median_not_additive";
    exclusion =
      "A combined median cannot be calculated from individual geographic medians.";
  } else if (kind === "proportion") {
    if (single) {
      value = observations[0]?.[2] ?? [missing, unavailableMargin];
      method = observations[0]?.[3] ?? "unavailable";
    } else {
      ({ value, method, exclusion } = share(numerator!, denominator!));
    }
  } else if (isDensity) {
    method = "population_divided_by_official_land_km2";
    const n = numeric(numerator!);
    const d = numeric(denominator!);
    const margin = numerator![1];
    if (n !== null && d !== null && d > 0)
      value = [n / d, typeof margin === "number" ? margin / d : margin];
    else {
      value = [missing, unavailableMargin];
      exclusion =
        d === 0
          ? "Official land area is zero."
          : "A required population or land input is unavailable.";
    }
  } else if (
    single &&
    "numerator" in definition &&
    definition.numerator.length > 1
  ) {
    method = "source_components_with_approximate_moe";
  }
  if (numeric(value) === null && !exclusion) {
    exclusion =
      coverage < members.length && !single
        ? "At least one geographic component is unavailable."
        : "The released estimate is unavailable for comparison; inspect the source annotation and denominator.";
  }
  const universe =
    "table_universe" in definition
      ? definition.denominator_universe || definition.table_universe
      : definition.universe;
  return {
    definition,
    unit,
    source,
    supportingSource: isDensity ? "tiger2024" : null,
    period: isCensus ? date2020 : isLand ? "2024 TIGER/Line" : acsPeriod,
    vintage: isCensus ? 2020 : 2024,
    universe,
    value,
    numerator,
    denominator,
    count: members.length,
    coverage,
    marginCoverage,
    method,
    exclusion,
    interval: interval(value, unit),
  };
}

export function compare(study: Measure, reference: Measure) {
  const a = numeric(study.value);
  const b = numeric(reference.value);
  const eligible =
    study.definition.key === reference.definition.key &&
    study.vintage === reference.vintage &&
    study.period === reference.period &&
    study.source === reference.source &&
    study.unit === reference.unit &&
    study.universe === reference.universe &&
    a !== null &&
    b !== null;
  return {
    indicator: study.definition.key,
    difference: eligible ? a - b : null,
    unit: study.unit === "percent" ? "percentage points" : study.unit,
    rateRatio: eligible && study.unit === "percent" && b > 0 ? a / b : null,
    inference: "descriptive_only",
    reason: eligible
      ? null
      : "An estimate is unavailable or the periods, vintages or statistical universes differ.",
  };
}

export function analyze(
  configuration: Configuration,
  profiles: Map<string, Profile>,
  manifest: PopulationManifest,
) {
  const definitions = catalog.filter((definition) =>
    configuration.indicators.includes(definition.key),
  );
  const population = catalog.find(
    (definition) => definition.key === "population",
  )!;
  const studyProfiles = getProfiles(configuration.study, profiles);
  function results(
    ids: string[],
    members: Profile[],
    label?: string,
  ): AreaResult {
    return {
      ids,
      label:
        label ??
        (members.length === 1
          ? profileName(members[0]!)
          : "User-defined study area"),
      members: members.map((row) => ({
        id: row[0],
        name: row[1],
        decennialName: row[3][0],
        censusRecord: row[3][4],
      })),
      measures: definitions.map((definition) =>
        measure(definition, members, manifest),
      ),
    };
  }
  const study = results(configuration.study, studyProfiles);
  const references = configuration.references.map(({ label, ids }) => {
    const members = getProfiles(ids, profiles);
    const area = results(ids, members, label);
    const overlaps = ids.some((id) =>
      study.ids.some((other) => intersects(id, other)),
    );
    return {
      ...area,
      overlaps,
      comparisons: study.measures.map((item, i) =>
        compare(item, area.measures[i]!),
      ),
    };
  });
  const raw = [
    ...new Set([study.ids, ...references.map((entry) => entry.ids)].flat()),
  ].map((id) => results([id], [profiles.get(id)!]));
  return {
    study,
    references,
    raw,
    population: measure(population, studyProfiles, manifest),
  };
}

export type Analysis = ReturnType<typeof analyze>;
