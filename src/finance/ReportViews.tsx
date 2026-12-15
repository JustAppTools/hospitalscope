import { ArrowLeft, Plus, X } from "lucide-react";
import { useCallback, useState } from "react";
import type {
  Detail,
  Indicator,
  Manifest,
  Measurement,
  Provider,
  Report,
} from "./dataset";
import { ExportControls, ResourceMessage } from "./FinControls";
import { loadHistory } from "./load";
import { useResource } from "./useResource";
import {
  categoryLabel,
  comparisonCautions,
  controlLabels,
  facilityLabels,
  flagLabel,
  formatValue,
  indicatorLabel,
  measurementReason,
  periodLabels,
  ruralLabels,
  scopeLabels,
  stateLabels,
  unitLabels,
} from "./measures";

export function Scope({ item }: { item: Indicator }) {
  return (
    <>
      {categoryLabel(scopeLabels, item.scope)} · {unitLabels[item.unit]}
    </>
  );
}

export function Fiscal({ report }: { report: Report }) {
  return (
    <>
      {report.start} to {report.end} · {report.days} days ·{" "}
      {periodLabels[report.period]}
    </>
  );
}

function Flags({ flags }: { flags: string[] }) {
  return flags.length ? (
    <ul className="fin-flags">
      {flags.map((flag) => (
        <li key={flag}>{flagLabel(flag)}</li>
      ))}
    </ul>
  ) : (
    <>None recorded</>
  );
}

function Value({ item, value }: { item: Indicator; value: Measurement }) {
  return value.value === null ? (
    <>
      <span className="fin-unavailable">{stateLabels[value.state]}</span>
      {value.reason && <small>{measurementReason(value.reason)}</small>}
    </>
  ) : (
    <span className="fin-value">{formatValue(value.value, item.unit)}</span>
  );
}

function Evidence({
  item,
  detail,
  value,
  manifest,
}: {
  item: Indicator;
  detail: Detail;
  value: Measurement;
  manifest: Manifest;
}) {
  if ("column" in item)
    return (
      <>
        <span>{item.worksheet}</span>
        {value.raw !== null && (
          <small>
            CMS cell <code>{JSON.stringify(value.raw)}</code>
          </small>
        )}
      </>
    );
  const inputValues = [item.numerator, ...item.denominator].map((id) => {
    const index = manifest.indicators.findIndex(
      (definition) => definition.id === id,
    );
    return {
      definition: manifest.indicators[index]!,
      value: detail.values[index]!,
    };
  });
  const inputName = (input: (typeof inputValues)[number]) =>
    indicatorLabel(input.definition);
  const [numerator, ...denominator] = inputValues;
  return (
    <details>
      <summary>Formula and inputs</summary>
      <p>
        {inputName(numerator!)} ÷ ({denominator.map(inputName).join(" + ")})
        {item.unit === "percent" && " × 100"}
      </p>
      <p>
        {item.interpretation} Denominator must be positive.
        {item.nonnegative_numerator && " Numerator must be nonnegative."}
      </p>
      <ul>
        {inputValues.map(({ definition, value }) => (
          <li key={definition.id}>
            {indicatorLabel(definition)} ·{" "}
            <Value item={definition} value={value} />
            {"column" in definition && <small>{definition.worksheet}</small>}
          </li>
        ))}
      </ul>
    </details>
  );
}

function definitionGroups(manifest: Manifest) {
  return [
    {
      title: "Reported financial indicators",
      items: manifest.indicators
        .slice(0, 36)
        .map((item, index) => ({ item, index })),
    },
    {
      title: "Reported operational indicators",
      items: manifest.indicators
        .slice(36, 52)
        .map((item, index) => ({ item, index: index + 36 })),
    },
    {
      title: "Derived indicators",
      items: manifest.indicators
        .slice(52)
        .map((item, index) => ({ item, index: index + 52 })),
    },
  ];
}

