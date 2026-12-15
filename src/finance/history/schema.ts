import { z } from "zod";
import { hasMeasure, signature } from "../dataset.ts";
import type { BrowseIndex, Manifest } from "../dataset.ts";

const hash = z.string().regex(/^[a-f0-9]{64}$/);
const cms = z.string().regex(/^https:\/\/data\.cms\.gov\/[a-zA-Z0-9_./%-]+$/);
const bls = z
  .string()
  .regex(/^https:\/\/(?:api|www)\.bls\.gov\/[A-Za-z0-9/._?&=%-]+$/);
const id = z.string().regex(/^[a-z][a-z0-9_]*$/);
const ccn = z.string().regex(/^[0-9]{2}[0-9A-Z]{4}$/);
const month = z.string().regex(/^20[0-9]{2}-(?:0[1-9]|1[0-2])$/);
const nonnegative = z.int().nonnegative();
const denominator = z.int().positive();
const datePair = z.tuple([z.iso.date(), z.iso.date()]);
const retrieved = z.iso.datetime({ offset: true });
export const numberText = z.string().regex(/^-?[0-9]{1,40}(?:\.[0-9]{1,12})?$/);
const numberValue = z.union([numberText, nonnegative]).nullable();
const scale = z.enum(["flow", "stock", "original"]);
const edition = z.enum(["chow-2022q1", "chow-2025q1", "chow-2026q3"]);
const chowRelease = z.strictObject({
  edition: z.uuid(),
  url: cms,
  sha256: hash,
  retrieved,
  effective_period: datePair,
  catalog_period: datePair,
  catalog_modified: z.iso.date(),
  rows: denominator,
});
const source = z.strictObject({
  chow: z.strictObject({
    publisher: z.literal("Centers for Medicare & Medicaid Services"),
    title: z.literal("Hospital Change of Ownership"),
    catalog: cms,
    terms: cms,
    coverage: z.string().max(300),
    releases: z.record(edition, chowRelease),
    dictionary: cms,
    guidance: cms,
  }),
  cpi: z.strictObject({
    publisher: z.literal("U.S. Bureau of Labor Statistics"),
    title: z.string().max(150),
    series: z.literal("CUUR0000SA0"),
    terms: bls,
    url: bls,
    retrieved,
    observations_sha256: hash,
    reference: z.literal("313.689"),
    base: z.string().max(25),
    month_bounds: z.tuple([month, month]),
  }),
});

export const historyManifest = z.strictObject({
  version: z.literal("1.0.0"),
  financial_release_sha256: z.literal(
    "a8a231258a5b0e49e03bcdbb41eac0d5f01167db638d947e491c5f04cf017ea8",
  ),
  protocol_sha256: hash,
  sources: source,
  period_years: z.tuple([
    z.literal(2020),
    z.literal(2021),
    z.literal(2022),
    z.literal(2023),
    z.literal(2024),
  ]),
  rules: z.strictObject({
    peer_minimum: z.literal(20),
    end_date_window_days: z.literal(92),
  }),
  report_count: z.literal(2903),
  provider_count: z.literal(620),
  measures: z.array(z.tuple([id, scale])).length(19),
  artifacts: z.strictObject({
    "evidence.json": signature,
    "panels.json": signature,
    "peer-values.json": signature,
  }),
});
export const scopedHistoryManifest = historyManifest.extend({
  financial_release_sha256: hash,
  report_count: z.int().positive(),
  provider_count: z.int().positive(),
});
export type HistoricalManifest = z.infer<typeof scopedHistoryManifest>;
export type Scale = z.infer<typeof scale>;

export function validateMeasures(
  manifest: HistoricalManifest,
  financial: Manifest,
) {
  if (
    new Set(manifest.measures.map(([key]) => key)).size !==
    manifest.measures.length
  )
    throw new Error("The historical release repeats an indicator.");
  return manifest.measures.map(([key, mode]) => {
    const position = financial.indicators.findIndex((item) => item.id === key);
    const item = financial.indicators[position];
    const required =
      item?.unit !== "nominal_USD"
        ? "original"
        : item.scope === "G_balance_sheet"
          ? "stock"
          : "flow";
    if (!item || mode !== required)
      throw new Error(
        "Historical indicator or price status differs from its source worksheet.",
      );
    return position;
  });
}

