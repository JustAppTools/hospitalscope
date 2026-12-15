import { useCallback, useState } from "react";
import { scopes, stateForPostal } from "../../pilot/scopes";
import type {
  BrowseIndex,
  Detail,
  Indicator,
  Manifest,
  Provider,
  Scalar,
} from "../dataset";
import { ResourceMessage } from "../FinControls";
import { loadHistory } from "../load";
import {
  flagLabel,
  formatValue,
  indicatorLabel,
  periodLabels,
  stateLabels,
} from "../measures";
import { useResource } from "../useResource";
import { applyFactor, periodFactor, reportChange } from "./analytics";
import { HistoryDownloads, reportFields, researchMetadata } from "./exports";
import { decisionLabels, HistoryFigure, transactionLabels } from "./figures";
import { loadHistoricalPanels } from "./load";
import type {
  HistoricalEvidence,
  HistoricalManifest,
  HistoricalPanels,
  Scale,
} from "./schema";

type DataProps = {
  historical: HistoricalManifest;
  financial: Manifest;
  index: BrowseIndex;
  provider: Provider | undefined;
  indicator: Indicator;
  treatment: Scale;
  column: number;
};

function PanelResults({
  historical,
  data,
  indicator,
  real,
  stateName,
}: {
  historical: HistoricalManifest;
  data: HistoricalPanels;
  indicator: Indicator;
  real: boolean;
  stateName: string;
}) {
  const [group, setGroup] = useState<"unbalanced" | "balanced">("unbalanced");
  const results = data.panels[indicator.id]!;
  const annual = (real ? results.real! : results.nominal)[group];
  const rows = annual.map(
    ([fiscal_year, eligible, valid, p10, p25, median, p75, p90]) => ({
      fiscal_year,
      eligible,
      valid,
      p10,
      p25,
      median,
      p75,
      p90,
    }),
  );
  return (
    <section className="history-section" aria-labelledby="history-panels">
      <h3 id="history-panels">{stateName} reporting panels</h3>
      <p className="fin-note">
        {data.coverage.all_cohorts} CCNs appear in all five CMS cohorts. The
        analytical window uses actual fiscal end years. It contains{" "}
        {data.coverage.unbalanced} CCNs with at least one eligible observation
        and {data.coverage.balanced} with a complete structurally comparable
        series.
      </p>
      <div className="history-field">
        <label htmlFor="history-panel-kind">Reporting panel</label>
        <select
          id="history-panel-kind"
          value={group}
          onChange={(event) =>
            setGroup(
              event.target.value === "balanced" ? "balanced" : "unbalanced",
            )
          }
        >
          <option value="unbalanced">Unbalanced annual panel</option>
          <option value="balanced">Structural balanced panel</option>
        </select>
      </div>
      <p className="fin-note">
        {group === "balanced"
          ? "Only CCNs with valid values for this indicator in every year enter its distributions. Structural screening leaves organizational continuity unresolved."
          : "Each fiscal year uses its own valid observations, with at most one report per CCN. A difference between year medians can reflect sample composition."}
      </p>
      <div
        className="fin-table-wrap"
        role="region"
        aria-label="Historical panel results"
        tabIndex={0}
      >
        <table className="fin-table">
          <thead>
            <tr>
              <th scope="col">Fiscal end year</th>
              <th scope="col">Valid / eligible CCNs</th>
              <th scope="col">25th percentile</th>
              <th scope="col">Median</th>
              <th scope="col">75th percentile</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.fiscal_year}>
                <th scope="row">{row.fiscal_year}</th>
                <td>
                  {row.valid} / {row.eligible}
                </td>
                {[row.p25, row.median, row.p75].map((value, i) => (
                  <td key={i} className="fin-value">
                    {formatValue(value, indicator.unit)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="fin-export-row">
        <strong>
          {indicatorLabel(indicator)} · {real ? "2024 dollars" : "Source units"}
        </strong>
        <HistoryDownloads
          name="panel"
          metadata={{
            ...researchMetadata(historical, indicator),
            group,
            valuation: real ? "CPI-U 2024 USD" : "original",
            coverage: data.coverage,
          }}
          rows={rows}
          numeric={["p10", "p25", "median", "p75", "p90"]}
        />
      </div>
    </section>
  );
}

function Series({
  historical,
  financial,
  index,
  provider,
  indicator,
  treatment,
  column,
  evidence,
  real,
}: DataProps & {
  provider: Provider;
  evidence: HistoricalEvidence;
  real: boolean;
}) {
  const history = useCallback(
    (signal: AbortSignal) => loadHistory(financial, provider, signal),
    [financial, provider],
  );
  const { value, error, retry } = useResource(history);
  if (!value)
    return (
      <ResourceMessage
        loading="Loading the verified provider history…"
        error={error}
        retry={retry}
      />
    );
  return (
    <SeriesContent
      {...{
        historical,
        financial,
        index,
        provider,
        indicator,
        treatment,
        column,
        evidence,
        real,
      }}
      details={value}
    />
  );
}

function SeriesContent({
  historical,
  financial,
  index,
  provider,
  indicator,
  treatment,
  column,
  evidence,
  real,
  details,
}: DataProps & {
  provider: Provider;
  evidence: HistoricalEvidence;
  real: boolean;
  details: Detail[];
}) {
  const events = evidence.events[provider.ccn] ?? [];
  const displayed = [...details].sort(
    (a, b) =>
      a.report.end.localeCompare(b.report.end) ||
      a.report.start.localeCompare(b.report.start),
  );
  const reportsByIndex = new Map(
    displayed.map((detail) => [detail.report.index, detail]),
  );
  const pairs = evidence.decisions.filter(([first]) =>
    reportsByIndex.has(first),
  );
  const price = (row: number) => {
    const [, , flow, stock] = evidence.periods[evidence.factor_index[row]!]!;
    return periodFactor([flow, stock], treatment);
  };
  const entries = displayed.map(({ report, values }) => {
    const measurement = values[column]!;
    return {
      report,
      measurement,
      nominal: measurement.value,
      real: applyFactor(measurement.value, price(report.index)),
      factor: price(report.index),
    };
  });
  const byIndex = new Map(entries.map((entry) => [entry.report.index, entry]));
  const compare = new Set<number>();
  const comparisonRows = pairs.map(
    ([first, second, status, reasons, transaction, original]) => {
      const earlier = byIndex.get(first)!;
      const later = byIndex.get(second)!;
      const eligible = status === "structural_only";
      const nominal = reportChange(
        eligible ? earlier.nominal : null,
        eligible ? later.nominal : null,
        indicator,
      );
      const constant = reportChange(
        eligible ? earlier.real : null,
        eligible ? later.real : null,
        indicator,
      );
      const valid =
        eligible && (real ? constant.absolute : nominal.absolute) !== null;
      if (valid) {
        compare.add(first);
        compare.add(second);
      }
      return {
        earlier: reportFields(index.reports[first]!, financial),
        later: reportFields(index.reports[second]!, financial),
        earlier_fiscal_end: earlier.report.end,
        later_fiscal_end: later.report.end,
        earlier_nominal: earlier.nominal,
        later_nominal: later.nominal,
        earlier_real: earlier.real,
        later_real: later.real,
        earlier_factor: earlier.factor,
        later_factor: later.factor,
        decision: status,
        reasons,
        transaction: transaction.map((i) => events[i]!),
        original_structural_candidate: original,
        eligible_metric_values: valid,
        absolute_nominal: nominal.absolute,
        absolute_real: constant.absolute,
        percent_nominal: nominal.percent,
        percent_real: constant.percent,
      };
    },
  );
  const years = historical.period_years.filter(
    (year) =>
      !provider.reports.some((report) => report.end.startsWith(String(year))),
  );
  const missingCohorts = historical.period_years.filter(
    (year) => !provider.reports.some((report) => report.cohort === year),
  );
  const points = entries.map((entry) => ({
    report: entry.report,
    value: real ? entry.real : entry.nominal,
    comparable: compare.has(entry.report.index),
  }));
  const metadata = {
    ...researchMetadata(historical, indicator),
    inflation_treatment: treatment,
    display: real ? "CPI-U 2024 USD" : "original",
    enrollment_transactions: events,
    absent_fiscal_end_years: years,
    absent_cms_cohorts: missingCohorts,
  };
  const deltaUnit =
    indicator.unit === "percent"
      ? "percentage points"
      : indicator.unit === "nominal_USD"
        ? "dollars"
        : indicator.unit === "ratio"
          ? "ratio units"
          : indicator.unit.replaceAll("_", " ");
  const formatDelta = (value: Scalar | null) =>
    indicator.unit === "percent" && value !== null
      ? `${formatValue(value, "ratio")} pp`
      : formatValue(value, indicator.unit);
  return (
    <section className="history-section" aria-labelledby="selected-series">
      <h3 id="selected-series">
        {indicatorLabel(indicator)} · {provider.ccn}
      </h3>
      <p className="fin-note">
        Fiscal years without observations in the study window:{" "}
        {years.length ? years.join(", ") : "none"}. CMS cohorts without
        observations:{" "}
        {missingCohorts.length ? missingCohorts.join(", ") : "none"}.
      </p>
      <HistoryFigure
        points={points}
        item={indicator}
        events={events}
        real={real}
      />
      {events.length > 0 && (
        <details className="history-evidence">
          <summary>
            Recorded CMS enrollment transactions ({events.length})
          </summary>
          <ul>
            {events.map(([date, type, role, occurrences]) => (
              <li key={`${date}-${type}-${role}`}>
                {date} · {transactionLabels[type]} · {role} ·{" "}
                {occurrences
                  .map(([edition, ordinal]) => `${edition}, record ${ordinal}`)
                  .join(" / ")}
              </li>
            ))}
          </ul>
        </details>
      )}
      <div
        className="fin-table-wrap"
        role="region"
        aria-label="Historical report observations"
        tabIndex={0}
      >
        <table className="fin-table">
          <thead>
            <tr>
              <th scope="col">Actual fiscal interval</th>
              <th scope="col">CMS report</th>
              <th scope="col">Original value</th>
              {treatment !== "original" && <th scope="col">2024 dollars</th>}
              <th scope="col">Availability and source status</th>
            </tr>
          </thead>
          <tbody>
            {entries.map(({ report, measurement, nominal, real }) => (
              <tr key={report.id}>
                <th scope="row">
                  {report.start} to {report.end}
                  <small>
                    {report.days} days · {periodLabels[report.period]}
                  </small>
                </th>
                <td>
                  {report.number}
                  <small>{report.cohort} cohort</small>
                </td>
                <td className="fin-value">
                  {formatValue(nominal, indicator.unit)}
                </td>
                {treatment !== "original" && (
                  <td className="fin-value">
                    {formatValue(real, indicator.unit)}
                  </td>
                )}
                <td>
                  {stateLabels[measurement.state]}
                  {measurement.reason && (
                    <small>{flagLabel(measurement.reason)}</small>
                  )}
                  {report.flags.length > 0 && (
                    <small>{report.flags.map(flagLabel).join(" · ")}</small>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="fin-export-row">
        <strong>Source observations</strong>
        <HistoryDownloads
          name="series"
          metadata={metadata}
          rows={entries.map(
            ({ report, measurement, nominal, real, factor }) => ({
              ...reportFields(report, financial),
              nominal,
              real,
              adjustment_factor: factor,
              availability: measurement.state,
              reason: measurement.reason,
            }),
          )}
          numeric={["nominal", "real"]}
        />
      </div>
      <h3>Paired changes</h3>
      <p className="fin-note">
        Absolute changes use {deltaUnit}. Ordinary percentages require a
        positive starting value and a nonnegative ending value. Structural
        comparability does not establish organizational continuity.
      </p>
      {comparisonRows.length ? (
        <div
          className="fin-table-wrap"
          role="region"
          aria-label="Historical pair decisions"
          tabIndex={0}
        >
          <table className="fin-table">
            <thead>
              <tr>
                <th scope="col">Fiscal end dates</th>
                <th scope="col">Comparability decision</th>
                <th scope="col">Absolute change</th>
                <th scope="col">Percentage change</th>
              </tr>
            </thead>
            <tbody>
              {comparisonRows.map((row) => (
                <tr key={row.earlier.observation_id}>
                  <th scope="row">
                    {row.earlier_fiscal_end} → {row.later_fiscal_end}
                  </th>
                  <td>
                    {decisionLabels[row.decision]}
                    {row.reasons.length > 0 && (
                      <small>{row.reasons.map(flagLabel).join(" · ")}</small>
                    )}
                  </td>
                  <td className="fin-value">
                    {formatDelta(
                      real ? row.absolute_real : row.absolute_nominal,
                    )}
                  </td>
                  <td className="fin-value">
                    {formatValue(
                      real ? row.percent_real : row.percent_nominal,
                      "percent",
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>No paired fiscal periods exist for this reporting identifier.</p>
      )}
      <div className="fin-export-row">
        <strong>Comparison decisions and changes</strong>
        <HistoryDownloads
          name="pairs"
          metadata={metadata}
          rows={comparisonRows}
          numeric={[
            "earlier_nominal",
            "later_nominal",
            "earlier_real",
            "later_real",
            "absolute_nominal",
            "absolute_real",
            "percent_nominal",
            "percent_real",
          ]}
        />
      </div>
    </section>
  );
}

export function HistoricalSeries(props: DataProps) {
  const { historical, financial, provider, index, treatment, indicator } =
    props;
  const [valuation, setValuation] = useState("nominal");
  const load = useCallback(
    (signal: AbortSignal) =>
      loadHistoricalPanels(historical, index, financial, signal),
    [historical, index, financial],
  );
  const resource = useResource(load);
  const real = treatment !== "original" && valuation === "real";
  return (
    <>
      {treatment !== "original" && (
        <div className="history-field">
          <label htmlFor="historical-valuation">Monetary basis</label>
          <select
            id="historical-valuation"
            value={valuation}
            onChange={(event) => setValuation(event.target.value)}
          >
            <option value="nominal">Nominal U.S. dollars</option>
            <option value="real">2024 U.S. dollars · CPI-U</option>
          </select>
        </div>
      )}
      <p className="fin-note">
        2024 dollar values use the BLS all-items CPI-U at{" "}
        {historical.sources.cpi.reference}. Flows use a day-weighted fiscal
        index. Stocks use the month of fiscal close. CPI-U describes general
        purchasing power.
      </p>
      {resource.value ? (
        <>
          {provider ? (
            <Series
              key={provider.ccn}
              {...props}
              provider={provider}
              evidence={resource.value.evidence}
              real={real}
            />
          ) : (
            <p>
              Choose a reporting CCN to view its complete fiscal history and any
              recorded enrollment transactions.
            </p>
          )}
          <PanelResults
            stateName={scopes[stateForPostal(financial.scope)].name}
            historical={historical}
            data={resource.value.panels}
            indicator={indicator}
            real={real}
          />
          <details className="history-evidence">
            <summary>Statewide evidence and sensitivity</summary>
            <ul>
              {Object.entries(
                resource.value.panels.sensitivity.pair_states,
              ).map(([status, n]) => (
                <li key={status}>
                  {decisionLabels[status as keyof typeof decisionLabels]} · {n}{" "}
                  adjacent pairs
                </li>
              ))}
            </ul>
            <p>
              On{" "}
              {resource.value.panels.sensitivity.flow_timing_expense.n.toLocaleString()}{" "}
              annual-length expense observations, the median absolute difference
              using fiscal-end-month CPI instead of the day-weighted convention
              was{" "}
              {formatValue(
                resource.value.panels.sensitivity.flow_timing_expense
                  .absolute_differences[2],
                "nominal_USD",
              )}
              .
            </p>
            <p className="fin-note">
              The CMS transaction dataset has incomplete enrollment coverage. No
              additional positive continuity proof was established.
            </p>
          </details>
        </>
      ) : (
        <ResourceMessage
          loading="Loading verified historical comparison evidence…"
          error={resource.error}
          retry={resource.retry}
        />
      )}
    </>
  );
}