function ReportDetail({
  detail,
  manifest,
}: {
  detail: Detail;
  manifest: Manifest;
}) {
  const { report } = detail;
  const source = manifest.sources.find(
    (entry) => entry.cohort === report.cohort,
  )!;
  return (
    <>
      <h3>{report.name || report.ccn}</h3>
      <dl className="fin-definitions">
        <div>
          <dt>Cost report address</dt>
          <dd>
            {[
              detail.street,
              report.city,
              report.reportedState ?? manifest.scope,
              detail.zip,
            ]
              .filter(Boolean)
              .join(", ")}
          </dd>
        </div>
        <div>
          <dt>Reported facility class</dt>
          <dd>
            {categoryLabel(facilityLabels, report.classification)}
            {detail.type && ` · CMS provider type ${detail.type}`}
          </dd>
        </div>
        <div>
          <dt>Reported control</dt>
          <dd>{categoryLabel(controlLabels, report.control)}</dd>
        </div>
        <div>
          <dt>Reported rurality</dt>
          <dd>{categoryLabel(ruralLabels, report.rurality)}</dd>
        </div>
        <div>
          <dt>Actual fiscal period</dt>
          <dd>
            <Fiscal report={report} />
          </dd>
        </div>
        <div>
          <dt>CMS cohort and report number</dt>
          <dd>
            {report.cohort} · {report.number}
          </dd>
        </div>
        <div>
          <dt>Descriptive eligibility</dt>
          <dd>
            {report.eligible
              ? "Included in annual-length summaries when selected"
              : "Inspectable report · excluded from annual-length summaries"}
          </dd>
        </div>
        <div>
          <dt>Review flags</dt>
          <dd>
            <Flags flags={report.flags} />
          </dd>
        </div>
        <div>
          <dt>History comparability flags</dt>
          <dd>
            <Flags flags={report.history} />
          </dd>
        </div>
      </dl>
      <details className="fin-provenance">
        <summary>CMS source provenance</summary>
        <p className="fin-note">
          Filing status and revision lineage are unavailable in the public-use
          file.
        </p>
        <dl className="fin-definitions">
          <div>
            <dt>Organization and dataset</dt>
            <dd>
              {manifest.organization} ·{" "}
              <a href={manifest.catalog_url}>{manifest.title}</a>
            </dd>
          </div>
          <div>
            <dt>CMS cohort coverage</dt>
            <dd>{source.period.join(" to ")}</dd>
          </div>
          <div>
            <dt>Release edition</dt>
            <dd>{source.edition}</dd>
          </div>
          <div>
            <dt>CSV record ordinal</dt>
            <dd>{report.ordinal}</dd>
          </div>
          <div>
            <dt>Updated and retrieved</dt>
            <dd>
              {source.updated} · {source.retrieved.slice(0, 10)} UTC
            </dd>
          </div>
          <div>
            <dt>Source SHA-256</dt>
            <dd>
              <code>{source.sha256}</code>
            </dd>
          </div>
        </dl>
        <div className="fin-actions">
          <a href={source.url}>Source CSV</a>
          <a href={manifest.dictionary_url}>CMS data dictionary</a>
          <a href={manifest.methodology_url}>CMS methodology</a>
        </div>
      </details>
      <p className="fin-note">
        Amounts are nominal U.S. dollars. Beds reflect historical worksheet
        scope. Occupancy measures use reported inpatient and available bed days.
        Inpatient days per discharge is a report-level ratio.
      </p>
      {definitionGroups(manifest).map(({ title, items }) => (
        <section key={title}>
          <h4>{title}</h4>
          <div
            className="fin-table-wrap"
            tabIndex={0}
            role="region"
            aria-label={title}
          >
            <table className="fin-table fin-measures">
              <thead>
                <tr>
                  <th scope="col">Indicator</th>
                  <th scope="col">Value or state</th>
                  <th scope="col">Source or method</th>
                </tr>
              </thead>
              <tbody>
                {items.map(({ item, index }) => {
                  const value = detail.values[index]!;
                  return (
                    <tr key={item.id}>
                      <th scope="row">
                        {indicatorLabel(item)}
                        <small>
                          <Scope item={item} />
                        </small>
                      </th>
                      <td>
                        <Value item={item} value={value} />
                      </td>
                      <td>
                        <Evidence
                          item={item}
                          detail={detail}
                          value={value}
                          manifest={manifest}
                        />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </>
  );
}

export function Profile({
  provider,
  manifest,
  compared,
  toggle,
  back,
}: {
  provider: Provider;
  manifest: Manifest;
  compared: Detail[];
  toggle: (detail: Detail) => void;
  back: () => void;
}) {
  const load = useCallback(
    (signal: AbortSignal) => loadHistory(manifest, provider, signal),
    [manifest, provider],
  );
  const { value: history, error, retry } = useResource(load);
  const [selected, setSelected] = useState("");
  const detail = history?.find((entry) => entry.report.id === selected);
  const isCompared = compared.some((entry) => entry.report.id === selected);
  const missing = manifest.sources
    .filter(
      ({ cohort }) =>
        !provider.reports.some((report) => report.cohort === cohort),
    )
    .map(({ cohort }) => cohort);
  return (
    <>
      <section className="panel fin-box" aria-labelledby="finance-view-title">
        <button className="fin-button fin-small" type="button" onClick={back}>
          <ArrowLeft size={16} /> Back to browse
        </button>
        <h2 id="finance-view-title" tabIndex={-1}>
          Provider financial profile · {provider.ccn}
        </h2>
        <p>
          {[...new Set(provider.reports.map(({ name }) => name))]
            .filter(Boolean)
            .join(" · ")}
        </p>
        <p className="fin-note">
          {provider.reports.length} report observations.{" "}
          {missing.length
            ? `No report in CMS cohorts ${missing.join(", ")}.`
            : "Reports appear in all five CMS cohorts."}{" "}
          Reports are ordered by actual fiscal end date, newest first. Exact CCN
          links connect federal reporting identifiers across dated sources.
        </p>
        {history && (
          <>
            <div className="fin-selection">
              <label htmlFor="finance-fiscal-report">Fiscal report</label>
              <select
                id="finance-fiscal-report"
                value={selected}
                onChange={(event) => setSelected(event.target.value)}
              >
                <option value="">Choose a report observation</option>
                {history.map(({ report }) => (
                  <option key={report.id} value={report.id}>
                    {report.end} · {report.cohort} cohort · report{" "}
                    {report.number} · {periodLabels[report.period]}
                  </option>
                ))}
              </select>
            </div>
            <div
              className="fin-table-wrap"
              tabIndex={0}
              role="region"
              aria-label="Fiscal report history"
            >
              <table className="fin-table">
                <thead>
                  <tr>
                    <th scope="col">Fiscal period</th>
                    <th scope="col">CMS cohort</th>
                    <th scope="col">Report no.</th>
                    <th scope="col">Review flags</th>
                    <th scope="col">Inspect</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map(({ report }) => (
                    <tr key={report.id} data-selected={selected === report.id}>
                      <th scope="row">
                        <Fiscal report={report} />
                      </th>
                      <td>{report.cohort}</td>
                      <td className="fin-mono">{report.number}</td>
                      <td>
                        <Flags
                          flags={[
                            ...new Set([...report.flags, ...report.history]),
                          ]}
                        />
                      </td>
                      <td>
                        <button
                          className="fin-button fin-small"
                          type="button"
                          aria-pressed={selected === report.id}
                          aria-label={`Inspect report ${report.number}`}
                          onClick={() => {
                            setSelected(report.id);
                            requestAnimationFrame(() =>
                              document
                                .getElementById("finance-report-detail")
                                ?.focus(),
                            );
                          }}
                        >
                          Inspect
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="fin-export-row">
              <strong>Export provider history</strong>
              <ExportControls
                manifest={manifest}
                scope={`provider-${provider.ccn}`}
                count={history.length}
                getReports={async () => history}
              />
            </div>
          </>
        )}
      </section>
      {!history && (
        <ResourceMessage
          loading="Loading verified provider history…"
          error={error}
          retry={retry}
        />
      )}
      {detail && (
        <section
          className="panel fin-box"
          aria-labelledby="finance-report-detail"
        >
          <div className="fin-heading-row">
            <h2 id="finance-report-detail" tabIndex={-1}>
              Cost report {detail.report.number}
            </h2>
            <button
              type="button"
              className="fin-button fin-primary"
              disabled={!isCompared && compared.length >= 3}
              onClick={() => toggle(detail)}
            >
              {isCompared ? <X size={16} /> : <Plus size={16} />}
              {isCompared ? "Remove from comparison" : "Add to comparison"}
            </button>
          </div>
          {compared.length >= 3 && (
            <p className="fin-note">
              Comparison contains three reports. Remove one to change the
              selection.
            </p>
          )}
          <div className="fin-export-row">
            <strong>Export this report</strong>
            <ExportControls
              key={detail.report.id}
              manifest={manifest}
              scope={`report-${detail.report.ccn}-${detail.report.number}`}
              count={1}
              getReports={async () => [detail]}
            />
          </div>
          <ReportDetail detail={detail} manifest={manifest} />
        </section>
      )}
    </>
  );
}

export function Comparison({
  selected,
  manifest,
  remove,
  clear,
  browse,
}: {
  selected: Detail[];
  manifest: Manifest;
  remove: (detail: Detail) => void;
  clear: () => void;
  browse: () => void;
}) {
  const cautions = comparisonCautions(selected.map(({ report }) => report));
  const evidenceRows: [string, (detail: Detail) => React.ReactNode][] = [
    [
      "CCN and CMS report number",
      ({ report }) => `${report.ccn} · ${report.number}`,
    ],
    ["Actual fiscal period", ({ report }) => <Fiscal report={report} />],
    ["CMS cohort", ({ report }) => report.cohort],
    [
      "Reported facility class",
      ({ report }) => categoryLabel(facilityLabels, report.classification),
    ],
    [
      "Reported control",
      ({ report }) => categoryLabel(controlLabels, report.control),
    ],
    ["Report flags", ({ report }) => <Flags flags={report.flags} />],
    [
      "History comparability flags",
      ({ report }) => <Flags flags={report.history} />,
    ],
  ];
  return (
    <section className="panel fin-box" aria-labelledby="finance-view-title">
      <div className="fin-heading-row">
        <h2 id="finance-view-title" tabIndex={-1}>
          Compare cost reports
        </h2>
        {!!selected.length && (
          <button
            type="button"
            className="fin-button fin-small"
            onClick={clear}
          >
            Clear selection
          </button>
        )}
      </div>
      <p className="fin-note">
        Compare two or three selected report observations. Values retain their
        original fiscal periods, worksheet scopes and nominal dollars. The
        comparison supports descriptive research.
      </p>
      <div className="fin-actions">
        {selected.map((entry) => (
          <button
            type="button"
            className="fin-button fin-small"
            key={entry.report.id}
            onClick={() => remove(entry)}
          >
            <X size={15} /> Remove {entry.report.number}
          </button>
        ))}
        <button type="button" className="fin-button fin-small" onClick={browse}>
          Browse providers
        </button>
      </div>
      {selected.length < 2 ? (
        <p role="status">
          {selected.length} selected. Choose a fiscal report in a provider
          profile and add it here.
        </p>
      ) : (
        <>
          <p className="fin-note">
            Check the fiscal dates and coverage before interpreting differences.
            A CCN can span structural changes in reporting scope.
          </p>
          {cautions.length > 0 && (
            <ul className="fin-cautions">
              {cautions.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          )}
          <div className="fin-export-row">
            <strong>Export selected reports</strong>
            <ExportControls
              manifest={manifest}
              scope="comparison"
              count={selected.length}
              getReports={async () => selected}
            />
          </div>
          <div
            className="fin-table-wrap"
            tabIndex={0}
            role="region"
            aria-label="Report comparison table"
          >
            <table className="fin-table fin-comparison">
              <thead>
                <tr>
                  <th scope="col">Report evidence</th>
                  {selected.map(({ report }) => (
                    <th scope="col" key={report.id}>
                      {report.name || report.ccn}
                      <small>
                        {report.cohort} cohort · {report.number}
                      </small>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {evidenceRows.map(([label, render]) => (
                  <tr key={label}>
                    <th scope="row">{label}</th>
                    {selected.map((entry) => (
                      <td key={entry.report.id}>{render(entry)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
              {definitionGroups(manifest).map(({ title, items }) => (
                <tbody key={title}>
                  <tr className="fin-table-divider">
                    <th scope="rowgroup" colSpan={selected.length + 1}>
                      {title}
                    </th>
                  </tr>
                  {items.map(({ item, index }) => (
                    <tr key={item.id}>
                      <th scope="row">
                        {indicatorLabel(item)}
                        <small>
                          <Scope item={item} />
                        </small>
                      </th>
                      {selected.map((entry) => (
                        <td key={entry.report.id}>
                          <Value item={item} value={entry.values[index]!} />
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              ))}
            </table>
          </div>
        </>
      )}
    </section>
  );
}
