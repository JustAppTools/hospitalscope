import { useCallback, useMemo } from "react";
import { csvCell } from "../data/csv";
import type {
  BrowseIndex,
  Indicator,
  Manifest,
  Report,
  Scalar,
} from "./dataset";
import { hasMeasure } from "./dataset";
import { countBy } from "./exploration";
import { ResourceMessage } from "./FinControls";
import { downloadExport, exactNumericCell, projectDocs } from "./exports";
import { loadOverview } from "./load";
import {
  flagLabel,
  formatValue,
  indicatorLabel,
  periodLabels,
  quantiles,
} from "./measures";
import { Scope } from "./ReportViews";
import { useResource } from "./useResource";

function SummaryExports({
  kind,
  manifest,
  selected,
  eligible,
  providers,
  filters,
  metrics,
}: {
  kind: string;
  manifest: Manifest;
  selected: number;
  eligible: number;
  providers: number;
  filters: Record<string, string>;
  metrics: { item: Indicator; count: number; percentiles: (Scalar | null)[] }[];
}) {
  function download(format: "csv" | "json") {
    const metadata = {
      dataset_version: manifest.version,
      snapshot: manifest.snapshot,
      source: manifest.organization,
      source_catalog: manifest.catalog_url,
      methodology: `${projectDocs}/COST_REPORT_METHODOLOGY.md`,
      statistic:
        "Report-weighted nearest rank, excluding unavailable measurements",
      filters,
      selected_reports: selected,
      selected_ccns: providers,
      eligible_reports: eligible,
    };
    const observations = metrics.map(({ item, count, percentiles }) => ({
      definition: item,
      valid_reports: count,
      p10: percentiles[0] ?? null,
      p50: percentiles[1] ?? null,
      p90: percentiles[2] ?? null,
    }));
    const metadataWithSources = { ...metadata, sources: manifest.sources };
    const header = [
      ...Object.keys(metadataWithSources),
      "indicator_definition",
      "valid_reports",
      "p10",
      "p50",
      "p90",
    ];
    const content =
      format === "json"
        ? JSON.stringify({ ...metadataWithSources, indicators: observations })
        : [
            header.map(csvCell).join(","),
            ...observations.map((row) =>
              [
                ...Object.values(metadataWithSources).map(csvCell),
                csvCell(row.definition),
                String(row.valid_reports),
                ...[row.p10, row.p50, row.p90].map(exactNumericCell),
              ].join(","),
            ),
          ].join("\r\n");
    downloadExport(
      content,
      `hospitalscope-${kind}-summary-v${manifest.version}.${format}`,
      format,
    );
  }
  return (
    <div className="fin-export-row">
      <strong>Export selected indicator summaries</strong>
      <div className="fin-actions">
        <button
          type="button"
          className="fin-button fin-small"
          onClick={() => download("csv")}
        >
          Summary CSV
        </button>
        <button
          type="button"
          className="fin-button fin-small"
          onClick={() => download("json")}
        >
          Summary JSON
        </button>
      </div>
    </div>
  );
}

function Breakdown({
  title,
  rows,
  total,
}: {
  title: string;
  rows: [string, number][];
  total: number;
}) {
  return (
    <section>
      <h3>{title}</h3>
      <table className="fin-table fin-counts">
        <thead>
          <tr>
            <th scope="col">Group</th>
            <th scope="col">Reports / selected</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, n]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>
                {n.toLocaleString()} / {total.toLocaleString()}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p>No observations in this group.</p>}
    </section>
  );
}

