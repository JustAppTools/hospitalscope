import { z } from "zod";
import pilotPin from "../pilot/coverage-pin.json" with { type: "json" };
import { isState, scopes, texas, type StateCode } from "../pilot/scopes";
import {
  catalog,
  mapIndicators,
  overlap,
  protocol,
  protocolDigest,
} from "./protocol";

export const configLimit = 64 * 1024;
export const configStorageKey = "hospitalscope.community-report.v1";
export const geoid = z
  .string()
  .regex(/^[0-9]{2}(?:[0-9]{3}(?:[0-9]{6})?)?$/)
  .refine(
    (value) => isState(value.slice(0, 2)),
    "Choose a GEOID in an approved pilot state.",
  );
export const area = z
  .array(geoid)
  .min(1)
  .max(protocol.geography.maxMembers)
  .refine(
    (ids) => !overlap(ids),
    "Study areas cannot contain duplicate or nested geographic identifiers.",
  );
const plain = z
  .string()
  .refine(
    (value) =>
      !/<\s*\/?\s*[a-z!?]|javascript\s*:/iu.test(value) &&
      !/\p{Cc}/u.test(value.replaceAll(/[\n\r\t]/gu, "")),
    "Enter plain text without markup or executable content.",
  );
export const reference = z.strictObject({
  label: plain.pipe(z.string().trim().min(1).max(100)),
  ids: area,
});
const knownKeys = new Set(catalog.map((item) => item.key));
const date = z.iso.date();

const common = z
  .strictObject({
    schemaVersion: z.union([z.literal(1), z.literal(2)]),
    protocolVersion: z.literal(protocol.version),
    protocolSha256: z.string().regex(/^[a-f0-9]{64}$/),
    releases: z.strictObject({
      populationSnapshot: z.literal(protocol.releases.populationSnapshot),
      population: z.literal(protocol.releases.population),
      provider: z.literal(protocol.releases.provider),
      finance: z.literal(protocol.releases.finance),
      historicalFinance: z.literal(protocol.releases.historicalFinance),
    }),
    title: plain.pipe(z.string().trim().min(1).max(150)),
    date,
    template: z.enum(["community", "chna"]),
    study: area,
    references: z.array(reference).max(protocol.geography.maxReferences),
    indicators: z
      .array(z.string().refine((key) => knownKeys.has(key)))
      .min(1)
      .max(catalog.length)
      .refine(
        (keys) => new Set(keys).size === keys.length,
        "Choose each indicator once.",
      ),
    sections: z.strictObject({
      map: z.boolean(),
      tables: z.boolean(),
      charts: z.boolean(),
      notes: z.boolean(),
    }),
    mapIndicator: z
      .string()
      .refine((key) => mapIndicators.some((item) => item.key === key)),
    chartIndicators: z
      .array(
        z
          .string()
          .refine((key) =>
            catalog.some(
              (item) => item.key === key && item.kind === "proportion",
            ),
          ),
      )
      .max(3)
      .refine(
        (keys) => new Set(keys).size === keys.length,
        "Choose each chart once.",
      ),
    notes: plain.pipe(z.string().max(4000)),
    evidence: z
      .strictObject({
        ccn: z.string().regex(/^[0-9]{2}[0-9A-Z]{4}$/),
        observation: z
          .string()
          .regex(
            /^cms-(?:pos-qies|care-compare):[a-f0-9]{64}:[1-9][0-9]{0,8}$/,
          ),
        report: z
          .string()
          .regex(/^20[0-9]{2}:[1-9][0-9]{0,8}$/)
          .nullable(),
      })
      .nullable(),
  })
  .refine(
    ({ chartIndicators, indicators }) =>
      chartIndicators.every((key) => indicators.includes(key)),
    {
      path: ["chartIndicators"],
      message: "Charted measures must be selected research indicators.",
    },
  );
const stateNames = z.enum(["48", "40", "22"]);
const legacy = common
  .safeExtend({
    schemaVersion: z.literal(1),
    protocolSha256: z.literal(protocolDigest),
  })
  .refine(
    ({ study, references }) =>
      [...study, ...references.flatMap(({ ids }) => ids)].every((id) =>
        id.startsWith(texas),
      ),
    {
      path: ["study"],
      message: "Phase 6 configurations use the approved Texas release only.",
    },
  );
const multistate = common.safeExtend({
  schemaVersion: z.literal(2),
  protocolVersion: z.literal(1),
  protocolSha256: z.literal(pilotPin.protocol),
  pilotCoverageSha256: z.literal(pilotPin.coverage.sha256),
  institutionState: stateNames,
});
export type Configuration = z.infer<typeof legacy> | z.infer<typeof multistate>;

export function parseConfiguration(input: unknown): Configuration {
  const result = (
    typeof input === "object" &&
    input !== null &&
    "schemaVersion" in input &&
    input.schemaVersion === 2
      ? multistate
      : legacy
  ).safeParse(input);
  if (result.success) return result.data;
  if (
    result.error.issues.some(({ path }) =>
      [
        "schemaVersion",
        "protocolVersion",
        "protocolSha256",
        "releases",
        "pilotCoverageSha256",
      ].includes(String(path[0])),
    )
  ) {
    throw new Error(
      "This configuration requires a different schema, protocol, or dataset release. Exact reproduction needs the original versions.",
    );
  }
  const issue = result.error.issues[0]!;
  throw new Error(
    `Invalid configuration field ${issue.path.join(".") || "(document)"}: ${issue.message}`,
  );
}

export function withPilotCoverage(
  configuration: Configuration,
  state: StateCode,
): Configuration {
  return parseConfiguration({
    ...configuration,
    schemaVersion: 2,
    protocolVersion: 1,
    protocolSha256: pilotPin.protocol,
    pilotCoverageSha256: pilotPin.coverage.sha256,
    institutionState: state,
  });
}

export function isPilotArea(ids: string[]) {
  return ids.some((id) => !id.startsWith(texas));
}

export function decodeConfiguration(contents: string) {
  if (new TextEncoder().encode(contents).length > configLimit)
    throw new Error("Report configurations must be at most 64 KiB.");
  return parseConfiguration(JSON.parse(contents) as unknown);
}

export function defaultConfiguration(
  date: string,
  state: StateCode = texas,
  geography = state as string,
): Configuration {
  const base = parseConfiguration({
    schemaVersion: 1,
    protocolVersion: protocol.version,
    protocolSha256: protocolDigest,
    releases: protocol.releases,
    title: "Texas community health profile",
    date,
    template: "community",
    study: ["48"],
    references: [],
    indicators: [
      "population",
      "age_65_plus",
      "below_poverty",
      "median_household_income",
      "uninsured",
      "any_disability",
      "households_no_vehicle",
      "households_limited_english",
      "group_quarters",
      "land",
      "density",
      "census_population",
    ],
    sections: { map: true, tables: true, charts: true, notes: false },
    mapIndicator: "uninsured",
    chartIndicators: ["age_65_plus", "below_poverty", "uninsured"],
    notes: "",
    evidence: null,
  });
  if (state === texas && geography === state) return base;
  const candidate = {
    ...base,
    title: `${scopes[state].name} community health profile`,
    study: [geography],
  };
  return state === texas
    ? parseConfiguration(candidate)
    : withPilotCoverage(candidate, state);
}
