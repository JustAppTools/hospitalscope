import { csvCell } from "../data/csv";
import type { Detail, Manifest, Scalar } from "./dataset";

export const projectDocs =
  "https://github.com/JustAppTools/hospitalscope/blob/main/docs";
const metadataFields = [
  "ccn",
  "report_number",
  "observation_id",
  "source_record_ordinal",
  "cohort",
  "fiscal_start",
  "fiscal_end",
  "duration_days",
  "period_class",
  "provider_name",
  "street",
  "city",
  "state",
  "zip",
  "facility_class",
  "provider_type",
  "control",
  "rurality",
  "descriptive_eligible",
  "quality_flags",
  "history_flags",
  "source_edition",
  "source_url",
  "source_sha256",
  "source_period_start",
  "source_period_end",
] as const;
const identityAliases: Partial<
  Record<(typeof metadataFields)[number], keyof Manifest["identity_columns"]>
> = {
  provider_name: "name",
  fiscal_start: "period_start",
  fiscal_end: "period_end",
  facility_class: "ccn_facility_type",
  rurality: "rural_urban",
};

function reportMetadata(detail: Detail, manifest: Manifest) {
  const { report, street, zip, type } = detail;
  const source = manifest.sources[report.cohort - 2020]!;
  return {
    ccn: report.ccn,
    report_number: report.number,
    observation_id: `cms-cost-report:${source.edition}:${report.number}:${report.ordinal}`,
    source_record_ordinal: report.ordinal,
    cohort: report.cohort,
    fiscal_start: report.start,
    fiscal_end: report.end,
    duration_days: report.days,
    period_class: report.period,
    provider_name: report.name,
    street,
    city: report.city,
    state: manifest.scope,
    zip,
    facility_class: report.classification,
    provider_type: type,
    control: report.control,
    rurality: report.rurality,
    descriptive_eligible: report.eligible,
    quality_flags: report.flags,
    history_flags: report.history,
    source_edition: source.edition,
    source_url: source.url,
    source_sha256: source.sha256,
    source_period_start: source.period[0],
    source_period_end: source.period[1],
  };
}

export function exactNumericCell(value: Scalar | null) {
  const raw = value === null ? "" : String(value);
  return /^-?[0-9]+(?:\.[0-9]+)?$/.test(raw) ? raw : csvCell(raw);
}

export function exportData(
  manifest: Manifest,
  reports: Detail[],
  format: "json" | "csv",
): string {
  const metadata = {
    dataset_version: manifest.version,
    snapshot: manifest.snapshot,
    indicator_catalog_version: manifest.catalog_version,
    source_organization: manifest.organization,
    source_title: manifest.title,
    source_dictionary: manifest.dictionary_url,
    source_methodology: manifest.methodology_url,
    project_methodology: `${projectDocs}/COST_REPORT_METHODOLOGY.md`,
  };
  if (format === "json")
    return JSON.stringify({
      ...metadata,
      sources: manifest.sources,
      identity_columns: manifest.identity_columns,
      indicator_definitions: manifest.indicators,
      reports: reports.map((detail) => ({
        ...reportMetadata(detail, manifest),
        measurements: Object.fromEntries(
          manifest.indicators.map(({ id }, i) => [id, detail.values[i]]),
        ),
      })),
    });

  const measureFields = manifest.indicators.flatMap((item) => {
    const definition =
      "column" in item
        ? `${item.column} [${item.worksheet}]`
        : `${item.numerator} / (${item.denominator.join(" + ")})${item.unit === "percent" ? " × 100" : ""}`;
    return [
      `${item.id} value [${item.unit}; ${item.scope}; ${definition}]`,
      `${item.id} state`,
      `${item.id} reason`,
      `${item.id} source_text`,
    ];
  });
  const header = [
    ...Object.keys(metadata),
    ...metadataFields.map((field) => {
      const source =
        manifest.identity_columns[
          identityAliases[field] ??
            (field as keyof Manifest["identity_columns"])
        ];
      return source ? `${field} [${source}]` : field;
    }),
    ...measureFields,
  ]
    .map(csvCell)
    .join(",");
  const shared = Object.values(metadata).map(csvCell).join(",");
  const lines = reports.map((detail) => {
    const row = reportMetadata(detail, manifest);
    const measurements = detail.values.flatMap((value) => [
      exactNumericCell(value.value),
      csvCell(value.state),
      csvCell(value.reason),
      csvCell(value.raw),
    ]);
    return [
      shared,
      ...metadataFields.map((field) => csvCell(row[field])),
      ...measurements,
    ].join(",");
  });
  return [header, ...lines].join("\r\n");
}

export function downloadExport(
  contents: string,
  filename: string,
  format: "json" | "csv",
) {
  const href = URL.createObjectURL(
    new Blob([contents], {
      type: format === "json" ? "application/json" : "text/csv;charset=utf-8",
    }),
  );
  const link = document.createElement("a");
  link.href = href;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(href), 1000);
}
