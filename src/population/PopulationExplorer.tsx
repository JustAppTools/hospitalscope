import { Suspense, lazy, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ChartNoAxesCombined,
  MapPin,
  Search,
} from "lucide-react";
import type {
  Display,
  Indicator,
  Level,
  PopulationManifest,
  Profile,
} from "./dataset";
import { loadDisplay, loadManifest, loadProfiles } from "./load";
import {
  isState,
  scopedRoute,
  scopes,
  texas,
  type StateCode,
} from "../pilot/scopes";
import {
  ComparisonTable,
  CommunityProfile,
  IndicatorDefinition,
} from "./Profiles";
import {
  density,
  estimateText,
  formatMeasure,
  getObservation,
  marginText,
  numeric,
  palette,
  profileName,
  searchProfiles,
  unitOf,
} from "./measures";
import { downloadPopulation, populationExport } from "./exports";
import "./population.css";

const PopulationMap = lazy(() => import("./PopulationMap"));
const EMPTY: Profile[] = [];
const PAGE_SIZE = 7;

type Result<T> =
  | { status: "pending" }
  | { status: "ready"; value: T }
  | { status: "error"; message: string };
type Initial = { manifest: PopulationManifest; counties: Profile[] };

function failure(error: unknown): Result<never> {
  return {
    status: "error",
    message:
      error instanceof Error
        ? error.message
        : "Unable to open the population release.",
  };
}

function Retry({ label, onRetry }: { label: string; onRetry: () => void }) {
  return (
    <div className="pop-message" role="alert">
      <p>{label}</p>
      <button type="button" className="pop-button" onClick={onRetry}>
        Retry
      </button>
    </div>
  );
}

export default function PopulationExplorer({
  state = texas,
}: {
  state?: StateCode;
}) {
  const [result, setResult] = useState<Result<Initial>>({ status: "pending" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const manifest = await loadManifest(controller.signal, state);
        const counties = await loadProfiles(
          manifest,
          "county",
          state,
          controller.signal,
        );
        if (!controller.signal.aborted)
          setResult({ status: "ready", value: { manifest, counties } });
      } catch (error) {
        if (!controller.signal.aborted) setResult(failure(error));
      }
    }
    void load();
    return () => controller.abort();
  }, [attempt, state]);

  if (result.status === "pending")
    return (
      <div className="panel pop-panel pop-message" role="status">
        Loading {scopes[state].name} population profiles…
      </div>
    );
  if (result.status === "error")
    return (
      <section className="panel pop-panel">
        <Retry
          label={`Population profiles are unavailable. ${result.message}`}
          onRetry={() => {
            setResult({ status: "pending" });
            setAttempt((count) => count + 1);
          }}
        />
      </section>
    );
  return <Workspace {...result.value} state={state} />;
}

function GeographyMap({
  manifest,
  level,
  parent,
  rows,
  selected,
  values,
  cuts,
  onSelect,
}: {
  manifest: PopulationManifest;
  level: Level;
  parent: string;
  rows: Profile[];
  selected: string;
  values: Map<string, { value: number | null; text: string }>;
  cuts: number[];
  onSelect: (id: string) => void;
}) {
  const [result, setResult] = useState<Result<Display>>({ status: "pending" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    loadDisplay(manifest, level, parent, rows, controller.signal).then(
      (value) => {
        if (!controller.signal.aborted) setResult({ status: "ready", value });
      },
      (error) => {
        if (!controller.signal.aborted) setResult(failure(error));
      },
    );
    return () => controller.abort();
  }, [manifest, level, parent, rows, attempt]);
  if (result.status === "pending")
    return (
      <div className="pop-map-placeholder" role="status">
        Loading display boundaries…
      </div>
    );
  if (result.status === "error")
    return (
      <div className="pop-map-placeholder">
        <Retry
          label={`Display boundaries are unavailable. ${result.message} Profiles are available in the geographic list.`}
          onRetry={() => {
            setResult({ status: "pending" });
            setAttempt((count) => count + 1);
          }}
        />
      </div>
    );
  const fips = parent.slice(0, 2);
  const scope = scopes[isState(fips) ? fips : texas];
  return (
    <Suspense
      fallback={
        <div className="pop-map-placeholder" role="status">
          Rendering population map…
        </div>
      }
    >
      <PopulationMap
        display={result.value}
        label={
          level === "county"
            ? `${scope.name} ${scope.county} choropleth`
            : `${scope.county === "parish" ? "Parish" : "County"} census tract choropleth`
        }
        selected={selected}
        values={values}
        cuts={cuts}
        select={onSelect}
      />
    </Suspense>
  );
}

