import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import {
  ArrowDown,
  ArrowDownUp,
  ArrowUp,
  BarChart3,
  Building2,
  ChevronLeft,
  ChevronRight,
  CircleHelp,
  Database,
  Download,
  Hash,
  List,
  RotateCcw,
  Search,
} from "lucide-react";
import { countLabel } from "../ui/labels";
import { CARE, POS, sourceNames } from "./dataset";
import type { Directory, Observation } from "./dataset";
import { makeProviderExport, providerCsv } from "./exports";
import type { Scope } from "./exports";
import {
  defaultFilters,
  directoryFacets,
  evidenceLabel,
  filterObservations,
  historyGroup,
  indexObservations,
  pageOf,
  sortObservations,
  summarizeDirectory,
} from "./exploration";
import type { DirectoryFilters, SortKey } from "./exploration";
import { loadProviderDirectory } from "./load";
import { scopes, texas, type StateCode } from "../pilot/scopes";
import { ProviderDetails } from "./ProviderDetails";
import { ProviderOverview } from "./ProviderOverview";
import "./provider.css";

type DirectoryState =
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; directory: Directory };

export default function ProviderExplorer({
  state = texas,
}: {
  state?: StateCode;
}) {
  const [data, setData] = useState<DirectoryState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const request = new AbortController();
    void loadProviderDirectory(request.signal, state)
      .then((directory) => {
        if (!request.signal.aborted) setData({ kind: "ready", directory });
      })
      .catch((error: unknown) => {
        if (!request.signal.aborted)
          setData({
            kind: "error",
            message:
              error instanceof Error
                ? error.message
                : "The provider file could not be read.",
          });
      });
    return () => request.abort();
  }, [attempt, state]);

  if (data.kind === "loading")
    return (
      <section className="panel state-panel" role="status" aria-busy="true">
        Loading the CMS provider directory…
      </section>
    );
  if (data.kind === "error")
    return (
      <section className="panel state-panel" role="alert">
        <h2>Provider directory unavailable</h2>
        <p>{data.message}</p>
        <button
          type="button"
          className="button secondary"
          onClick={() => {
            setData({ kind: "loading" });
            setAttempt((value) => value + 1);
          }}
        >
          Retry provider directory
        </button>
      </section>
    );
  return <DirectoryWorkspace directory={data.directory} state={state} />;
}

const sortColumns: { key: SortKey; label: string; className?: string }[] = [
  { key: "name", label: "Provider" },
  { key: "ccn", label: "CCN", className: "provider-col-ccn" },
  {
    key: "city",
    label: "Reported location",
    className: "provider-col-location",
  },
  {
    key: "classification",
    label: "Classification",
    className: "provider-col-class",
  },
  { key: "date", label: "Source / date", className: "provider-col-source" },
];

function Status({ row }: { row: Observation }) {
  const history = historyGroup(row);
  const text =
    history === "terminated"
      ? "Terminated CMS code"
      : history === "review"
        ? "CMS status needs review"
        : row.source === POS
          ? "Active CMS code"
          : "Care Compare observation";
  return (
    <span
      className={`provider-status provider-status--${row.source === CARE ? "care" : history}`}
    >
      {text}
    </span>
  );
}

function OverviewCard({
  label,
  detail,
  count,
  icon,
}: {
  label: string;
  detail: string;
  count: number;
  icon: ReactNode;
}) {
  return (
    <div className="provider-metric">
      <dt>{label}</dt>
      <dd>
        <span className="provider-metric-icon" aria-hidden="true">
          {icon}
        </span>
        <strong>{countLabel(count)}</strong>
        <span className="provider-metric-detail">{detail}</span>
      </dd>
    </div>
  );
}

function DownloadControls({
  directory,
  results,
}: {
  directory: Directory;
  results: Observation[];
}) {
  const [scope, setScope] = useState<Scope>("filtered");
  const rows = scope === "all" ? directory.observations : results;
  function download(format: "csv" | "json") {
    const content = makeProviderExport(directory, rows, scope);
    const result =
      format === "csv"
        ? providerCsv(content)
        : JSON.stringify(content, null, 2) + "\n";
    const payload = new Blob([result], {
      type: format === "csv" ? "text/csv;charset=utf-8" : "application/json",
    });
    const url = URL.createObjectURL(payload);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `hospitalscope-texas-providers-${scope}.${format}`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1_000);
  }
  return (
    <details className="provider-export">
      <summary className="button secondary">
        <Download size={16} /> Export
      </summary>
      <div className="provider-export-menu">
        <label>
          Export scope
          <select
            value={scope}
            onChange={(event) => setScope(event.target.value as Scope)}
          >
            <option value="filtered">Filtered observations</option>
            <option value="all">All observations</option>
          </select>
        </label>
        <p>
          {countLabel(rows.length)} source observations. Import CCN as text in
          spreadsheets.
        </p>
        <div>
          <button
            type="button"
            className="button secondary"
            onClick={() => download("csv")}
            disabled={!rows.length}
          >
            Download CSV
          </button>
          <button
            type="button"
            className="button secondary"
            onClick={() => download("json")}
            disabled={!rows.length}
          >
            Download JSON
          </button>
        </div>
      </div>
    </details>
  );
}

