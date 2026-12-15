import type { Indicator, Manifest, Report, Scalar } from "../dataset";
import { csvCell } from "../../data/csv";
import { downloadExport, exactNumericCell, projectDocs } from "../exports";
import type { HistoricalManifest } from "./schema";

export function reportFields(report: Report, financial: Manifest) {
  const source = financial.sources[report.cohort - 2020]!;
  return {
    ccn: report.ccn,
    provider: report.name,
    reported_state: report.reportedState ?? financial.scope,
    report_number: report.number,
    observation_id: `cms-cost-report:${source.edition}:${report.number}:${report.ordinal}`,
    fiscal_start: report.start,
    fiscal_end: report.end,
    fiscal_days: report.days,
    fiscal_type: report.period,
    cms_cohort: report.cohort,
    source_release: source.edition,
    source_url: source.url,
    source_sha256: source.sha256,
    source_record: report.ordinal,
    report_flags: report.flags,
    history_flags: report.history,
  };
}

export function researchMetadata(
  manifest: HistoricalManifest,
  indicator: Indicator,
) {
  return {
    version: manifest.version,
    approved_finance_manifest: manifest.financial_release_sha256,
    protocol_sha256: manifest.protocol_sha256,
    sources: manifest.sources,
    indicator,
    protocol: `${projectDocs}/PHASE_5C_PROTOCOL.md`,
  };
}

export function HistoryDownloads({
  name,
  metadata,
  rows,
  numeric = [],
}: {
  name: string;
  metadata: Record<string, unknown>;
  rows: Record<string, unknown>[];
  numeric?: string[];
}) {
  function download(format: "csv" | "json") {
    const columns = [...new Set(rows.flatMap((row) => Object.keys(row)))];
    const numbers = new Set(numeric);
    const content =
      format === "json"
        ? JSON.stringify({ ...metadata, rows })
        : [
            [...Object.keys(metadata), ...columns].map(csvCell).join(","),
            ...rows.map((row) =>
              [
                ...Object.values(metadata).map(csvCell),
                ...columns.map((key) =>
                  numbers.has(key)
                    ? exactNumericCell((row[key] ?? null) as Scalar | null)
                    : csvCell(row[key]),
                ),
              ].join(","),
            ),
          ].join("\r\n");
    downloadExport(content, `hospitalscope-${name}.${format}`, format);
  }
  return (
    <div className="fin-actions">
      <button
        type="button"
        className="fin-button"
        onClick={() => download("csv")}
        disabled={!rows.length}
      >
        Export {name} CSV
      </button>
      <button
        type="button"
        className="fin-button"
        onClick={() => download("json")}
        disabled={!rows.length}
      >
        Export {name} JSON
      </button>
    </div>
  );
}
