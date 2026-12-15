import { z } from "zod";

const text = z.string().max(500);
const ccn = z.string().regex(/^[0-9]{2}[0-9A-Z]{4}$/);
const key = z.string().regex(/^[a-z][a-z0-9_:]*$/);
const hash = z.string().regex(/^[a-f0-9]{64}$/);
const positive = z.int().positive();
const nonnegative = z.int().nonnegative();
const year = z.int().min(2020).max(2024);
const sourceUrl = z
  .string()
  .regex(/^https:\/\/data\.cms\.gov\/[a-zA-Z0-9_./%-]+$/);
export const signature = z.strictObject({ bytes: positive, sha256: hash });
const unit = z.enum([
  "nominal_USD",
  "beds",
  "days",
  "discharges",
  "FTE",
  "percent",
  "ratio",
  "days_per_discharge",
]);
const definition = {
  id: key,
  unit,
  scope: z.string().regex(/^[A-Za-z0-9_]+$/),
};
const reported = z.strictObject({
  ...definition,
  column: text,
  worksheet: text,
});
const derived = z.strictObject({
  ...definition,
  numerator: key,
  denominator: z.array(key).min(1).max(2),
  interpretation: text,
  nonnegative_numerator: z.boolean(),
});
const texasSnapshot =
  "bb20895d0845e5766dd6e581d27c669d08a4d39c93e020813126fe0b17cbcf4f";
const manifestSchema = z.strictObject({
  version: z.literal("1.0.0"),
  snapshot: hash,
  catalog_version: z.literal("1.0.0"),
  organization: z.literal("Centers for Medicare & Medicaid Services"),
  title: z.literal("Hospital Provider Cost Report"),
  scope: z.enum(["TX", "OK", "LA"]),
  providers: positive,
  reports: positive,
  source_extract: z.iso.date(),
  catalog_url: sourceUrl,
  terms_url: sourceUrl,
  dictionary_url: sourceUrl,
  methodology_url: sourceUrl,
  identity_columns: z.strictObject({
    report_number: text,
    ccn: text,
    name: text,
    street: text,
    city: text,
    state: text,
    zip: text,
    rural_urban: text,
    ccn_facility_type: text,
    provider_type: text,
    control: text,
    period_start: text,
    period_end: text,
  }),
  sources: z
    .array(
      z.strictObject({
        cohort: year,
        edition: z.uuid(),
        sha256: hash,
        url: sourceUrl,
        updated: z.iso.date(),
        retrieved: z.iso.datetime({ offset: true }),
        period: z.tuple([z.iso.date(), z.iso.date()]),
        records: positive,
      }),
    )
    .length(5),
  indicators: z.array(z.union([reported, derived])).length(60),
  financial_overview: z.array(key).min(1),
  operational_overview: z.array(key).min(1),
  artifacts: z.record(
    z
      .string()
      .regex(
        /^(index|overview|reports)\.json$|^providers\/[0-9]{2}[0-9A-Z]{4}\.json$/,
      ),
    signature,
  ),
});

export type Manifest = z.infer<typeof manifestSchema>;
export type Indicator = Manifest["indicators"][number];

export function readManifest(raw: unknown, scope = "TX"): Manifest {
  const data = manifestSchema.parse(raw);
  const indicators = new Map(data.indicators.map((item) => [item.id, item]));
  const overview = [...data.financial_overview, ...data.operational_overview];
  if (
    scope !== data.scope ||
    (scope === "TX" &&
      (data.snapshot !== texasSnapshot ||
        data.providers !== 620 ||
        data.reports !== 2903)) ||
    indicators.size !== data.indicators.length ||
    data.sources.some((source, i) => source.cohort !== 2020 + i) ||
    data.indicators.some((item, i) =>
      "numerator" in item
        ? i < 52 ||
          [item.numerator, ...item.denominator].some((id) => {
            const input = indicators.get(id);
            return !input || !("column" in input) || input.scope !== item.scope;
          })
        : i >= 52,
    ) ||
    new Set(overview).size !== overview.length ||
    !overview.every((id) => indicators.has(id)) ||
    Object.keys(data.artifacts).length !== data.providers + 3 ||
    !["index.json", "overview.json", "reports.json"].every(
      (name) => data.artifacts[name],
    )
  )
    throw new Error(
      "Financial manifest contains inconsistent source or indicator metadata.",
    );
  return data;
}

const fiscal = z.enum(["annual_length", "short", "extended"]);
const indexRow = z.tuple([
  year,
  z.string().regex(/^[0-9]{1,18}$/),
  positive,
  z.iso.date(),
  z.iso.date(),
  positive,
  fiscal,
  text,
  text,
  text,
  text,
  text,
  nonnegative.nullable(),
  z.boolean().nullable(),
  z.string().regex(/^[0-9a-f]{15}$/),
  nonnegative.max(8),
  z.array(key).max(32),
  z.array(key).max(32),
  z.boolean(),
]);
const providerRow = z.tuple([ccn, z.array(indexRow).min(1)]);
export type Report = {
  reportedState?: "TX" | "OK" | "LA";
  ccn: string;
  id: string;
  index: number;
  cohort: number;
  number: string;
  ordinal: number;
  start: string;
  end: string;
  days: number;
  period: z.infer<typeof fiscal>;
  name: string;
  city: string;
  classification: string;
  control: string;
  rurality: string;
  beds: number | null;
  teaching: boolean | null;
  available: bigint;
  invalid: number;
  flags: string[];
  history: string[];
  eligible: boolean;
};