function Legend({
  cuts,
  unit,
  level,
  state,
}: {
  cuts: number[];
  unit: string;
  level: Level;
  state: StateCode;
}) {
  return (
    <section className="pop-legend" aria-label="Map legend">
      <p>
        Fixed {scopes[state].name}{" "}
        {level === "county" ? scopes[state].county : level} quintiles ·
        2020–2024 ACS
      </p>
      <ul>
        {Array.from({ length: cuts.length + 1 }, (_, index) => {
          const lower = cuts[index - 1],
            upper = cuts[index];
          const text =
            lower === undefined
              ? upper === undefined
                ? "Available"
                : `≤ ${formatMeasure(upper, unit)}`
              : upper === undefined
                ? `> ${formatMeasure(lower, unit)}`
                : `> ${formatMeasure(lower, unit)} to ${formatMeasure(upper, unit)}`;
          return (
            <li key={index}>
              <span
                className="pop-swatch"
                style={{ backgroundColor: palette[index] }}
              />
              {text}
            </li>
          );
        })}
        <li>
          <span className="pop-swatch pop-unavailable" />
          Unavailable or open-ended
        </li>
      </ul>
    </section>
  );
}

function ExportPanel({
  manifest,
  definition,
  options,
}: {
  manifest: PopulationManifest;
  definition: Indicator;
  options: {
    id: string;
    label: string;
    rows: Profile[];
    indicator?: boolean;
  }[];
}) {
  const [scope, setScope] = useState("");
  const [format, setFormat] = useState<"csv" | "json">("csv");
  const current = options.find((item) => item.id === scope) ?? options[0];
  return (
    <section
      className="panel pop-panel pop-export"
      aria-labelledby="population-export-heading"
    >
      <div>
        <h2 id="population-export-heading">Research exports</h2>
        <p>
          Estimates, uncertainty, definitions, and source provenance. Import
          GEOIDs as text in spreadsheets.
        </p>
      </div>
      <div className="pop-export-controls">
        <label>
          Dataset
          <select
            value={current?.id ?? ""}
            onChange={(event) => setScope(event.currentTarget.value)}
          >
            {options.map(({ id, label }) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Format
          <select
            value={format}
            onChange={(event) =>
              setFormat(event.currentTarget.value === "json" ? "json" : "csv")
            }
          >
            <option value="csv">CSV</option>
            <option value="json">JSON</option>
          </select>
        </label>
        <button
          className="pop-button pop-primary"
          type="button"
          disabled={!current?.rows.length}
          onClick={() => {
            if (current)
              downloadPopulation(
                populationExport(
                  manifest,
                  current.rows,
                  current.id,
                  current.indicator ? definition : undefined,
                ),
                format,
              );
          }}
        >
          Download
        </button>
      </div>
    </section>
  );
}

function Workspace({
  manifest,
  counties: statewide,
  state,
}: Initial & { state: StateCode }) {
  const scope = scopes[state];
  const counties = useMemo(
    () => statewide.filter((row) => row[0] !== state),
    [statewide, state],
  );
  const statewideProfile = statewide.find((row) => row[0] === state);
  const requested = new URLSearchParams(window.location.hash.split("?")[1]).get(
    "geoid",
  );
  const selectedCounty = counties.some(
    (row) => row[0] === requested?.slice(0, 5),
  )
    ? requested!.slice(0, 5)
    : scope.default_county;
  const [county, setCounty] = useState<string>(selectedCounty);
  const [level, setLevel] = useState<Level>(
    requested?.length === 11 &&
      requested.startsWith(state) &&
      selectedCounty === requested.slice(0, 5)
      ? "tract"
      : "county",
  );
  const [tract, setTract] = useState("");
  const [tracts, setTracts] = useState<Result<Profile[]>>({
    status: "pending",
  });
  const [regionalAttempt, setRegionalAttempt] = useState(0);
  const [mode, setMode] = useState<"browse" | "compare">("browse");
  const [expanded, setExpanded] = useState(false);
  const [indicator, setIndicator] = useState("population");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("name");
  const [page, setPage] = useState(1);
  const [comparison, setComparison] = useState<string[]>(["", "", ""]);
  const [includeTexas, setIncludeTexas] = useState(true);
  const mapHeading = useRef<HTMLHeadingElement>(null);
  const focusMapHeading = useRef(false);
  const definition =
    (indicator === "density"
      ? density
      : manifest.indicators.find((item) => item.key === indicator)) ?? density;
  const unit = unitOf(definition, definition.denominator.length > 0);
  const cutPoints = manifest.classification[level][definition.key] ?? [];
  const countyRow = counties.find((row) => row[0] === county);

  useEffect(() => {
    if (focusMapHeading.current) {
      mapHeading.current?.focus();
      focusMapHeading.current = false;
    }
  }, [level]);

  useEffect(() => {
    if (level === "county") return;
    const controller = new AbortController();
    loadProfiles(manifest, "tract", county, controller.signal).then(
      (value) => {
        if (controller.signal.aborted) return;
        setTracts({ status: "ready", value });
        setTract(
          value.find((row) => row[0] === requested)?.[0] ?? value[0]?.[0] ?? "",
        );
      },
      (error) => {
        if (!controller.signal.aborted) setTracts(failure(error));
      },
    );
    return () => controller.abort();
  }, [manifest, level, county, regionalAttempt, requested]);

  const rows =
    level === "county"
      ? counties
      : tracts.status === "ready"
        ? tracts.value
        : EMPTY;
  const selectedId = level === "county" ? county : tract;
  const selected = rows.find((row) => row[0] === selectedId);
  function select(id: string) {
    if (level === "county") setCounty(id);
    else setTract(id);
  }
  function changeLevel(next: Level) {
    focusMapHeading.current = true;
    setLevel(next);
    setTracts({ status: "pending" });
    setTract("");
    setSearch("");
    setPage(1);
  }

  const values = useMemo(
    () =>
      new Map(
        rows.map((row) => {
          const [estimate, , percentage] = getObservation(
            row,
            manifest,
            definition,
          );
          const value = percentage ?? estimate;
          return [
            row[0],
            {
              value: numeric(value),
              text: `${profileName(row)} · ${estimateText(value, unit)} · ${marginText(value, unit)}`,
            },
          ];
        }),
      ),
    [rows, manifest, definition, unit],
  );
  const matches = searchProfiles(rows, search).sort((left, right) => {
    if (sort !== "name") {
      const a = values.get(left[0])?.value ?? null;
      const b = values.get(right[0])?.value ?? null;
      if (a === null && b !== null) return 1;
      if (b === null && a !== null) return -1;
      if (a !== null && b !== null && a !== b)
        return sort === "highest" ? b - a : a - b;
    }
    return profileName(left).localeCompare(profileName(right), "en-US", {
      numeric: true,
    });
  });
  const pages = Math.max(1, Math.ceil(matches.length / PAGE_SIZE));
  const currentPage = Math.min(page, pages);
  const visible = matches.slice(
    (currentPage - 1) * PAGE_SIZE,
    currentPage * PAGE_SIZE,
  );
  const comparisonRows = comparison
    .map((id) => counties.find((row) => row[0] === id))
    .filter((row): row is Profile => row !== undefined);
  const withTexas =
    includeTexas && statewideProfile
      ? [...comparisonRows, statewideProfile]
      : comparisonRows;
  const countyOptions = counties
    .map((row) => ({ id: row[0], name: profileName(row) }))
    .sort((a, b) => a.name.localeCompare(b.name));
  const phase =
    level === "county"
      ? scope.county === "parish"
        ? "Parish"
        : "County"
      : "Census tract";
  const choice = definition.denominator.length > 0 ? "percent" : "";
  const exports = [
    {
      id: "selected-profile",
      label: "Selected community profile",
      rows: selected ? [selected] : [],
    },
    {
      id: "all-counties",
      label: `All ${scope.name} ${scope.county_plural}`,
      rows: counties,
    },
    ...(comparisonRows.length >= 2
      ? [
          {
            id: "county-comparison",
            label: "Selected comparison",
            rows: withTexas,
          },
        ]
      : []),
    ...(level === "tract" && rows.length
      ? [{ id: "loaded-tracts", label: "Loaded tract profiles", rows }]
      : []),
    {
      id: "filtered-indicator",
      label: "Current indicator and geographic results",
      rows: matches,
      indicator: true,
    },
  ];

  return (
    <div className="pop-stack">
      <section
        className="pop-summary"
        aria-label={`${scope.name} population release`}
      >
        <div className="pop-summary-context">
          <MapPin size={19} />
          <div>
            <strong>{scope.name} community data</strong>
            <p>Decennial counts and ACS five-year estimates</p>
          </div>
        </div>
        <div>
          <span>2020 Census</span>
          <strong>
            {statewideProfile
              ? formatMeasure(statewideProfile[3][2], "people")
              : "Unavailable"}
          </strong>
        </div>
        <div>
          <span>2020–2024 ACS</span>
          <strong>
            {statewideProfile
              ? estimateText(
                  getObservation(
                    statewideProfile,
                    manifest,
                    manifest.indicators[0] ?? density,
                  )[0],
                  "people",
                )
              : "Unavailable"}
          </strong>
        </div>
        <div>
          <span>Geographic coverage</span>
          <strong>
            {manifest.coverage.counties} {scope.county_plural}
          </strong>
        </div>
      </section>

      <div className="pop-toolbar">
        <div className="pop-tabs" role="group" aria-label="Population view">
          <button
            type="button"
            aria-pressed={mode === "browse"}
            onClick={() => setMode("browse")}
          >
            <MapPin size={16} /> Explore geography
          </button>
          <button
            type="button"
            aria-pressed={mode === "compare"}
            onClick={() => setMode("compare")}
          >
            <ChartNoAxesCombined size={16} /> Compare {scope.county_plural}
          </button>
        </div>
        <a className="text-link" href={scopedRoute("community-reports", state)}>
          Build a community report
        </a>
        <label className="pop-indicator">
          Demographic indicator
          <select
            value={indicator}
            onChange={(event) => {
              setIndicator(event.currentTarget.value);
              setPage(1);
            }}
          >
            {manifest.indicators.map((item) => (
              <option key={item.key} value={item.key}>
                {item.label}
                {item.denominator.length ? " (%)" : ""}
              </option>
            ))}
            <option value="density">{density.label}</option>
          </select>
        </label>
      </div>

      {mode === "browse" ? (
        <>
          <div className="pop-workspace" data-expanded={expanded}>
            <section
              className="panel pop-panel pop-map-panel"
              aria-labelledby="pop-map-heading"
            >
              <div className="pop-panel-title">
                <div>
                  <h2 id="pop-map-heading" tabIndex={-1} ref={mapHeading}>
                    {level === "county"
                      ? `${scope.name} ${scope.county_plural}`
                      : `${countyRow ? profileName(countyRow) : "County"} tracts`}
                  </h2>
                  <p>
                    {definition.label}
                    {choice ? " (%)" : ""} · ACS 2020–2024
                  </p>
                  {selected && (
                    <p className="pop-map-selection">
                      Selected: {profileName(selected)}
                    </p>
                  )}
                </div>
                <div className="pop-map-actions">
                  <button
                    type="button"
                    className="pop-button"
                    aria-pressed={expanded}
                    onClick={() => setExpanded((value) => !value)}
                  >
                    Wide map
                  </button>
                  {level === "tract" ? (
                    <button
                      type="button"
                      className="pop-button"
                      onClick={() => changeLevel("county")}
                    >
                      <ArrowLeft size={14} /> Counties
                    </button>
                  ) : (
                    <button
                      type="button"
                      className="pop-button pop-primary"
                      disabled={!selected}
                      onClick={() => changeLevel("tract")}
                    >
                      Explore tracts <ArrowRight size={15} />
                    </button>
                  )}
                </div>
              </div>
              {rows.length > 0 ? (
                <GeographyMap
                  key={level === "county" ? "statewide" : county}
                  manifest={manifest}
                  level={level}
                  parent={level === "county" ? state : county}
                  rows={rows}
                  selected={selectedId}
                  cuts={cutPoints}
                  values={values}
                  onSelect={select}
                />
              ) : (
                <div className="pop-map-placeholder">
                  {tracts.status === "error" ? (
                    <Retry
                      label={`Tract profiles are unavailable. ${tracts.message}`}
                      onRetry={() => {
                        setTracts({ status: "pending" });
                        setRegionalAttempt((count) => count + 1);
                      }}
                    />
                  ) : (
                    <p role="status">Loading county tract profiles…</p>
                  )}
                </div>
              )}
              <Legend
                cuts={cutPoints}
                unit={unit}
                level={level}
                state={state}
              />
              <IndicatorDefinition item={definition} />
              {level === "tract" && (
                <p className="pop-note">
                  Census tracts are statistical areas. Names and GEOIDs follow
                  the Census release.
                </p>
              )}
            </section>

            <section
              className="panel pop-panel pop-directory"
              aria-labelledby="pop-directory-heading"
            >
              <div className="pop-panel-title">
                <div>
                  <h2 id="pop-directory-heading">{phase} directory</h2>
                  <p>Choose a geography to view its profile.</p>
                </div>
              </div>
              <label className="pop-search-label">
                {phase} search
                <span className="pop-search">
                  <Search size={17} />
                  <input
                    type="search"
                    placeholder={
                      level === "county"
                        ? "Name or GEOID"
                        : "Tract name or GEOID"
                    }
                    value={search}
                    onChange={(event) => {
                      setSearch(event.currentTarget.value);
                      setPage(1);
                    }}
                  />
                </span>
              </label>
              <div className="pop-directory-controls">
                <p role="status">
                  {matches.length}{" "}
                  {level === "county" ? scope.county_plural : "tracts"}
                </p>
                <label>
                  Order by
                  <select
                    value={sort}
                    onChange={(event) => {
                      setSort(event.currentTarget.value);
                      setPage(1);
                    }}
                  >
                    <option value="name">Name</option>
                    <option value="highest">Highest value</option>
                    <option value="lowest">Lowest value</option>
                  </select>
                </label>
              </div>
              {visible.length ? (
                <ul className="pop-geographies">
                  {visible.map((row) => {
                    const [estimate, , percent] = getObservation(
                      row,
                      manifest,
                      definition,
                    );
                    return (
                      <li key={row[0]}>
                        <button
                          type="button"
                          aria-pressed={selectedId === row[0]}
                          onClick={() => select(row[0])}
                        >
                          <span>
                            <strong>{profileName(row)}</strong>
                            <small>{row[0]}</small>
                          </span>
                          <span>
                            {estimateText(percent ?? estimate, unit)}
                            <small>
                              {marginText(percent ?? estimate, unit)}
                            </small>
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <p className="pop-note">
                  {rows.length
                    ? "No matching geographic names or GEOIDs."
                    : "Geographies will appear here when loaded."}
                </p>
              )}
              {pages > 1 && (
                <div className="pop-pagination">
                  <button
                    type="button"
                    className="pop-button"
                    disabled={currentPage === 1}
                    onClick={() => setPage(currentPage - 1)}
                    aria-label="Previous geographies"
                  >
                    <ArrowLeft size={16} />
                  </button>
                  <span>
                    Page {currentPage} of {pages}
                  </span>
                  <button
                    type="button"
                    className="pop-button"
                    disabled={currentPage === pages}
                    onClick={() => setPage(currentPage + 1)}
                    aria-label="Next geographies"
                  >
                    <ArrowRight size={16} />
                  </button>
                </div>
              )}
              {selected && (
                <div className="pop-directory-selection">
                  <strong>{profileName(selected)}</strong>
                  <a
                    href="#community-profile"
                    onClick={(event) => {
                      event.preventDefault();
                      document
                        .getElementById("community-profile-heading")
                        ?.focus();
                      document
                        .getElementById("community-profile")
                        ?.scrollIntoView({ block: "start" });
                    }}
                  >
                    View profile <ArrowRight size={15} />
                  </a>
                </div>
              )}
            </section>
          </div>
          {selected && (
            <CommunityProfile
              key={selected[0]}
              profile={selected}
              manifest={manifest}
            />
          )}
          {level === "tract" && selected && countyRow && statewideProfile && (
            <ComparisonTable
              manifest={manifest}
              rows={[selected, countyRow, statewideProfile]}
              definition={definition}
              heading={`Tract, ${scope.county}, and ${scope.name}`}
            />
          )}
        </>
      ) : (
        <>
          <section
            className="panel pop-panel pop-compare-controls"
            aria-labelledby="compare-picker-heading"
          >
            <h2 id="compare-picker-heading">
              Choose {scope.county_plural} to compare
            </h2>
            <p>
              Compare two or three {scope.county_plural} using the same ACS
              indicator and period.
            </p>
            <div className="pop-compare-fields">
              {comparison.map((id, index) => (
                <label key={index}>
                  County {index + 1}
                  {index === 2 ? " (optional)" : ""}
                  <select
                    value={id}
                    onChange={(event) => {
                      const next = event.currentTarget.value;
                      setComparison((ids) =>
                        ids.map((item, position) =>
                          position === index ? next : item,
                        ),
                      );
                    }}
                  >
                    <option value="">Choose a {scope.county}</option>
                    {countyOptions.map((option) => (
                      <option
                        key={option.id}
                        value={option.id}
                        disabled={
                          option.id !== id && comparison.includes(option.id)
                        }
                      >
                        {option.name}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
            <label className="pop-check">
              <input
                type="checkbox"
                checked={includeTexas}
                onChange={(event) =>
                  setIncludeTexas(event.currentTarget.checked)
                }
              />{" "}
              Include the {scope.name} statewide estimate
            </label>
          </section>
          {comparisonRows.length >= 2 ? (
            <ComparisonTable
              rows={withTexas}
              manifest={manifest}
              definition={definition}
              heading="County comparison"
            />
          ) : (
            <div className="panel pop-panel pop-message" role="status">
              Select at least two {scope.county_plural} to compare their
              estimates.
            </div>
          )}
        </>
      )}

      <ExportPanel
        manifest={manifest}
        definition={definition}
        options={exports}
      />
      <p className="pop-note pop-attribution">
        {manifest.attribution} Population data describe aggregate community
        characteristics. Facility access and healthcare need require separate
        evidence.
      </p>
    </div>
  );
}
