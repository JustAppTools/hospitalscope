import { fieldProvenance, METHOD_URL, releaseManifest } from "./dataset";
import type { Directory, FieldName, Observation } from "./dataset";
import {
  fieldLabels,
  observationField,
  summarizeDirectory,
} from "./exploration";

const fields = Object.keys(fieldLabels) as FieldName[];
export type Scope = "filtered" | "all";

export function makeProviderExport(
  directory: Directory,
  observations: Observation[],
  scope: Scope,
) {
  return {
    schema_version: directory.schemaVersion,
    unit: "provider_observation" as const,
    scope,
    observation_count: observations.length,
    distinct_provider_ids: summarizeDirectory(observations).unique,
    directory_sha256: releaseManifest.sha256,
    attribution: directory.attribution,
    methodology: METHOD_URL,
    sources: directory.sources,
    observations: observations.map((row) => {
      const source = directory.sources[row.source];
      return {
        observation_id: row.id,
        source_id: row.source,
        record_number: row.ordinal,
        fields: Object.fromEntries(
          fields.map((field) => [
            field,
            {
              ...(field === "reporting_period"
                ? {
                    state: "known",
                    value: source.reporting_period ?? {
                      published_on: source.published_on,
                    },
                  }
                : observationField(row, field)),
              provenance: fieldProvenance(source, row, field),
            },
          ]),
        ),
      };
    }),
  };
}

export function csvCell(value: unknown): string {
  let displayed =
    value == null
      ? ""
      : typeof value === "object"
        ? JSON.stringify(value)
        : String(value);
  // Keep untrusted cells as text even when whitespace or format characters hide a formula prefix.
  if (
    /^[\p{White_Space}\p{Cc}\p{Cf}]*[=+\-@＝＋－＠]/u.test(displayed) ||
    /^[\t\r\n]/.test(displayed)
  )
    displayed = `'${displayed}`;
  return `"${displayed.replaceAll('"', '""')}"`;
}

export function providerCsv(
  data: ReturnType<typeof makeProviderExport>,
): string {
  const header = [
    "unit",
    "scope",
    "observation_count",
    "distinct_provider_ids",
    "directory_sha256",
    "observation_id",
    "source_id",
    "source_release",
    "source_version_id",
    "source_sha256",
    "source_csv_url",
    "record_number",
    "attribution",
    "methodology",
    "source_columns",
    ...fields.flatMap((field) => [field, `${field}_state`]),
  ];
  const rows = data.observations.map((row) => {
    const source = data.sources[row.source_id];
    return [
      data.unit,
      data.scope,
      data.observation_count,
      data.distinct_provider_ids,
      data.directory_sha256,
      row.observation_id,
      row.source_id,
      source.release,
      source.version_id,
      source.sha256,
      source.data_url,
      row.record_number,
      data.attribution,
      data.methodology,
      source.columns,
      ...fields.flatMap((field) => [
        row.fields[field]?.value,
        row.fields[field]?.state,
      ]),
    ];
  });
  return (
    [header, ...rows].map((row) => row.map(csvCell).join(",")).join("\r\n") +
    "\r\n"
  );
}
