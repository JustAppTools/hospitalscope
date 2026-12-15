import {
  ArrowDown,
  ArrowUp,
  Building2,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  FileBarChart,
  History,
  ChartNoAxesCombined,
  Rows3,
  ShieldCheck,
} from "lucide-react";
import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";
import type { BrowseIndex, Detail, Manifest } from "./dataset";
import { categoryLabel, facilityLabels } from "./measures";
import { ExportControls, FilterPanel, ResourceMessage } from "./FinControls";
import {
  defaultFilters,
  distinct,
  filterInventory,
  sortInventory,
} from "./exploration";
import type { Filters, Match, SortKey } from "./exploration";
import { financialProfileLink, financialRoute } from "./links";
import {
  scopedRoute,
  scopes,
  stateForPostal,
  texas,
  type StateCode,
} from "../pilot/scopes";
import { loadCompleteRelease, loadFinancialIndex, loadHistory } from "./load";
import { Comparison, Profile } from "./ReportViews";
import { DataQuality, Overview } from "./Summaries";
import { useResource } from "./useResource";
import "./finance.css";

const HistoryWorkspace = lazy(() => import("./history/HistoryWorkspace"));

const views = [
  { key: "browse", label: "Browse providers", Icon: Building2 },
  { key: "financial", label: "Financial overview", Icon: FileBarChart },
  { key: "operational", label: "Operational overview", Icon: Rows3 },
  { key: "compare", label: "Compare reports", Icon: ClipboardList },
  { key: "history", label: "Historical analysis", Icon: History },
  { key: "peers", label: "Peer benchmarks", Icon: ChartNoAxesCombined },
  { key: "quality", label: "Data quality", Icon: ShieldCheck },
] as const;
type View = (typeof views)[number]["key"];
const pageSize = 12;
const tableColumns: [SortKey, string][] = [
  ["name", "Reported provider name"],
  ["ccn", "CMS CCN"],
  ["city", "Reported city"],
  ["reports", "Reports"],
];

function providerFromHash() {
  const query = window.location.hash.split("?")[1];
  return new URLSearchParams(query).get("ccn");
}

function focusView() {
  requestAnimationFrame(() =>
    document.getElementById("finance-view-title")?.focus(),
  );
}

