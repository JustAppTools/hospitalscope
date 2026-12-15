import { useCallback, useEffect, useRef, useState } from "react";
import type { BrowseIndex, Manifest } from "../dataset";
import { ResourceMessage } from "../FinControls";
import { projectDocs } from "../exports";
import { indicatorLabel } from "../measures";
import { useResource } from "../useResource";
import { loadHistoricalManifest } from "./load";
import { HistoricalSeries } from "./HistoricalSeries";
import { PeerBenchmarks } from "./PeerBenchmarks";
import type { HistoricalManifest } from "./schema";
import "./history.css";

type Props = {
  mode: "history" | "peers";
  financial: Manifest;
  index: BrowseIndex;
  ccn: string;
  selectProvider: (ccn: string) => void;
};

function Research({
  mode,
  financial,
  index,
  ccn,
  selectProvider,
  historical,
}: Props & { historical: HistoricalManifest }) {
  const [key, setKey] = useState(historical.measures[0]![0]);
  const position = historical.measures.findIndex(([id]) => id === key);
  const [id, treatment] = historical.measures[position]!;
  const column = financial.indicators.findIndex(
    (indicator) => indicator.id === id,
  );
  const indicator = financial.indicators[column]!;
  const provider = index.providers.find((item) => item.ccn === ccn);
  return (
    <>
      <div className="history-control-grid">
        <div className="history-field">
          <label htmlFor="history-ccn">Reporting provider</label>
          <select
            id="history-ccn"
            value={ccn}
            onChange={(event) => selectProvider(event.target.value)}
          >
            <option value="">Choose a CMS reporting CCN</option>
            {index.providers.map(({ ccn, reports }) => {
              const names = [
                ...new Set(reports.map(({ name }) => name).filter(Boolean)),
              ].sort();
              return (
                <option key={ccn} value={ccn}>
                  {ccn} ·{" "}
                  {names.length ? names.join(" / ") : "Name unavailable"}
                </option>
              );
            })}
          </select>
        </div>
        <div className="history-field">
          <label htmlFor="historical-indicator">Historical indicator</label>
          <select
            id="historical-indicator"
            value={key}
            onChange={(event) => setKey(event.target.value)}
          >
            {historical.measures.map(([item]) => (
              <option key={item} value={item}>
                {indicatorLabel(
                  financial.indicators.find(
                    (definition) => definition.id === item,
                  )!,
                )}
              </option>
            ))}
          </select>
        </div>
      </div>
      {mode === "history" ? (
        <HistoricalSeries
          {...{
            historical,
            financial,
            index,
            provider,
            indicator,
            treatment,
            column,
          }}
        />
      ) : (
        <>
          <p className="fin-note">
            Default peers have the same reported facility class, CMS cohort and
            actual fiscal-end year. They have eligible annual periods and fiscal
            end dates within 92 days of the chosen report. Each CCN contributes
            at most one report, and the subject CCN is excluded.
          </p>
          {provider ? (
            <PeerBenchmarks
              key={provider.ccn}
              {...{
                historical,
                financial,
                index,
                provider,
                indicator,
                measureIndex: position,
              }}
            />
          ) : (
            <p>Choose a reporting CCN to select a benchmark subject.</p>
          )}
        </>
      )}
      <div className="history-source-links">
        <a href={historical.sources.chow.catalog}>
          CMS enrollment transactions
        </a>
        <a href={historical.sources.chow.guidance}>CMS data guidance</a>
        <a href={historical.sources.cpi.terms}>BLS data and reuse</a>
        <a href={`${projectDocs}/PHASE_5C_PROTOCOL.md`}>
          Historical and peer protocol
        </a>
      </div>
    </>
  );
}

export default function HistoryWorkspace(props: Props) {
  const { financial, mode } = props;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), [mode]);
  const load = useCallback(
    (signal: AbortSignal) => loadHistoricalManifest(financial, signal),
    [financial],
  );
  const { value, error, retry } = useResource(load);
  return (
    <section
      className="panel fin-box history-workspace"
      aria-labelledby="finance-view-title"
    >
      <h2 ref={heading} id="finance-view-title" tabIndex={-1}>
        {mode === "history"
          ? "Historical financial analysis"
          : "Descriptive peer benchmarks"}
      </h2>
      <p className="fin-note">
        {mode === "history"
          ? "Explore actual fiscal histories, select an indicator and inspect the evidence behind each usable comparison."
          : `Compare an explicitly selected report with compatible observations from ${scopes[stateForPostal(financial.scope)].name} or the three pilot states.`}
      </p>
      {value ? (
        <Research {...props} historical={value} />
      ) : (
        <ResourceMessage
          loading="Loading the approved historical release…"
          error={error}
          retry={retry}
        />
      )}
    </section>
  );
}
import { scopes, stateForPostal } from "../../pilot/scopes";
