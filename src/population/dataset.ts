import { z } from "zod";
import { scopes, texas, type StateCode } from "../pilot/scopes.ts";

export const SNAPSHOT =
  "322a5c8bfd7cb84851f82d47624a264be542bb432960dc067f0fb1750bfcd779";
const hash = z.string().regex(/^[a-f0-9]{64}$/);
const countyId = z.string().regex(/^[0-9]{5}$/);
const tractId = z.string().regex(/^[0-9]{11}$/);
const stateId = z.string().regex(/^[0-9]{2}$/);
const sourceId = z.enum(["pl2020", "acs2024", "tiger2020", "tiger2024"]);
const censusUrl = z.url().refine((url) => {
  const parsed = new URL(url);
  return (
    parsed.protocol === "https:" &&
    ["www2.census.gov", "www.census.gov"].includes(parsed.hostname) &&
    !parsed.username &&
    !parsed.password
  );
});
const artifact = z.strictObject({
  bytes: z.int().positive(),
  gzip_bytes: z.int().positive(),
  sha256: hash,
});
const source = z.strictObject({
  organization: z.literal("U.S. Census Bureau"),
  title: z.string().min(1),
  release: z.string().min(1),
  geography_vintage: z.union([z.literal(2020), z.literal(2024)]),
  period_start: z.iso.date(),
  period_end: z.iso.date(),
  published_on: z.iso.date(),
  terms_url: censusUrl,
  documentation_url: censusUrl,
  files: z
    .array(
      z.strictObject({
        filename: z.string().regex(/^[A-Za-z0-9][A-Za-z0-9_.-]+$/),
        url: censusUrl,
        sha256: hash,
        bytes: z.int().positive(),
        format: z.enum(["zip", "dat", "txt"]),
      }),
    )
    .min(1),
});
const indicatorId = z.string().regex(/^[a-z][a-z0-9_]*$/);
const variable = z.string().regex(/^[BC][0-9]{5}_[0-9]{3}$/);
const indicator = z.strictObject({
  key: indicatorId,
  label: z.string().min(1),
  table: z.string().regex(/^[BC][0-9]{5}$/),
  table_universe: z.string().min(1),
  denominator_universe: z.string().min(1),
  unit: z.enum(["people", "households", "2024_usd"]),
  numerator: z.array(variable).min(1),
  denominator: z.array(variable),
  artifact: z.string().regex(/^acsdt5y2024-[bc][0-9]{5}\.dat$/),
});
const geometryQuality = z.strictObject({
  tolerance: z.number().positive(),
  max_area_change: z.number().positive(),
  max_displacement: z.number().positive(),
  precision_grid: z.literal(0.000001),
  features: z.int().positive(),
  valid_coverage: z.literal(true),
  source_vertices: z.int().positive(),
  display_vertices: z.int().positive(),
  observed_max_area_change: z.number().nonnegative(),
  observed_max_displacement: z.number().nonnegative(),
});
const manifestSchema = z.strictObject({
  version: z.literal("1.0.0"),
  snapshot_sha256: hash,
  attribution: z.string().startsWith("Source: U.S. Census Bureau"),
  methodology: z.literal(
    "https://github.com/JustAppTools/hospitalscope/blob/main/docs/COMMUNITY_POPULATION_EXPLORER.md",
  ),
  sources: z.record(sourceId, source),
  confidence_level: z.literal(0.9),
  indicators: z.array(indicator).length(25),
  geometry: z.strictObject({
    vintage: z.literal(2024),
    crs: z.literal("EPSG:4326"),
    operation: z.literal("EPSG:1188"),
    quality: z.strictObject({
      county: geometryQuality,
      tract: geometryQuality,
    }),
  }),
  classification: z.strictObject({
    county: z.record(indicatorId, z.array(z.number()).max(4)),
    tract: z.record(indicatorId, z.array(z.number()).max(4)),
  }),
  coverage: z.strictObject({
    counties: z.int().positive(),
    tracts: z.int().positive(),
    partitions: z.record(countyId, z.int().positive()),
  }),
  artifacts: z.record(z.string(), artifact),
});

export type PopulationManifest = z.infer<typeof manifestSchema>;
export type Indicator = z.infer<typeof indicator>;
export type Level = "county" | "tract";
export type Signature = { bytes: number; sha256: string };

