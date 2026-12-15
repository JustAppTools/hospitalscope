import { useCallback, useMemo, useState } from "react";
import type {
  BrowseIndex,
  Indicator,
  Manifest,
  Provider,
  Scalar,
} from "../dataset";
import { ResourceMessage } from "../FinControls";
import {
  categoryLabel,
  facilityLabels,
  formatValue,
  indicatorLabel,
} from "../measures";
import { useResource } from "../useResource";
import { benchmark, peerCriteria } from "./analytics";
import type { Criterion } from "./analytics";
import { HistoryDownloads, reportFields, researchMetadata } from "./exports";
import { PeerFigure } from "./figures";
import { loadHistoricalManifest, loadPeerValues } from "./load";
import { loadFinancialIndex } from "../load";
import { scopes, stateCodes, stateForPostal } from "../../pilot/scopes";
import type { HistoricalManifest } from "./schema";

type Props = {
  historical: HistoricalManifest;
  financial: Manifest;
  index: BrowseIndex;
  provider: Provider;
  indicator: Indicator;
  measureIndex: number;
};
const pageSize = 12;

function Results({
  historical,
  financial,
  index,
  provider,
  indicator,
  measureIndex,
  values,
  scopeLabel,
  financePins,
}: Props & {
  values: (Scalar | null)[][];
  scopeLabel: string;
  financePins: Record<string, string>;
}) {
  const [reportId, setReportId] = useState("");
  const [criteria, setCriteria] = useState<Criterion[]>([]);
  const [window, setWindow] = useState<number>(
    historical.rules.end_date_window_days,
  );
  const [threshold, setThreshold] = useState<number>(
    historical.rules.peer_minimum,
  );
  const [excludeFlagged, setExcludeFlagged] = useState(false);
  const [page, setPage] = useState(0);
  const subject = provider.reports.find((report) => report.id === reportId);
  const results = useMemo(
    () =>
      subject &&
      benchmark(
        subject,
        index.reports,
        values,
        measureIndex,
        indicator.id,
        criteria,
        window,
        threshold,
        excludeFlagged,
      ),
    [
      subject,
      index,
      values,
      measureIndex,
      indicator,
      criteria,
      window,
      threshold,
      excludeFlagged,
    ],
  );
  const count = results?.members.length ?? 0;
  const current = Math.min(page, Math.max(0, Math.ceil(count / pageSize) - 1));
  const available = results?.distribution;
  const metadata = {
    ...researchMetadata(historical, indicator),
    peer_scope: scopeLabel,
    peer_financial_releases: financePins,
    subject: subject ? reportFields(subject, financial) : null,
    definition: {
      same_reported_ccn_class: subject?.classification,
      same_source_cohort: subject?.cohort,
      fiscal_end_year: subject?.end.slice(0, 4),
      window_days: window,
      unique_eligible_annual_ccn_cohort: true,
      subject_ccn_excluded: true,
      additional_criteria: criteria,
      valid_minimum: threshold,
      exclude_metric_anomalies: excludeFlagged,
      percentiles: "nearest rank",
      subject_position: "midrank",
      valuation: "original nominal",
    },
    eligible_peers: count,
    valid_peers: results?.valid,
    excluded_reports: results?.excluded,
    flagged_metric_report_count: results?.flagged,
    threshold_met: Boolean(available),
  };
  const stats =
    results && available
      ? [
          {
            subject_value: results.subjectValue,
            p10: available[0],
            p25: available[1],
            median: available[2],
            p75: available[3],
            p90: available[4],
            interquartile_range: results.iqr,
            median_difference: results.difference,
            percentile_position: results.rank,
          },
        ]
      : [];
  const signedValue = (value: Scalar | null) =>
    value !== null && indicator.unit === "percent"
      ? `${formatValue(value, "ratio")} pp`
      : formatValue(value, indicator.unit);
  return (
    <>
      <div className="history-control-grid">
        <div className="history-field">
          <label htmlFor="peer-fiscal-report">Benchmark subject report</label>
          <select
            id="peer-fiscal-report"
            value={reportId}
            onChange={(event) => {
              setReportId(event.target.value);
              setPage(0);
            }}
          >
            <option value="">Select an observation</option>
            {provider.reports.map((report) => (
              <option key={report.id} value={report.id}>
                {report.end} · {report.cohort} cohort · report {report.number}
              </option>
            ))}
          </select>
        </div>
        <fieldset className="history-peer-criteria">
          <legend>Additional peer criteria</legend>
          {peerCriteria.map(([key, label]) => (
            <label key={key}>
              <input
                type="checkbox"
                checked={criteria.includes(key)}
                onChange={(event) => {
                  const enabled = event.target.checked;
                  setCriteria((previous) =>
                    enabled
                      ? [...previous, key]
                      : previous.filter((item) => item !== key),
                  );
                  setPage(0);
                }}
              />{" "}
              {label}
            </label>
          ))}
        </fieldset>
      </div>
      <details className="history-evidence">
        <summary>Sensitivity settings</summary>
        <div className="history-control-grid">
          <div className="history-field">
            <label htmlFor="peer-threshold">Minimum valid peers</label>
            <select
              id="peer-threshold"
              value={threshold}
              onChange={(event) => setThreshold(Number(event.target.value))}
            >
              <option value={10}>10 · exploratory setting</option>
              <option value={20}>20 · default</option>
              <option value={30}>30 · stricter setting</option>
            </select>
          </div>
          <div className="history-field">
            <label htmlFor="peer-window">Fiscal end date tolerance</label>
            <select
              id="peer-window"
              value={window}
              onChange={(event) => {
                setWindow(Number(event.target.value));
                setPage(0);
              }}
            >
              <option value={92}>92 days · default</option>
              <option value={183}>183 days · wider date window</option>
            </select>
          </div>
          <label className="history-check">
            <input
              type="checkbox"
              checked={excludeFlagged}
              onChange={(event) => {
                setExcludeFlagged(event.target.checked);
                setPage(0);
              }}
            />{" "}
            Exclude relevant margin or occupancy flags
          </label>
        </div>
      </details>
      {!subject || !results ? (
        <p>Choose a cost report to calculate its peer distribution.</p>
      ) : (
        <section className="history-section" aria-labelledby="peer-results">
          <h3 id="peer-results">
            {indicatorLabel(indicator)} · report {subject.number}
          </h3>
          <p className="fin-note">
            Subject class{" "}
            {categoryLabel(facilityLabels, subject.classification)} ·{" "}
            {subject.cohort} CMS cohort · fiscal period {subject.start} to{" "}
            {subject.end}.
          </p>
          {criteria.length > 0 && (
            <p className="fin-note">
              {peerCriteria
                .filter(([key]) => criteria.includes(key))
                .map(([, label]) => label)
                .join(" · ")}
              . Observations with unavailable matching characteristics are
              excluded.
            </p>
          )}
          <p role="status">
            {results.valid} valid peers of {count} eligible ·{" "}
            {count - results.valid} unavailable · {results.excluded} reports
            excluded after the cohort and fiscal-year screen.
          </p>
          {!results.eligibleSubject ? (
            <p className="history-caution">
              This report lacks at least one required subject characteristic.
              Benchmarking requires an eligible annual period, unique CCN/cohort
              observation and a reported facility class.
            </p>
          ) : !available ? (
            <p className="history-caution">
              Benchmark unavailable. This selection requires at least{" "}
              {threshold} valid peers. Review the chosen criteria or select
              another report.
            </p>
          ) : (
            <>
              <p className="fin-note">
                Statistics describe selected nominal observations in the same
                fiscal window. {results.flagged} eligible reports carry a
                relevant indicator flag. This is an unadjusted descriptive
                comparison.
              </p>
              <PeerFigure
                values={available}
                subject={results.subjectValue}
                indicator={indicator}
              />
              <div
                className="fin-table-wrap"
                role="region"
                aria-label="Peer distribution statistics"
                tabIndex={0}
              >
                <table className="fin-table">
                  <thead>
                    <tr>
                      <th scope="col">Reported statistic</th>
                      <th scope="col">Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <th scope="row">Selected report</th>
                      <td>
                        {formatValue(results.subjectValue, indicator.unit)}
                      </td>
                    </tr>
                    <tr>
                      <th scope="row">Peer median</th>
                      <td>{formatValue(available[2]!, indicator.unit)}</td>
                    </tr>
                    <tr>
                      <th scope="row">25th to 75th percentile</th>
                      <td>
                        {formatValue(available[1]!, indicator.unit)} to{" "}
                        {formatValue(available[3]!, indicator.unit)}
                      </td>
                    </tr>
                    <tr>
                      <th scope="row">Interquartile range</th>
                      <td>{signedValue(results.iqr)}</td>
                    </tr>
                    <tr>
                      <th scope="row">Selected report minus peer median</th>
                      <td>{signedValue(results.difference)}</td>
                    </tr>
                    <tr>
                      <th scope="row">Descriptive percentile position</th>
                      <td>
                        {formatValue(results.rank, "percent")}{" "}
                        <small>Ties use midpoint rank.</small>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </>
          )}
          {count > 0 && (
            <details className="history-evidence">
              <summary>Inspect peer membership ({count})</summary>
              <div
                className="fin-table-wrap"
                role="region"
                aria-label="Eligible peer membership"
                tabIndex={0}
              >
                <table className="fin-table">
                  <thead>
                    <tr>
                      <th scope="col">Reporting entity</th>
                      <th scope="col">Actual fiscal period</th>
                      <th scope="col">Report and cohort</th>
                      <th scope="col">Value</th>
                    </tr>
                  </thead>
                  <tbody>
                    {results.members
                      .slice(current * pageSize, (current + 1) * pageSize)
                      .map(({ report, value, flagged }) => (
                        <tr key={report.id}>
                          <th scope="row">
                            {report.name || report.ccn}
                            <small>CCN {report.ccn}</small>
                          </th>
                          <td>
                            {report.start} to {report.end}
                          </td>
                          <td>
                            {report.number} · {report.cohort}
                          </td>
                          <td>
                            {formatValue(value, indicator.unit)}
                            {flagged && <small>Indicator review flag</small>}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
              <div className="fin-pagination">
                <span role="status">
                  {current * pageSize + 1}–
                  {Math.min(count, (current + 1) * pageSize)} of {count} peers
                </span>
                <div className="fin-actions">
                  <button
                    className="fin-button"
                    type="button"
                    onClick={() => setPage(current - 1)}
                    disabled={current === 0}
                  >
                    Previous peers
                  </button>
                  <button
                    className="fin-button"
                    type="button"
                    onClick={() => setPage(current + 1)}
                    disabled={(current + 1) * pageSize >= count}
                  >
                    Next peers
                  </button>
                </div>
              </div>
            </details>
          )}
          <div className="fin-export-row">
            <strong>Benchmark and membership</strong>
            <HistoryDownloads
              name="benchmark"
              metadata={metadata}
              rows={stats}
              numeric={Object.keys(stats[0] ?? {})}
            />
            <HistoryDownloads
              name="peers"
              metadata={metadata}
              rows={results.members.map(({ report, value, flagged }) => ({
                ...reportFields(report, financial),
                value,
                indicator_flag: flagged,
                available: value !== null,
              }))}
              numeric={["value"]}
            />
          </div>
        </section>
      )}
    </>
  );
}

export function PeerBenchmarks(props: Props) {
  const { historical, financial, index } = props;
  const [scope, setScope] = useState("state");
  const state = stateForPostal(financial.scope);
  const load = useCallback(
    async (signal: AbortSignal) => {
      const values = await loadPeerValues(historical, index, financial, signal);
      const pinned = { [state]: historical.financial_release_sha256 };
      if (scope === "state") return { values, index, pinned, scope };
      const others = await Promise.all(
        stateCodes
          .filter((code) => code !== state)
          .map(async (code) => {
            const other = await loadFinancialIndex(signal, code);
            const history = await loadHistoricalManifest(
              other.manifest,
              signal,
            );
            if (
              JSON.stringify(history.measures) !==
                JSON.stringify(historical.measures) ||
              JSON.stringify(other.manifest.sources) !==
                JSON.stringify(financial.sources) ||
              history.protocol_sha256 !== historical.protocol_sha256
            )
              throw new Error(
                "Pilot peer source editions or historical methods do not match.",
              );
            const otherValues = await loadPeerValues(
              history,
              other.index,
              other.manifest,
              signal,
            );
            return {
              code,
              reports: other.index.reports,
              values: otherValues,
              digest: history.financial_release_sha256,
            };
          }),
      );
      const reports = [...index.reports];
      for (const other of others) {
        const offset = reports.length;
        reports.push(
          ...other.reports.map((row) => ({
            ...row,
            index: offset + row.index,
          })),
        );
        values.push(...other.values);
        pinned[other.code] = other.digest;
      }
      return { values, index: { ...index, reports }, pinned, scope };
    },
    [historical, index, financial, scope, state],
  );
  const { value, error, retry } = useResource(load);
  return (
    <>
      <div className="history-field">
        <label htmlFor="peer-geography-scope">Peer geography</label>
        <select
          id="peer-geography-scope"
          value={scope}
          onChange={(event) => setScope(event.target.value)}
        >
          <option value="state">{scopes[state].name}</option>
          <option value="pilot">Texas, Oklahoma and Louisiana pilot</option>
        </select>
      </div>
      {value?.scope === scope ? (
        <Results
          {...props}
          index={value.index}
          values={value.values}
          financePins={value.pinned}
          scopeLabel={
            scope === "state"
              ? scopes[state].name
              : "Texas, Oklahoma and Louisiana pilot"
          }
        />
      ) : (
        <ResourceMessage
          loading="Loading approved peer indicators…"
          error={error}
          retry={retry}
        />
      )}
    </>
  );
}