export type Provider = { ccn: string; reports: Report[] };
export type BrowseIndex = { providers: Provider[]; reports: Report[] };
export function readIndex(raw: unknown, manifest: Manifest): BrowseIndex {
  const ids = new Set<string>();
  const reports: Report[] = [];
  const providers = z
    .array(providerRow)
    .length(manifest.providers)
    .parse(raw)
    .map(([ccn, rows], i, entries) => {
      if (
        (i > 0 && entries[i - 1]![0] >= ccn) ||
        !manifest.artifacts[`providers/${ccn}.json`]
      )
        throw new Error(
          "Financial provider is duplicated, unordered or unlisted.",
        );
      return {
        ccn,
        reports: rows.map((row) => {
          const [
            cohort,
            number,
            ordinal,
            start,
            end,
            days,
            period,
            name,
            city,
            classification,
            control,
            rurality,
            beds,
            teaching,
            mask,
            invalid,
            flags,
            history,
            eligible,
          ] = row;
          const id = `${cohort}:${ordinal}`;
          const duration =
            (Date.parse(end) - Date.parse(start)) / 86_400_000 + 1;
          if (
            days !== duration ||
            period !==
              (days < 365
                ? "short"
                : days > 366
                  ? "extended"
                  : "annual_length") ||
            (eligible && period !== "annual_length") ||
            ids.has(id) ||
            ordinal > (manifest.sources[cohort - 2020]?.records ?? 0)
          )
            throw new Error(
              "Financial report identity or fiscal period failed verification.",
            );
          ids.add(id);
          const report = {
            reportedState: manifest.scope,
            ccn,
            id,
            index: reports.length,
            cohort,
            number,
            ordinal,
            start,
            end,
            days,
            period,
            name,
            city,
            classification,
            control,
            rurality,
            beds,
            teaching,
            available: BigInt(`0x${mask}`),
            invalid,
            flags,
            history,
            eligible,
          };
          reports.push(report);
          return report;
        }),
      };
    });
  if (reports.length !== manifest.reports)
    throw new Error("Financial report count differs from the manifest.");
  return { providers, reports };
}

const numeric = z.string().regex(/^-?[0-9]{1,40}(?:\.[0-9]{1,12})?$/);
const scalar = z.union([numeric, nonnegative]);
export const unavailable = z.enum([
  "missing",
  "invalid",
  "unknown",
  "not_applicable",
  "conflicting",
  "unverified",
]);
const measure = z.union([
  scalar,
  z.tuple([scalar, text]),
  z.tuple([
    unavailable,
    z
      .string()
      .regex(/^[A-Za-z0-9_]+$/)
      .nullable(),
    text.nullable(),
  ]),
]);
const detailRow = z.tuple([
  year,
  positive,
  text,
  text,
  text,
  z.array(measure).length(60),
]);
export type Scalar = z.infer<typeof scalar>;
export type Measurement = {
  value: Scalar | null;
  state: "reported" | "derived" | z.infer<typeof unavailable>;
  raw: string | null;
  reason: string | null;
};
export type Detail = {
  report: Report;
  street: string;
  zip: string;
  type: string;
  values: Measurement[];
};

export function hasMeasure(report: Report, i: number) {
  return i >= 0 && (report.available & (1n << BigInt(i))) !== 0n;
}

function matchesUnit(value: Scalar, indicator: Indicator) {
  return ["beds", "days", "discharges"].includes(indicator.unit)
    ? typeof value === "number"
    : typeof value === "string";
}

export function readHistory(
  raw: unknown,
  provider: Provider,
  manifest: Manifest,
): Detail[] {
  const [id, rows] = z.tuple([ccn, z.array(detailRow)]).parse(raw);
  if (id !== provider.ccn || rows.length !== provider.reports.length)
    throw new Error("Financial history does not match the selected provider.");
  return rows.map(
    ([cohort, ordinal, street, zip, type, measurements], rowIndex) => {
      const report = provider.reports[rowIndex]!;
      if (report.id !== `${cohort}:${ordinal}`)
        throw new Error("Financial history does not match its report index.");
      const values = measurements.map((item, i): Measurement => {
        const definition = manifest.indicators[i]!;
        const absent = Array.isArray(item) && item.length === 3;
        if (absent === hasMeasure(report, i))
          throw new Error(
            "Financial measure availability differs from the browse index.",
          );
        if (absent)
          return { value: null, state: item[0], reason: item[1], raw: item[2] };
        const value = Array.isArray(item) ? item[0] : item;
        if (!matchesUnit(value, definition))
          throw new Error("Financial measurement has an incompatible unit.");
        const raw =
          "column" in definition
            ? Array.isArray(item)
              ? item[1]
              : String(item)
            : null;
        return {
          value,
          state: "column" in definition ? "reported" : "derived",
          raw,
          reason: null,
        };
      });
      return { report, street, zip, type, values };
    },
  );
}

export function readOverview(
  raw: unknown,
  manifest: Manifest,
  index: BrowseIndex,
) {
  const keys = [
    ...manifest.financial_overview,
    ...manifest.operational_overview,
  ].map((id) => manifest.indicators.findIndex((item) => item.id === id));
  const rows = z
    .array(z.array(scalar.nullable()).length(keys.length))
    .length(manifest.reports)
    .parse(raw);
  if (
    rows.some((row, i) =>
      row.some(
        (value, j) =>
          (value !== null) !== hasMeasure(index.reports[i]!, keys[j]!) ||
          (value !== null &&
            !matchesUnit(value, manifest.indicators[keys[j]!]!)),
      ),
    )
  )
    throw new Error("Financial overview differs from the report index.");
  return rows;
}
