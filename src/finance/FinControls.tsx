import { Download, RotateCcw, Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Detail, Manifest, Report } from "./dataset";
import { defaultFilters } from "./exploration";
import type { Filters } from "./exploration";
import { downloadExport, exportData } from "./exports";
import {
  categoryLabel,
  controlLabels,
  facilityLabels,
  flagLabel,
  indicatorLabel,
  periodLabels,
  ruralLabels,
} from "./measures";

export function ResourceMessage({
  loading,
  error,
  retry,
}: {
  loading: string;
  error: string | undefined;
  retry: () => void;
}) {
  return (
    <div className="panel fin-box">
      {error ? (
        <>
          <p role="alert">{error}</p>
          <button className="fin-button" type="button" onClick={retry}>
            Retry
          </button>
        </>
      ) : (
        <p role="status">{loading}</p>
      )}
    </div>
  );
}

type Option = [string, string];
const categories = (
  reports: Report[],
  field: "classification" | "control" | "rurality",
  labels: Record<string, string>,
): Option[] =>
  [...new Set(reports.map((report) => report[field]))]
    .sort()
    .filter(Boolean)
    .map((code) => [code, categoryLabel(labels, code)]);

export function FilterPanel({
  filters,
  set,
  reports,
  manifest,
}: {
  filters: Filters;
  set: (filters: Filters) => void;
  reports: Report[];
  manifest: Manifest;
}) {
  const sourceFlags = [
    ...new Set(reports.flatMap((report) => report.flags)),
  ].sort();
  function select(
    key: keyof Filters,
    label: string,
    options: Option[],
    any = "Any",
  ) {
    return (
      <div className="fin-filter-control" key={key}>
        <label htmlFor={`finance-filter-${key}`}>{label}</label>
        <select
          id={`finance-filter-${key}`}
          value={filters[key]}
          onChange={(event) => set({ ...filters, [key]: event.target.value })}
        >
          {any && <option value="">{any}</option>}
          {options.map(([value, title]) => (
            <option key={value} value={value}>
              {title}
            </option>
          ))}
        </select>
      </div>
    );
  }
  return (
    <section
      className="panel fin-box fin-filters"
      aria-labelledby="finance-filter-heading"
    >
      <div className="fin-heading-row">
        <h2 id="finance-filter-heading">Search and filter</h2>
        <button
          type="button"
          className="fin-button fin-small"
          onClick={() => set(defaultFilters)}
        >
          <RotateCcw size={15} /> Reset filters
        </button>
      </div>
      <label className="fin-search">
        <span>Provider name, CCN or city</span>
        <span className="fin-search-field">
          <Search size={17} aria-hidden="true" />
          <input
            type="search"
            value={filters.query}
            onChange={(event) => set({ ...filters, query: event.target.value })}
          />
        </span>
      </label>
      <details className="fin-filter-details">
        <summary>
          Report and provider filters{" "}
          {Object.entries(filters).filter(
            ([key, value]) =>
              key !== "query" && key !== "availability" && value,
          ).length > 0 && " (active)"}
        </summary>
        <div className="fin-filter-grid">
          {select(
            "cohort",
            "CMS cohort",
            manifest.sources.map(({ cohort }) => [
              String(cohort),
              String(cohort),
            ]),
          )}
          {select(
            "classification",
            "Reported facility class",
            categories(reports, "classification", facilityLabels),
          )}
          {select(
            "control",
            "Reported ownership or control",
            categories(reports, "control", controlLabels),
          )}
          {select(
            "rurality",
            "Reported rurality",
            categories(reports, "rurality", ruralLabels),
          )}
          {select("critical", "Critical access", [
            ["true", "Critical access"],
            ["false", "Other reported class"],
            ["unknown", "Unspecified"],
          ])}
          {select("beds", "Reported period-end bed scale", [
            ["small", "0–49 beds"],
            ["medium", "50–199 beds"],
            ["large", "200 or more beds"],
            ["unknown", "Unavailable"],
          ])}
          {select(
            "period",
            "Fiscal period duration",
            Object.entries(periodLabels),
          )}
          {select("teaching", "Approved teaching FTEs", [
            ["true", "Positive reported FTEs"],
            ["false", "Reported zero FTEs"],
            ["null", "Unavailable"],
          ])}
          {select("reports", "Matching reports per provider", [
            ["one", "One matching report"],
            ["multiple", "Multiple matching reports"],
          ])}
          {select("quality", "Data quality", [
            ["any", "Any report or history flag"],
            ["history", "Structural history flags"],
            ["invalid", "Invalid derived indicator"],
            ["missing_financial", "Any unavailable financial field"],
            ["missing_operational", "Any unavailable operational field"],
            ...sourceFlags.map((flag): Option => [flag, flagLabel(flag)]),
          ])}
          {select(
            "indicator",
            "Selected indicator",
            manifest.indicators.map((indicator, i) => [
              String(i),
              indicatorLabel(indicator),
            ]),
          )}
          {filters.indicator &&
            select(
              "availability",
              "Selected indicator availability",
              [
                ["present", "Available"],
                ["absent", "Unavailable"],
              ],
              "",
            )}
        </div>
        <p className="fin-note">
          All report filters must match the same observation. The report count
          filter applies to each CCN after report filtering. The selected cohort
          is descriptive.
        </p>
      </details>
    </section>
  );
}

export function ExportControls({
  manifest,
  scope,
  getReports,
  count,
}: {
  manifest: Manifest;
  scope: string;
  getReports: (signal: AbortSignal) => Promise<Detail[]>;
  count: number;
}) {
  const [state, setState] = useState("");
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);
  async function start(format: "csv" | "json") {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setState("Preparing download…");
    try {
      const reports = await getReports(controller.signal);
      if (controller.signal.aborted) return;
      downloadExport(
        exportData(manifest, reports, format),
        `hospitalscope-${scope}-v${manifest.version}.${format}`,
        format,
      );
      setState(`Download ready · ${reports.length.toLocaleString()} reports`);
    } catch (error) {
      if (!controller.signal.aborted)
        setState(
          error instanceof Error
            ? error.message
            : "Export failed. Choose an export format to retry.",
        );
    } finally {
      if (pending.current === controller) pending.current = null;
    }
  }
  return (
    <div className="fin-export">
      <div className="fin-actions">
        <button
          type="button"
          className="fin-button fin-small"
          disabled={!count || state === "Preparing download…"}
          onClick={() => void start("csv")}
        >
          <Download size={15} /> CSV
        </button>
        <button
          type="button"
          className="fin-button fin-small"
          disabled={!count || state === "Preparing download…"}
          onClick={() => void start("json")}
        >
          <Download size={15} /> JSON
        </button>
      </div>
      <span className="fin-note" role="status">
        {state}
      </span>
    </div>
  );
}