function Browse({
  matches,
  page,
  setPage,
  state,
}: {
  matches: Match[];
  page: number;
  setPage: (page: number) => void;
  state: StateCode;
}) {
  const [sort, setSort] = useState<SortKey>("name");
  const [descending, setDescending] = useState(false);
  const sorted = useMemo(
    () => sortInventory(matches, sort, descending),
    [matches, sort, descending],
  );
  const count = matches.reduce((sum, match) => sum + match.reports.length, 0);
  const pages = Math.max(1, Math.ceil(matches.length / pageSize));
  const active = Math.min(page, pages - 1);
  return (
    <section className="panel fin-box" aria-labelledby="finance-view-title">
      <div className="fin-heading-row fin-results-heading">
        <h2 id="finance-view-title" tabIndex={-1}>
          Provider inventory
        </h2>
        <p className="fin-count" role="status">
          {matches.length.toLocaleString()}{" "}
          {matches.length === 1 ? "provider" : "providers"} ·{" "}
          {count.toLocaleString()} {count === 1 ? "report" : "reports"}
        </p>
      </div>
      <p className="fin-note">
        One row per CMS Certification Number. Names, cities and facility classes
        summarize all matching reports. A profile opens the full history for its
        CCN.
      </p>
      {sorted.length ? (
        <>
          <div
            className="fin-table-wrap"
            tabIndex={0}
            role="region"
            aria-label="Provider inventory table"
          >
            <table className="fin-table fin-inventory">
              <thead>
                <tr>
                  {tableColumns.map(([column, label]) => (
                    <th
                      key={column}
                      scope="col"
                      aria-sort={
                        sort === column
                          ? descending
                            ? "descending"
                            : "ascending"
                          : undefined
                      }
                    >
                      <button
                        type="button"
                        onClick={() => {
                          setDescending(sort === column && !descending);
                          setSort(column);
                          setPage(0);
                        }}
                      >
                        {label}{" "}
                        {sort === column &&
                          (descending ? (
                            <ArrowDown size={15} />
                          ) : (
                            <ArrowUp size={15} />
                          ))}
                      </button>
                    </th>
                  ))}
                  <th scope="col">Reported class</th>
                  <th scope="col">Profile</th>
                </tr>
              </thead>
              <tbody>
                {sorted
                  .slice(active * pageSize, (active + 1) * pageSize)
                  .map(({ provider, reports }) => (
                    <tr key={provider.ccn}>
                      <th scope="row">
                        {distinct(reports, "name")
                          .filter(Boolean)
                          .join(" · ") || "Name unavailable"}
                      </th>
                      <td className="fin-mono">{provider.ccn}</td>
                      <td>
                        {distinct(reports, "city")
                          .map((city) => city || "Unspecified")
                          .join(" · ")}
                      </td>
                      <td>
                        {reports.length} of {provider.reports.length}
                      </td>
                      <td>
                        {distinct(reports, "classification")
                          .map((code) => categoryLabel(facilityLabels, code))
                          .join(" · ")}
                      </td>
                      <td>
                        <a
                          className="fin-link"
                          href={
                            financialProfileLink(provider.ccn, state) ??
                            scopedRoute(financialRoute.slice(1), state)
                          }
                          aria-label={`Open profile for CCN ${provider.ccn}`}
                        >
                          Open profile
                        </a>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          <div className="fin-pagination">
            <span role="status">
              {active * pageSize + 1}–
              {Math.min((active + 1) * pageSize, matches.length)} of{" "}
              {matches.length.toLocaleString()} providers
            </span>
            <div className="fin-actions">
              <button
                type="button"
                className="fin-button fin-small"
                disabled={!active}
                onClick={() => setPage(active - 1)}
              >
                <ChevronLeft size={16} /> Previous
              </button>
              <button
                type="button"
                className="fin-button fin-small"
                disabled={active >= pages - 1}
                onClick={() => setPage(active + 1)}
              >
                Next <ChevronRight size={16} />
              </button>
            </div>
          </div>
        </>
      ) : (
        <p>
          No providers match these filters. Change the search or reset filters.
        </p>
      )}
    </section>
  );
}

function Workspace({
  manifest,
  index,
}: {
  manifest: Manifest;
  index: BrowseIndex;
}) {
  const [ccn, setCcn] = useState(providerFromHash);
  const [view, setView] = useState<View>("browse");
  const [filters, setFilters] = useState<Filters>(defaultFilters);
  const [page, setPage] = useState(0);
  const [compared, setCompared] = useState<Detail[]>([]);
  const [analysisCcn, setAnalysisCcn] = useState("");
  const matches = useMemo(
    () => filterInventory(index.providers, filters),
    [filters, index],
  );
  const reports = useMemo(
    () => matches.flatMap((match) => match.reports),
    [matches],
  );
  const provider =
    ccn === null ? undefined : index.providers.find((item) => item.ccn === ccn);
  useEffect(() => {
    if (providerFromHash() !== null) focusView();
    function onHashChange() {
      setCcn(providerFromHash());
      setView("browse");
      focusView();
    }
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  function show(next: View) {
    if ((next === "history" || next === "peers") && provider)
      setAnalysisCcn(provider.ccn);
    if (ccn !== null) {
      window.history.replaceState(
        null,
        "",
        scopedRoute(financialRoute.slice(1), stateForPostal(manifest.scope)),
      );
      setCcn(null);
    }
    setView(next);
    focusView();
  }

  function toggle(detail: Detail) {
    setCompared((previous) =>
      previous.some((item) => item.report.id === detail.report.id)
        ? previous.filter((item) => item.report.id !== detail.report.id)
        : previous.length < 3
          ? [...previous, detail]
          : previous,
    );
  }

  async function getFiltered(signal: AbortSignal) {
    const ids = new Set(reports.map((report) => report.id));
    const details =
      matches.length > 12
        ? await loadCompleteRelease(manifest, index, signal)
        : (
            await Promise.all(
              matches.map(({ provider }) =>
                loadHistory(manifest, provider, signal),
              ),
            )
          ).flat();
    return details.filter((item) => ids.has(item.report.id));
  }

  return (
    <div className="finance-workspace">
      <section className="fin-release" aria-label="Approved financial release">
        <div className="fin-release-context">
          <h2>
            {scopes[stateForPostal(manifest.scope)].name} hospital cost reports
          </h2>
          <p>
            Historical financial statements and operations from the CMS Hospital
            Provider Cost Report. Cohort labels and actual fiscal dates are
            shown separately.
          </p>
          <a href={manifest.catalog_url}>CMS source and documentation</a>
        </div>
        <dl>
          <div>
            <dt>Report observations</dt>
            <dd>{manifest.reports.toLocaleString()}</dd>
          </div>
          <div>
            <dt>Reporting CCNs</dt>
            <dd>{manifest.providers.toLocaleString()}</dd>
          </div>
          <div>
            <dt>CMS cohorts</dt>
            <dd>2020–2024</dd>
          </div>
        </dl>
      </section>
      <nav className="fin-tabs" aria-label="Financial workspace views">
        {views.map(({ key, label, Icon }) => (
          <button
            type="button"
            key={key}
            aria-pressed={view === key && ccn === null}
            onClick={() => show(key)}
          >
            <Icon size={17} aria-hidden="true" /> {label}
            {key === "compare" && compared.length > 0 && (
              <span className="fin-tab-count">{compared.length}</span>
            )}
          </button>
        ))}
      </nav>
      {ccn !== null ? (
        provider ? (
          <Profile
            key={ccn}
            provider={provider}
            manifest={manifest}
            compared={compared}
            toggle={toggle}
            back={() => show("browse")}
          />
        ) : (
          <section className="panel fin-box">
            <h2 id="finance-view-title" tabIndex={-1}>
              Financial history unavailable
            </h2>
            <p role="status">
              This CMS identifier has no cost report in the selected 2020–2024
              cohorts.
            </p>
            <button
              type="button"
              className="fin-button"
              onClick={() => show("browse")}
            >
              Back to browse
            </button>
          </section>
        )
      ) : view === "compare" ? (
        <Comparison
          selected={compared}
          manifest={manifest}
          remove={toggle}
          clear={() => setCompared([])}
          browse={() => show("browse")}
        />
      ) : view === "history" || view === "peers" ? (
        <Suspense
          fallback={
            <ResourceMessage
              loading="Loading the historical research workspace…"
              error={undefined}
              retry={() => {}}
            />
          }
        >
          <HistoryWorkspace
            mode={view}
            financial={manifest}
            index={index}
            ccn={analysisCcn}
            selectProvider={setAnalysisCcn}
          />
        </Suspense>
      ) : (
        <>
          <FilterPanel
            filters={filters}
            set={(next) => {
              setFilters(next);
              setPage(0);
            }}
            reports={index.reports}
            manifest={manifest}
          />
          {view === "browse" && (
            <Browse
              matches={matches}
              page={page}
              setPage={setPage}
              state={stateForPostal(manifest.scope)}
            />
          )}
          {(view === "financial" || view === "operational") && (
            <Overview
              kind={view}
              manifest={manifest}
              index={index}
              reports={reports}
              filters={filters}
            />
          )}
          {view === "quality" && (
            <DataQuality manifest={manifest} reports={reports} />
          )}
          {view === "browse" && (
            <section
              className="panel fin-box"
              aria-labelledby="finance-export-heading"
            >
              <h2 id="finance-export-heading">Research downloads</h2>
              <p className="fin-note">
                Exports retain source provenance, exact monetary values and
                missingness. Import CCN, ZIP and report number columns as text
                in spreadsheet software.
              </p>
              <div className="fin-export-row">
                <strong>
                  Filtered selection · {reports.length.toLocaleString()} reports
                </strong>
                <ExportControls
                  manifest={manifest}
                  scope="filtered"
                  count={reports.length}
                  getReports={getFiltered}
                />
              </div>
              <div className="fin-export-row">
                <strong>
                  Complete approved release ·{" "}
                  {manifest.reports.toLocaleString()} reports
                </strong>
                <ExportControls
                  manifest={manifest}
                  scope="texas"
                  count={manifest.reports}
                  getReports={(signal) =>
                    loadCompleteRelease(manifest, index, signal)
                  }
                />
              </div>
            </section>
          )}
        </>
      )}
      <p className="fin-note fin-footer">
        Release {manifest.version} · Centers for Medicare &amp; Medicaid
        Services · Historical administrative records
      </p>
    </div>
  );
}

export default function FinancialExplorer({
  state = texas,
}: {
  state?: StateCode;
}) {
  const load = useCallback(
    (signal: AbortSignal) => loadFinancialIndex(signal, state),
    [state],
  );
  const { value, error, retry } = useResource(load);
  return value ? (
    <Workspace manifest={value.manifest} index={value.index} />
  ) : (
    <ResourceMessage
      loading="Loading verified financial provider index…"
      error={error}
      retry={retry}
    />
  );
}