const factor = z
  .string()
  .regex(/^[1-9][0-9]{0,20}(?:\/[1-9][0-9]{0,20})?$/)
  .nullable();
const fiscalPrice = z.tuple([z.iso.date(), z.iso.date(), factor, factor]);
const decisionState = z.enum([
  "structural_only",
  "documented_change",
  "possible_entity_change",
  "incompatible_period",
  "competing_reports",
  "insufficient_evidence",
]);
const decision = z.tuple([
  nonnegative,
  nonnegative,
  decisionState,
  z.array(id),
  z.array(nonnegative),
  z.boolean(),
]);
const event = z.tuple([
  z.iso.date(),
  z.enum(["CH", "AM", "CO"]),
  z.enum(["buyer", "seller"]),
  z.array(z.tuple([edition, denominator])).min(1),
]);
const evidenceSchema = z.strictObject({
  periods: z.array(fiscalPrice).min(1),
  factor_index: z.array(nonnegative).min(1),
  decisions: z.array(decision),
  events: z.record(ccn, z.array(event).min(1)),
});
export type HistoricalEvidence = z.infer<typeof evidenceSchema>;
export type Decision = z.infer<typeof decision>;
export type OrganizationEvent = z.infer<typeof event>;

export function validateEvidence(
  raw: unknown,
  manifest: HistoricalManifest,
  index: BrowseIndex,
  financial: Manifest,
) {
  const data = evidenceSchema.parse(raw);
  if (
    index.reports.length !== manifest.report_count ||
    index.providers.length !== manifest.provider_count ||
    data.factor_index.length !== manifest.report_count ||
    index.reports.some((report, i) => {
      const prices = data.periods[data.factor_index[i]!];
      return !prices || prices[0] !== report.start || prices[1] !== report.end;
    })
  )
    throw new Error(
      "Historical price bounds differ from the original fiscal periods.",
    );
  for (const [ccn, rows] of Object.entries(data.events)) {
    if (
      !index.providers.some((provider) => provider.ccn === ccn) ||
      rows.some(([day, , , refs]) =>
        refs.some(([key, ordinal]) => {
          const release = manifest.sources.chow.releases[key];
          return (
            ordinal > release.rows ||
            day < release.effective_period[0] ||
            day > release.effective_period[1]
          );
        }),
      )
    )
      throw new Error(
        "Unlisted enrollment evidence in the historical release.",
      );
  }
  const expected = new Set<string>();
  const sourceIdentity = (report: BrowseIndex["reports"][number]) =>
    `${financial.sources[report.cohort - 2020]!.edition}:${report.number}:${report.ordinal}`;
  for (const provider of index.providers) {
    const chronological = [...provider.reports].sort(
      (a, b) =>
        a.start.localeCompare(b.start) ||
        a.end.localeCompare(b.end) ||
        sourceIdentity(a).localeCompare(sourceIdentity(b), "en"),
    );
    chronological
      .slice(1)
      .forEach((row, i) =>
        expected.add(`${chronological[i]!.index}:${row.index}`),
      );
  }
  if (
    data.decisions.length !== expected.size ||
    data.decisions.some(
      ([first, second, status, reasons, events, original]) => {
        if (!expected.delete(`${first}:${second}`)) return true;
        const earlier = index.reports[first]!;
        const later = index.reports[second]!;
        const hits = (data.events[earlier.ccn] ?? []).flatMap(([day], i) =>
          day >= earlier.start && day <= later.end ? [i] : [],
        );
        return (
          hits.join(",") !== events.join(",") ||
          events.length > 0 !== (status === "documented_change") ||
          original !==
            (reasons.filter((reason) => reason !== "dated_chow_transaction")
              .length ===
              0) ||
          (status === "structural_only") !==
            (original && events.length === 0) ||
          (status === "structural_only" &&
            (!earlier.eligible ||
              !later.eligible ||
              Date.parse(later.start) - Date.parse(earlier.end) !== 86_400_000))
        );
      },
    ) ||
    expected.size > 0
  )
    throw new Error(
      "Historical decision ledger differs from original report histories.",
    );
  return data;
}