export function Overview({
  kind,
  manifest,
  index,
  reports,
  filters,
}: {
  kind: "financial" | "operational";
  manifest: Manifest;
  index: BrowseIndex;
  reports: Report[];
  filters: Record<string, string>;
}) {
  const load = useCallback(
    (signal: AbortSignal) => loadOverview(manifest, index, signal),
    [manifest, index],
  );
  const { value, error, retry } = useResource(load);
  const eligible = useMemo(
    () => reports.filter((report) => report.eligible),
    [reports],
  );
  const metrics = useMemo(() => {
    const keys =
      kind === "financial"
        ? manifest.financial_overview
        : manifest.operational_overview;
    const offset =
      kind === "financial" ? 0 : manifest.financial_overview.length;
    if (!value) return [];
    return keys.map((id, i) => {
      const item = manifest.indicators.find(
        (definition) => definition.id === id,
      )!;
      const values = eligible.flatMap((report): Scalar[] => {
        const observation = value[report.index]![offset + i];
        return observation == null ? [] : [observation];
      });
      return { item, count: values.length, percentiles: quantiles(values) };
    });
  }, [eligible, kind, manifest, value]);
  const operation = kind === "operational";
  const providers = new Set(reports.map(({ ccn }) => ccn)).size;
  return (
    <section className="panel fin-box" aria-labelledby="finance-view-title">
      <h2 id="finance-view-title" tabIndex={-1}>
        {operation ? "Operational" : "Financial"} overview
      </h2>
      <p>
        {reports.length.toLocaleString()} selected reports from{" "}
        {providers.toLocaleString()} CCNs. The distribution denominator starts
        with {eligible.length.toLocaleString()} eligible annual-length
        observations and excludes unavailable values indicator by indicator.
      </p>
      <p className="fin-note">
        {operation
          ? "Period-end beds, utilization, labor and occupancy proxies retain their original CMS worksheet scope. Occupancy uses reported bed days. Days per discharge is a ratio of report totals."
          : "Reported amounts are nominal U.S. dollars. Distributions weight each eligible report observation equally. Overlapping, conflicting and wholly out-of-cohort periods are excluded from annual-length summaries."}
      </p>
      <div className="fin-breakdowns">
        <Breakdown
          title="CMS cohort"
          rows={countBy(reports, ({ cohort }) => String(cohort))}
          total={reports.length}
        />
        <Breakdown
          title="Fiscal duration"
          rows={countBy(reports, ({ period }) => periodLabels[period])}
          total={reports.length}
        />
      </div>
      <h3>Indicator distributions</h3>
      <p className="fin-note">
        Percentiles use nearest-rank observed values. Each row shows its valid
        count and the eligible denominator. Use a provider profile to inspect
        source cells and formulas.
      </p>
      {value && (
        <SummaryExports
          kind={kind}
          manifest={manifest}
          selected={reports.length}
          eligible={eligible.length}
          providers={providers}
          filters={filters}
          metrics={metrics}
        />
      )}
      {!value ? (
        <ResourceMessage
          loading="Loading verified indicator data…"
          error={error}
          retry={retry}
        />
      ) : (
        <div
          className="fin-table-wrap"
          tabIndex={0}
          role="region"
          aria-label="Descriptive indicator distributions"
        >
          <table className="fin-table fin-distributions">
            <thead>
              <tr>
                <th scope="col">Indicator and scope</th>
                <th scope="col">Valid / eligible</th>
                <th scope="col">10th percentile</th>
                <th scope="col">Median</th>
                <th scope="col">90th percentile</th>
              </tr>
            </thead>
            <tbody>
              {metrics.map(({ item, count, percentiles }) => (
                <tr key={item.id}>
                  <th scope="row">
                    {indicatorLabel(item)}
                    <small>
                      <Scope item={item} />
                    </small>
                  </th>
                  <td>
                    {count.toLocaleString()} /{" "}
                    {eligible.length.toLocaleString()}
                  </td>
                  {percentiles.map((entry, i) => (
                    <td className="fin-value" key={i}>
                      {formatValue(entry, item.unit)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export function DataQuality({
  manifest,
  reports,
}: {
  manifest: Manifest;
  reports: Report[];
}) {
  const [reportFlags, historyFlags] = [
    countBy(reports, ({ flags }) => flags),
    countBy(reports, ({ history }) => history),
  ].map((entries) =>
    entries.map(([flag, count]): [string, number] => [flagLabel(flag), count]),
  );
  const unusual = reports.filter(
    ({ period }) => period !== "annual_length",
  ).length;
  const invalid = reports.filter((report) => report.invalid > 0).length;
  return (
    <section className="panel fin-box" aria-labelledby="finance-view-title">
      <h2 id="finance-view-title" tabIndex={-1}>
        Data quality
      </h2>
      <p>
        {reports.length.toLocaleString()} selected reports.{" "}
        {unusual.toLocaleString()} have a nonannual fiscal period and{" "}
        {invalid.toLocaleString()} have one or more invalid derived inputs.
      </p>
      <p className="fin-note">
        Flags identify source discrepancies, unusual but possible values and
        conditions that limit comparison. A report can have several flags. CMS
        administrative cost reports have not been independently audited by
        HospitalScope.
      </p>
      <div className="fin-breakdowns">
        <Breakdown
          title="Report review flags"
          rows={reportFlags!}
          total={reports.length}
        />
        <Breakdown
          title="Historical comparability flags"
          rows={historyFlags!}
          total={reports.length}
        />
      </div>
      <h3>Measurement availability</h3>
      <p className="fin-note">
        Unavailability includes missing and invalid observations. Zero is an
        available measurement. Report profiles show specific states and reasons.
      </p>
      <div
        className="fin-table-wrap"
        tabIndex={0}
        role="region"
        aria-label="Availability by indicator"
      >
        <table className="fin-table">
          <thead>
            <tr>
              <th scope="col">Indicator</th>
              <th scope="col">Available reports</th>
              <th scope="col">Unavailable reports</th>
              <th scope="col">Selected reports</th>
            </tr>
          </thead>
          <tbody>
            {manifest.indicators.map((item, i) => {
              const available = reports.filter((report) =>
                hasMeasure(report, i),
              ).length;
              return (
                <tr key={item.id}>
                  <th scope="row">
                    {indicatorLabel(item)}
                    <small>
                      <Scope item={item} />
                    </small>
                  </th>
                  <td>{available}</td>
                  <td>{reports.length - available}</td>
                  <td>{reports.length}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