const historyHelp = {
  recent:
    "Active-coded POS and the latest pinned Care Compare release. Operating status requires separate evidence.",
  all: "Includes historical terminations and unresolved CMS program status.",
  terminated:
    "CMS program termination records a participation change. Physical closure requires separate evidence.",
  review: "POS observations with unknown or conflicting program status.",
};

function DirectoryWorkspace({
  directory,
  state,
}: {
  directory: Directory;
  state: StateCode;
}) {
  const [filters, setFilters] = useState(() => {
    const ccn = new URLSearchParams(window.location.hash.split("?")[1]).get(
      "ccn",
    );
    return ccn && /^[0-9]{2}[0-9A-Z]{4}$/.test(ccn)
      ? { ...defaultFilters, search: ccn }
      : defaultFilters;
  });
  const [sort, setSort] = useState<{ key: SortKey; direction: "asc" | "desc" }>(
    { key: "name", direction: "asc" },
  );
  const [view, setView] = useState<"browse" | "overview">("browse");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(25);
  const [selected, setSelected] = useState<Observation>();
  const index = useMemo(
    () => indexObservations(directory.observations),
    [directory],
  );
  const summary = useMemo(
    () => summarizeDirectory(directory.observations),
    [directory],
  );
  const classifications = useMemo(
    () => directoryFacets(directory.observations, "classification"),
    [directory],
  );
  const ownerships = useMemo(
    () => directoryFacets(directory.observations, "ownership"),
    [directory],
  );
  const rows = useMemo(
    () =>
      sortObservations(
        filterObservations(index, filters),
        sort.key,
        sort.direction,
        directory.sources,
      ),
    [index, filters, sort, directory.sources],
  );
  const matching = useMemo(() => summarizeDirectory(rows), [rows]);
  const visiblePage = pageOf(rows, page, size);
  const anyFilters = Object.entries(defaultFilters).some(
    ([key, value]) => filters[key as keyof DirectoryFilters] !== value,
  );

  function update<K extends keyof DirectoryFilters>(
    key: K,
    value: DirectoryFilters[K],
  ) {
    setFilters((previous) => ({ ...previous, [key]: value }));
    setPage(1);
  }

  function sortBy(key: SortKey) {
    setSort((previous) => ({
      key,
      direction:
        previous.key === key && previous.direction === "asc" ? "desc" : "asc",
    }));
    setPage(1);
  }

  function reset() {
    setFilters(defaultFilters);
    setPage(1);
  }

  return (
    <div className="provider-workspace">
      <div className="provider-scope">
        <CircleHelp size={19} aria-hidden="true" />
        <p>
          <strong>Dated federal provider records.</strong> CMS identifiers can
          cover multiple campuses. Addresses and services reflect what each
          source reported.
        </p>
        <a href="#methodology">Data and methodology</a>
      </div>
      <dl className="provider-summary" aria-label="Full release counts">
        <OverviewCard
          label="Provider observations"
          count={directory.observations.length}
          detail="Q3 POS and November Care Compare"
          icon={<List size={20} />}
        />
        <OverviewCard
          label="Distinct CMS identifiers"
          count={summary.unique}
          detail="Across both federal source files"
          icon={<Hash size={20} />}
        />
        <OverviewCard
          label="Identifiers in both sources"
          count={summary.overlap}
          detail="Shared CMS Certification Numbers"
          icon={<Database size={20} />}
        />
      </dl>

      <div
        className="provider-switch provider-main-switch"
        role="group"
        aria-label="Provider Explorer view"
      >
        <button
          type="button"
          aria-pressed={view === "browse"}
          onClick={() => setView("browse")}
        >
          <List size={17} /> Browse directory
        </button>
        <button
          type="button"
          aria-pressed={view === "overview"}
          onClick={() => setView("overview")}
        >
          <BarChart3 size={17} /> Inventory overview
        </button>
      </div>
      {view === "overview" ? (
        <ProviderOverview directory={directory} />
      ) : (
        <section
          className="panel provider-directory-panel"
          aria-labelledby="provider-directory-title"
        >
          <div className="provider-toolbar">
            <div>
              <h2 id="provider-directory-title">Provider directory</h2>
              <p>Search and compare individual CMS observations.</p>
            </div>
            <DownloadControls directory={directory} results={rows} />
          </div>
          <form
            className="provider-controls"
            aria-label="Provider filters"
            onSubmit={(event) => event.preventDefault()}
          >
            <div className="provider-primary-filters">
              <label>
                Provider search
                <span className="provider-search">
                  <Search size={17} aria-hidden="true" />
                  <input
                    type="search"
                    placeholder="Name, CMS number, city, or ZIP code"
                    value={filters.search}
                    onChange={(event) => update("search", event.target.value)}
                  />
                </span>
              </label>
              <label>
                Observation history
                <select
                  value={filters.history}
                  onChange={(event) =>
                    update(
                      "history",
                      event.target.value as DirectoryFilters["history"],
                    )
                  }
                  aria-describedby="provider-history-help"
                >
                  <option value="recent">Contemporary evidence</option>
                  <option value="all">All observations</option>
                  <option value="terminated">Terminated POS only</option>
                  <option value="review">Unresolved POS status</option>
                </select>
              </label>
            </div>
            <div className="provider-filter-grid">
              <label>
                Source
                <select
                  value={filters.source}
                  onChange={(event) =>
                    update(
                      "source",
                      event.target.value as DirectoryFilters["source"],
                    )
                  }
                >
                  <option value="">All sources</option>
                  <option value={POS}>CMS POS</option>
                  <option value={CARE}>Care Compare</option>
                </select>
              </label>
              <label>
                Facility classification
                <select
                  value={filters.classification}
                  onChange={(event) =>
                    update("classification", event.target.value)
                  }
                >
                  <option value="">All classifications</option>
                  {classifications.map(([key, label]) => (
                    <option value={key} key={key}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Ownership
                <select
                  value={filters.ownership}
                  onChange={(event) => update("ownership", event.target.value)}
                >
                  <option value="">All ownership types</option>
                  {ownerships.map(([key, label]) => (
                    <option value={key} key={key}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                CMS program status
                <select
                  value={filters.status}
                  onChange={(event) => update("status", event.target.value)}
                >
                  <option value="">All program statuses</option>
                  <option value="active_provider_code">Active CMS code</option>
                  <option value="terminated_provider_code">
                    Terminated CMS code
                  </option>
                  <option value="conflicting">Conflicting</option>
                  <option value="unknown">Unknown</option>
                  <option value="missing">Missing</option>
                  <option value="not_applicable">Not reported by source</option>
                </select>
              </label>
              <label>
                Reported emergency services
                <select
                  value={filters.emergency}
                  onChange={(event) => update("emergency", event.target.value)}
                >
                  <option value="">All responses</option>
                  <option value="yes">Yes reported</option>
                  <option value="no">No reported</option>
                  <option value="unknown">Unknown</option>
                  <option value="missing">Missing</option>
                  <option value="not_applicable">Not applicable</option>
                  <option value="unverified">Unverified</option>
                  <option value="conflicting">Conflicting</option>
                </select>
              </label>
            </div>
            <div className="provider-filter-foot">
              <p id="provider-history-help">{historyHelp[filters.history]}</p>
              <button
                type="button"
                className="provider-reset"
                onClick={reset}
                disabled={!anyFilters}
              >
                <RotateCcw size={14} /> Reset filters
              </button>
            </div>
          </form>
          <div className="provider-results">
            <p role="status">
              <strong>
                {countLabel(rows.length)} matching{" "}
                {rows.length === 1 ? "observation" : "observations"}
              </strong>
              <span>
                {" "}
                · {countLabel(matching.unique)} distinct CMS{" "}
                {matching.unique === 1 ? "identifier" : "identifiers"}
              </span>
            </p>
            <label className="provider-page-size">
              Rows per page
              <select
                value={size}
                onChange={(event) => {
                  setSize(Number(event.target.value));
                  setPage(1);
                }}
              >
                <option value={25}>25</option>
                <option value={50}>50</option>
                <option value={100}>100</option>
              </select>
            </label>
            <label className="provider-mobile-sort">
              Sort results
              <select
                value={`${sort.key}:${sort.direction}`}
                onChange={(event) => {
                  const [key, direction] = event.target.value.split(":") as [
                    SortKey,
                    "asc" | "desc",
                  ];
                  setSort({ key, direction });
                  setPage(1);
                }}
              >
                {sortColumns.flatMap(({ key, label }) =>
                  (["asc", "desc"] as const).map((direction) => (
                    <option
                      key={`${key}:${direction}`}
                      value={`${key}:${direction}`}
                    >
                      {label} ·{" "}
                      {direction === "asc" ? "ascending" : "descending"}
                    </option>
                  )),
                )}
              </select>
            </label>
          </div>
          {rows.length === 0 ? (
            <div className="provider-empty">
              <Search size={25} aria-hidden="true" />
              <h3>No matching observations</h3>
              <p>Try a different search or change the filters.</p>
              <button
                type="button"
                className="button secondary"
                onClick={reset}
              >
                Clear search and filters
              </button>
            </div>
          ) : (
            <>
              <div
                className="provider-table-scroll"
                role="region"
                aria-label="Provider directory results"
                tabIndex={0}
              >
                <table className="provider-table">
                  <caption className="sr-only">
                    Reported {scopes[state].name} CMS provider observations.
                    Activate a provider name for details.
                  </caption>
                  <thead>
                    <tr>
                      {sortColumns.map((column) => {
                        const current = sort.key === column.key;
                        const Icon = current
                          ? sort.direction === "asc"
                            ? ArrowUp
                            : ArrowDown
                          : ArrowDownUp;
                        return (
                          <th
                            scope="col"
                            className={column.className}
                            key={column.key}
                            aria-sort={
                              current
                                ? sort.direction === "asc"
                                  ? "ascending"
                                  : "descending"
                                : undefined
                            }
                          >
                            <button
                              type="button"
                              onClick={() => sortBy(column.key)}
                            >
                              {column.label}
                              <Icon size={13} aria-hidden="true" />
                            </button>
                          </th>
                        );
                      })}
                    </tr>
                  </thead>
                  <tbody>
                    {visiblePage.rows.map((row) => (
                      <tr key={row.id}>
                        <th scope="row">
                          <button
                            type="button"
                            className="provider-name"
                            onClick={() => setSelected(row)}
                          >
                            {row.name}
                          </button>
                          <span className="provider-mobile-meta">
                            {row.provider_id} · {evidenceLabel(row.city)}
                          </span>
                          <Status row={row} />
                        </th>
                        <td className="provider-col-ccn">
                          <span className="provider-ccn">
                            {row.provider_id}
                          </span>
                        </td>
                        <td className="provider-col-location">
                          {evidenceLabel(row.city)}
                          <span className="provider-cell-note">
                            {evidenceLabel(row.postal_code)}
                          </span>
                        </td>
                        <td className="provider-col-class">
                          {evidenceLabel(row.classification, true)}
                        </td>
                        <td className="provider-col-source">
                          <span
                            className={`provider-source provider-source--${row.source === POS ? "pos" : "care"}`}
                          >
                            {sourceNames[row.source]}
                          </span>
                          <span className="provider-cell-note">
                            {directory.sources[row.source].release}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div
                className="provider-pagination"
                aria-label="Results pagination"
                role="group"
              >
                <span>
                  Showing {countLabel(visiblePage.start + 1)}–
                  {countLabel(visiblePage.end)} of {countLabel(rows.length)}
                </span>
                <div>
                  <button
                    type="button"
                    className="button secondary provider-icon-button"
                    aria-label="Previous page"
                    disabled={visiblePage.page === 1}
                    onClick={() => setPage(visiblePage.page - 1)}
                  >
                    <ChevronLeft size={18} />
                  </button>
                  <span>
                    Page {visiblePage.page} of {visiblePage.pages}
                  </span>
                  <button
                    type="button"
                    className="button secondary provider-icon-button"
                    aria-label="Next page"
                    disabled={visiblePage.page === visiblePage.pages}
                    onClick={() => setPage(visiblePage.page + 1)}
                  >
                    <ChevronRight size={18} />
                  </button>
                </div>
              </div>
            </>
          )}
        </section>
      )}
      <div className="provider-attribution">
        <Building2 size={16} aria-hidden="true" />
        <p>
          {directory.attribution} For the fictional map and closure model, open
          the <a href="#impact-simulator">Impact Simulator</a>.
        </p>
      </div>
      {selected && (
        <ProviderDetails
          key={selected.id}
          initial={selected}
          directory={directory}
          observations={directory.observations.filter(
            (row) => row.provider_id === selected.provider_id,
          )}
          close={() => setSelected(undefined)}
        />
      )}
    </div>
  );
}