export function validateManifest(
  document: unknown,
  state: StateCode = texas,
): PopulationManifest {
  const data = manifestSchema.parse(document);
  const sources = data.sources;
  const counties = Object.keys(data.coverage.partitions);
  const artifacts = [
    "counties.json",
    "counties.geojson",
    ...counties.flatMap((id) => [`tracts/${id}.json`, `tracts/${id}.geojson`]),
  ];
  const indicators = data.indicators.map((item) => item.key);
  if (
    (state === texas &&
      (data.snapshot_sha256 !== SNAPSHOT || data.coverage.tracts !== 6896)) ||
    counties.length !== scopes[state].county_count ||
    counties.length !== data.coverage.counties ||
    counties.some((id) => !id.startsWith(state)) ||
    Object.values(data.coverage.partitions).reduce(
      (sum, count) => sum + count,
      0,
    ) !== data.coverage.tracts ||
    Object.keys(data.artifacts).length !== artifacts.length ||
    artifacts.some((name) => !Object.hasOwn(data.artifacts, name)) ||
    indicators[0] !== "population" ||
    new Set(indicators).size !== indicators.length ||
    data.indicators.some(
      (item) =>
        item.artifact !== `acsdt5y2024-${item.table.toLowerCase()}.dat` ||
        !sources.acs2024.files.some(
          (file) => file.filename === item.artifact,
        ) ||
        [...item.numerator, ...item.denominator].some(
          (line) => !line.startsWith(`${item.table}_`),
        ),
    ) ||
    sources.pl2020.period_start !== "2020-04-01" ||
    sources.pl2020.period_end !== "2020-04-01" ||
    sources.pl2020.geography_vintage !== 2020 ||
    sources.acs2024.period_start !== "2020-01-01" ||
    sources.acs2024.period_end !== "2024-12-31" ||
    sources.acs2024.geography_vintage !== 2024 ||
    sources.tiger2020.geography_vintage !== 2020 ||
    sources.tiger2024.geography_vintage !== 2024
  ) {
    throw new Error(
      "The population release differs from its approved Census coverage or definitions.",
    );
  }
  for (const level of ["county", "tract"] as const) {
    const quality = data.geometry.quality[level];
    const classification = data.classification[level];
    if (
      quality.features !==
        (level === "county" ? data.coverage.counties : data.coverage.tracts) ||
      quality.observed_max_area_change > quality.max_area_change ||
      quality.observed_max_displacement > quality.max_displacement ||
      Object.keys(classification).length !== 26 ||
      [...indicators, "density"].some((key) => {
        const cuts = classification[key];
        return (
          !cuts ||
          cuts.some(
            (value, index) => index > 0 && value <= (cuts[index - 1] ?? value),
          )
        );
      })
    )
      throw new Error(
        "The population map has an invalid display audit or legend.",
      );
  }
  return data;
}

const annotated = z
  .tuple([
    z.enum([
      "missing",
      "missing_table_row",
      "unavailable_geography",
      "incomplete_components",
      "invalid_denominator_or_subset",
      "unavailable",
      "suppressed",
      "not_applicable_or_unavailable",
      "controlled",
      "open_ended_median",
    ]),
    z.number().nullable(),
    z.string().max(25).nullable(),
    z.string().max(25).nullable(),
  ])
  .refine(([state, value, annotation, token]) => {
    const knownTokens: Record<string, [string, string]> = {
      "-666666666": ["unavailable", "-"],
      "-999999999": ["suppressed", "N"],
      "-888888888": ["not_applicable_or_unavailable", "(X)"],
      "-222222222": ["unavailable", "**"],
      "-333333333": ["open_ended_median", "***"],
      "-555555555": ["controlled", "*****"],
    };
    if (token && Object.hasOwn(knownTokens, token)) {
      const approved = knownTokens[token];
      return (
        value === null && approved?.[0] === state && approved[1] === annotation
      );
    }
    if (token === null) {
      return (
        value === null &&
        annotation === null &&
        !["open_ended_median", "controlled", "suppressed"].includes(state)
      );
    }
    return (
      state === "open_ended_median" &&
      annotation === token &&
      /^[0-9]+[+-]$/.test(token) &&
      value === Number(token.slice(0, -1))
    );
  });
const cell = z.union([z.number(), annotated]);
const margin = z.union([z.number().nonnegative(), annotated]);
const pair = z.tuple([cell, margin]);
const observation = z.tuple([
  pair,
  pair.nullable(),
  pair.nullable(),
  z
    .enum(["approximate_subset", "approximate_ratio_fallback", "unavailable"])
    .nullable(),
]);
const rowSchema = z.tuple([
  z.union([stateId, countyId, tractId]),
  z.string().min(1).max(200),
  z.int().nonnegative(),
  z.tuple([
    z.string().min(1).max(200),
    z.int().nonnegative(),
    z.int().nonnegative(),
    z.int().nonnegative(),
    z.string().regex(/^[0-9]{7}$/),
  ]),
  z.array(observation).length(25),
]);
const partitionSchema = z.strictObject({
  level: z.enum(["county", "tract"]),
  parent: z.union([stateId, countyId]),
  records: z.array(rowSchema).min(1),
});

