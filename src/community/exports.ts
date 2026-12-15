import { csvCell } from "../data/csv";
import {
  downloadExport,
  exactNumericCell,
  exportData,
} from "../finance/exports";
import type { PopulationManifest } from "../population/dataset";
import { numeric } from "../population/measures";
import type { Analysis, AreaResult } from "./analytics";
import type { Configuration } from "./configuration";
import type { InstitutionalEvidence, ResearchRelease } from "./load";
import { protocol } from "./protocol";

export { downloadExport };

export function researchExport(
  configuration: Configuration,
  analysis: Analysis,
  manifest: PopulationManifest,
  evidence: InstitutionalEvidence,
  format: "json" | "csv",
  manifests: Awaited<ReturnType<ResearchRelease["resolve"]>>["manifests"] = [],
) {
  const provider = evidence?.provider ?? null;
  const finance = evidence?.finance ?? null;
  if (format === "json")
    return JSON.stringify(
      {
        configuration,
        populationReleaseVersion: manifest.version,
        sources: manifest.sources,
        ...(configuration.schemaVersion === 2
          ? {
              stateSources: manifests.map((entry) => ({
                state: entry.state,
                name: entry.name,
                snapshot: entry.manifest.snapshot_sha256,
                sources: entry.manifest.sources,
              })),
            }
          : {}),
        attribution: manifest.attribution,
        methods: protocol.methods,
        analysis,
        institutionalContext: {
          provider,
          finance: finance
            ? (JSON.parse(
                exportData(finance.manifest, [finance.detail], "json"),
              ) as unknown)
            : null,
          limitation:
            "Institutional records have separate scopes and periods. The study geography does not establish a service population.",
        },
      },
      null,
      2,
    );

  const base = {
    protocol_version: configuration.protocolVersion,
    protocol_sha256: configuration.protocolSha256,
    population_release_version: manifest.version,
    population_release_sha256:
      configuration.schemaVersion === 1
        ? configuration.releases.population
        : "",
    pilot_coverage_sha256:
      configuration.schemaVersion === 2
        ? configuration.pilotCoverageSha256
        : "",
    source_id: "",
    source_title: "",
    source_url: "",
    source_period: "",
    geographic_vintage: "",
    record_type: "",
    area: "",
    geographic_ids: [] as string[],
    member_count: null as number | null,
    covered_members: null as number | null,
    margin_members: null as number | null,
    indicator: "",
    statistical_universe: "",
    unit: "",
    estimate: null as string | number | null,
    estimate_state: "",
    estimate_annotation: null as unknown,
    margin_90: null as number | null,
    margin_annotation: null as unknown,
    interval_90: null as unknown,
    numerator: null as unknown,
    denominator: null as unknown,
    reference_estimate: null as unknown,
    reference_numerator: null as unknown,
    reference_denominator: null as unknown,
    reference_margin_90: null as unknown,
    reference_interval_90: null as unknown,
    difference: null as number | null,
    rate_ratio: null as number | null,
    difference_unit: "",
    overlap: "",
    method: "",
    limitation: "",
    ccn: "",
    observation_id: "",
    report_number: "",
    evidence: null as unknown,
  };
  const rows: (typeof base)[] = [];

  function addArea(area: AreaResult, kind: string) {
    area.measures.forEach((item) => {
      const source = manifest.sources[item.source];
      const estimate = numeric(item.value);
      rows.push({
        ...base,
        source_id: item.supportingSource
          ? `${item.source} + ${item.supportingSource}`
          : item.source,
        source_title: source.title,
        source_url: source.documentation_url,
        source_period: item.period,
        geographic_vintage: String(item.vintage),
        record_type: kind,
        area: area.label,
        geographic_ids: area.ids,
        member_count: item.count,
        covered_members: item.coverage,
        margin_members: item.marginCoverage,
        indicator: item.definition.key,
        statistical_universe: item.universe,
        unit: item.unit,
        estimate,
        estimate_state: estimate === null ? "unavailable" : "available",
        estimate_annotation:
          typeof item.value[0] === "number" ? null : item.value[0],
        margin_90: typeof item.value[1] === "number" ? item.value[1] : null,
        margin_annotation:
          typeof item.value[1] === "number" ? null : item.value[1],
        interval_90: item.interval,
        numerator: item.numerator,
        denominator: item.denominator,
        method: item.method,
        limitation: item.exclusion ?? "",
        evidence: item.definition,
      });
    });
  }

  addArea(analysis.study, "study");
  analysis.raw.forEach((area) => addArea(area, "geography"));
  analysis.references.forEach((area) => {
    addArea(area, "reference");
    area.comparisons.forEach((comparison, i) => {
      const reference = area.measures[i]!;
      const study = analysis.study.measures[i]!;
      const source = manifest.sources[study.source];
      rows.push({
        ...base,
        source_id: study.source,
        source_title: source.title,
        source_url: source.documentation_url,
        source_period: study.period,
        geographic_vintage: String(study.vintage),
        record_type: "comparison",
        area: `${analysis.study.label} / ${area.label}`,
        geographic_ids: analysis.study.ids,
        indicator: comparison.indicator,
        statistical_universe: study.universe,
        unit: study.unit,
        estimate: numeric(study.value),
        margin_90: typeof study.value[1] === "number" ? study.value[1] : null,
        numerator: study.numerator,
        denominator: study.denominator,
        interval_90: study.interval,
        reference_estimate: reference.value[0],
        reference_numerator: reference.numerator,
        reference_denominator: reference.denominator,
        reference_margin_90: reference.value[1],
        reference_interval_90: reference.interval,
        difference: comparison.difference,
        difference_unit: comparison.unit,
        rate_ratio: comparison.rateRatio,
        overlap: area.overlaps ? "overlapping" : "disjoint",
        method: comparison.inference,
        limitation: comparison.reason ?? protocol.methods.comparisons,
        evidence: {
          reference_ids: area.ids,
          study_definition: study.definition,
        },
      });
    });
  });
  if (provider)
    rows.push({
      ...base,
      record_type: "cms_provider",
      ccn: provider.observation.provider_id,
      observation_id: provider.observation.id,
      source_id: provider.source.id,
      source_title: provider.source.title,
      source_url: provider.source.data_url,
      source_period: provider.source.as_of,
      evidence: provider,
    });
  if (finance) {
    const { detail, manifest: release } = finance;
    const source = release.sources[detail.report.cohort - 2020]!;
    detail.values.forEach((entry, index) => {
      const definition = release.indicators[index]!;
      rows.push({
        ...base,
        record_type: "cms_cost_report",
        ccn: detail.report.ccn,
        observation_id: detail.report.id,
        report_number: detail.report.number,
        source_id: source.edition,
        source_title: release.title,
        source_url: source.url,
        source_period: `${detail.report.start} to ${detail.report.end}`,
        indicator: definition.id,
        unit: definition.unit,
        estimate: entry.value,
        estimate_state: entry.state,
        method:
          "worksheet" in definition
            ? definition.worksheet
            : definition.interpretation,
        limitation: entry.reason ?? "",
        evidence: {
          definition,
          source,
          raw: entry.raw,
          finance_manifest_sha256: configuration.releases.finance,
        },
      });
    });
  }
  rows.push({ ...base, record_type: "configuration", evidence: configuration });
  const keys = Object.keys(base) as (keyof typeof base)[];
  return [
    keys.map(csvCell).join(","),
    ...rows.map((row) =>
      keys
        .map((key) => {
          const value = row[key];
          if (typeof value === "number") return String(value);
          return key === "estimate"
            ? exactNumericCell(row.estimate)
            : csvCell(value);
        })
        .join(","),
    ),
  ].join("\r\n");
}
