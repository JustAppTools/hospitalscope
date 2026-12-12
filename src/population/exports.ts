import { csvCell } from "../data/csv";
import type { Indicator, PopulationManifest, Profile } from "./dataset";
import { density, getObservation, unitOf } from "./measures";
import pin from "./release-pin.json" with { type: "json" };

export function populationExport(
  manifest: PopulationManifest,
  profiles: Profile[],
  scope: string,
  only?: Indicator,
) {
  const indicators = only ? [only] : [...manifest.indicators, density];
  return {
    scope,
    version: manifest.version,
    release_sha256: pin.sha256,
    snapshot_sha256: manifest.snapshot_sha256,
    attribution: manifest.attribution,
    methodology: manifest.methodology,
    confidence_level: manifest.confidence_level,
    sources: manifest.sources,
    observations: profiles.map((profile) => {
      const [
        geoid,
        name,
        landM2,
        [censusName, censusLandM2, population, groupQuarters, record],
      ] = profile;
      return {
        geoid,
        name,
        geography_vintage: 2024,
        land_m2: landM2,
        acs: indicators.map((definition) => {
          const [value, denominator, percentage, percentageMoeMethod] =
            getObservation(profile, manifest, definition);
          return {
            definition,
            value,
            denominator,
            percentage,
            unit: unitOf(definition),
            method:
              definition.key === "density"
                ? "divide_population_and_margin_by_land_area"
                : definition.numerator.length === 1
                  ? "published"
                  : "approximate_sum",
            percentage_moe_method: percentageMoeMethod,
            source_key:
              geoid.length === 2
                ? `0400000US${geoid}`
                : geoid.length === 5
                  ? `0500000US${geoid}`
                  : `1400000US${geoid}`,
          };
        }),
        ...(only
          ? {}
          : {
              census: {
                name: censusName,
                vintage: 2020,
                land_m2: censusLandM2,
                population,
                group_quarters_population: groupQuarters,
                logical_record: record,
              },
            }),
      };
    }),
  };
}

export function populationCsv(data: ReturnType<typeof populationExport>) {
  const columns = [
    "scope",
    "version",
    "release_sha256",
    "snapshot_sha256",
    "geoid",
    "name",
    "vintage",
    "product",
    "period_start",
    "period_end",
    "indicator",
    "label",
    "table",
    "statistical_universe",
    "denominator_universe",
    "unit",
    "value",
    "moe",
    "denominator",
    "denominator_moe",
    "percentage",
    "percentage_moe",
    "source_variables",
    "denominator_variables",
    "source_file",
    "source_sha256",
    "source_record",
    "method",
    "percentage_moe_method",
    "land_m2",
    "confidence_level",
    "attribution",
    "methodology",
  ];
  const lines: unknown[][] = [columns];
  for (const record of data.observations) {
    const prefix = [
      data.scope,
      data.version,
      data.release_sha256,
      data.snapshot_sha256,
      record.geoid,
    ];
    const { acs2024: acs, pl2020: pl } = data.sources;
    for (const row of record.acs) {
      const source = acs.files.find(
        (pin) => pin.filename === row.definition.artifact,
      );
      lines.push([
        ...prefix,
        record.name,
        record.geography_vintage,
        acs.title,
        acs.period_start,
        acs.period_end,
        row.definition.key,
        row.definition.label,
        row.definition.table,
        row.definition.table_universe,
        row.definition.denominator_universe,
        row.unit,
        ...row.value,
        row.denominator?.[0],
        row.denominator?.[1],
        row.percentage?.[0],
        row.percentage?.[1],
        row.definition.numerator,
        row.definition.denominator,
        source?.filename,
        source?.sha256,
        row.source_key,
        row.method,
        row.percentage_moe_method,
        record.land_m2,
        data.confidence_level,
        data.attribution,
        data.methodology,
      ]);
    }
    if (record.census) {
      const { census } = record;
      for (const [table, title, value, variable, universe] of [
        [
          "P1",
          "Total resident population",
          census.population,
          "P1_001N",
          "Total population",
        ],
        [
          "P5",
          "Group quarters population",
          census.group_quarters_population,
          "P5_001N",
          "Population in group quarters",
        ],
      ]) {
        const source = pl.files[0];
        lines.push([
          ...prefix,
          census.name,
          census.vintage,
          pl.title,
          pl.period_start,
          pl.period_end,
          variable,
          title,
          table,
          universe,
          null,
          "people",
          value,
          null,
          null,
          null,
          null,
          null,
          [variable],
          [],
          source?.filename,
          source?.sha256,
          census.logical_record,
          "published",
          null,
          census.land_m2,
          null,
          data.attribution,
          data.methodology,
        ]);
      }
    }
  }
  return lines.map((row) => row.map(csvCell).join(",")).join("\r\n") + "\r\n";
}

export function downloadPopulation(
  data: ReturnType<typeof populationExport>,
  format: "json" | "csv",
) {
  const content =
    format === "json"
      ? JSON.stringify(data, null, 2) + "\n"
      : populationCsv(data);
  const url = URL.createObjectURL(
    new Blob([content], {
      type: format === "csv" ? "text/csv;charset=utf-8" : "application/json",
    }),
  );
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `hospitalscope-population-${data.scope}.${format}`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1_000);
}