const percentileFields = [
  numberValue,
  numberValue,
  numberValue,
  numberValue,
  numberValue,
] as const;
const quantiles = z.tuple(percentileFields);
const periodRow = z.tuple([
  z.int(),
  nonnegative,
  nonnegative,
  ...percentileFields,
]);
const panel = z.strictObject({
  balanced: z.array(periodRow).length(5),
  unbalanced: z.array(periodRow).length(5),
});
const sample = z.strictObject({
  eligible: nonnegative,
  valid: nonnegative,
  excluded: nonnegative.optional(),
  unusual: nonnegative.optional(),
  subject: numberValue.optional(),
  reason: id.nullable(),
  quantiles: quantiles.optional(),
  iqr: numberText.optional(),
  midrank: numberText.optional(),
  median_difference: numberText.optional(),
});
const panelsSchema = z.strictObject({
  coverage: z.strictObject({
    all_cohorts: nonnegative,
    balanced: nonnegative,
    unbalanced: nonnegative,
    ambiguous_provider_years: nonnegative,
    annual_outside_study: nonnegative,
    year_eligible: z.array(nonnegative).length(5),
  }),
  panels: z.record(
    id,
    z.strictObject({ nominal: panel, real: panel.optional() }),
  ),
  sensitivity: z.strictObject({
    pair_states: z.partialRecord(decisionState, nonnegative),
    flow_timing_expense: z.strictObject({
      n: nonnegative,
      absolute_differences: quantiles,
    }),
    peer_examples: z.record(ccn, z.record(id, z.record(id, sample))),
  }),
});
export type HistoricalPanels = z.infer<typeof panelsSchema>;

export function validatePanels(raw: unknown, manifest: HistoricalManifest) {
  const data = panelsSchema.parse(raw);
  if (
    data.coverage.balanced > data.coverage.unbalanced ||
    data.coverage.unbalanced > manifest.provider_count ||
    Object.keys(data.panels).length !== manifest.measures.length ||
    manifest.measures.some(([metric, scale]) => {
      const row = data.panels[metric];
      return (
        !row ||
        Boolean(row.real) !== (scale !== "original") ||
        Object.values(row).some(
          (sample) =>
            sample &&
            Object.entries(sample).some(([group, years]) =>
              years.some(
                ([year, eligible, valid, ...values], i) =>
                  year !== manifest.period_years[i] ||
                  eligible !==
                    (group === "balanced"
                      ? data.coverage.balanced
                      : data.coverage.year_eligible[i]) ||
                  valid > eligible ||
                  values.some((value) => (value === null) !== (valid === 0)),
              ),
            ),
        )
      );
    })
  )
    throw new Error(
      "Historical panel metadata or denominators are inconsistent.",
    );
  return data;
}

export function validatePeerValues(
  raw: unknown,
  manifest: HistoricalManifest,
  financial: Manifest,
  index: BrowseIndex,
) {
  const positions = validateMeasures(manifest, financial);
  const readings = z
    .array(z.array(numberValue).length(positions.length))
    .length(manifest.report_count)
    .parse(raw);
  if (
    readings.some((row, i) =>
      row.some((value, j) => {
        const indicator = financial.indicators[positions[j]!]!;
        return (
          (value !== null) !== hasMeasure(index.reports[i]!, positions[j]!) ||
          (value !== null &&
            (["beds", "days", "discharges"].includes(indicator.unit)
              ? typeof value !== "number"
              : typeof value !== "string"))
        );
      }),
    )
  )
    throw new Error(
      "Historical peer measurements differ from the financial inventory.",
    );
  return readings;
}