export type Cell = z.infer<typeof cell>;
export type Pair = z.infer<typeof pair>;
export type Observation = z.infer<typeof observation>;
export type Profile = z.infer<typeof rowSchema>;

export function validateProfiles(
  input: unknown,
  manifest: PopulationManifest,
  level: Level,
  parent: string,
) {
  const data = partitionSchema.parse(input);
  const expected =
    level === "county"
      ? manifest.coverage.counties + 1
      : manifest.coverage.partitions[parent];
  const unique = new Set(data.records.map((row) => row[0]));
  if (
    data.level !== level ||
    data.parent !== parent ||
    unique.size !== expected ||
    data.records.length !== expected ||
    (level === "county" &&
      (!unique.has(parent) ||
        Object.keys(manifest.coverage.partitions).some(
          (key) => !unique.has(key),
        )))
  )
    throw new Error(
      "The population profiles do not match the approved geography partition.",
    );

  for (const [id, , , census, values] of data.records) {
    if (
      (level === "tract" && (id.length !== 11 || !id.startsWith(parent))) ||
      census[3] > census[2]
    )
      throw new Error(
        "A population profile has an invalid Census identity or count.",
      );
    manifest.indicators.forEach((definition, index) => {
      const value = values[index];
      if (!value)
        throw new Error("A population profile is missing an indicator.");
      const [[estimate], denominator, percentage, method] = value;
      if (
        (typeof estimate === "number" &&
          estimate < 0 &&
          definition.unit !== "2024_usd") ||
        Boolean(definition.denominator.length) !==
          Boolean(denominator && percentage && method) ||
        (denominator &&
          typeof denominator[0] === "number" &&
          denominator[0] < 0) ||
        (percentage &&
          typeof percentage[0] === "number" &&
          (percentage[0] < 0 ||
            percentage[0] > 100 ||
            typeof denominator?.[0] !== "number" ||
            denominator[0] <= 0))
      )
        throw new Error(
          "A population estimate has invalid units or denominator.",
        );
    });
  }
  return data.records;
}

const point = z.tuple([
  z.number().min(-180).max(180),
  z.number().min(-90).max(90),
]);
const ring = z
  .array(point)
  .min(4)
  .refine((points) => {
    const a = points[0],
      b = points.at(-1);
    return a?.[0] === b?.[0] && a?.[1] === b?.[1];
  });
const polygon = z.array(ring).min(1);
const displaySchema = z.strictObject({
  type: z.literal("FeatureCollection"),
  features: z
    .array(
      z.strictObject({
        type: z.literal("Feature"),
        properties: z.strictObject({ geoid: z.union([countyId, tractId]) }),
        geometry: z.discriminatedUnion("type", [
          z.strictObject({ type: z.literal("Polygon"), coordinates: polygon }),
          z.strictObject({
            type: z.literal("MultiPolygon"),
            coordinates: z.array(polygon).min(1),
          }),
        ]),
      }),
    )
    .min(1),
});
export type Display = z.infer<typeof displaySchema>;

export function validateStateProfile(input: unknown, state: StateCode) {
  const row = rowSchema.parse(input);
  if (
    row[0] !== state ||
    row[3][2] !== scopes[state].census_population ||
    row[3][3] > row[3][2]
  )
    throw new Error(
      "The pilot state profile does not match its verified Census identity.",
    );
  return row;
}

export function validateDisplay(
  input: unknown,
  records: Profile[],
  state: StateCode = texas,
) {
  const data = displaySchema.parse(input);
  const ids = new Set(
    records.map((row) => row[0]).filter((id) => id !== state),
  );
  const [west, south, east, north] = scopes[state].bounds as [
    number,
    number,
    number,
    number,
  ];
  for (const feature of data.features) {
    if (!ids.delete(feature.properties.geoid))
      throw new Error(
        "The population map contains an unexpected or duplicate GEOID.",
      );
    const geometry = feature.geometry;
    const rings =
      geometry.type === "Polygon"
        ? geometry.coordinates
        : geometry.coordinates.flat();
    if (
      rings.some((ring) =>
        ring.some(([x, y]) => x < west || x > east || y < south || y > north),
      )
    )
      throw new Error(
        "A display boundary falls outside the approved state extent.",
      );
  }
  if (ids.size) throw new Error("The population map is missing features.");
  return data;
}
