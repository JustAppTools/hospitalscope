import { lazy, Suspense, useCallback, useMemo, useState } from "react";
import { useResource } from "../finance/useResource";
import { isState, scopedRoute, scopes, type StateCode } from "../pilot/scopes";
import geographyIndex from "../pilot/geography-index.json";
import type { Display } from "../population/dataset";
import {
  classIndex,
  estimateText,
  formatMeasure,
  numeric,
  palette,
  profileName,
} from "../population/measures";
import "../population/population.css";
import { measure } from "./analytics";
import type { ResearchRelease } from "./load";
import { mapIndicators, type Definition } from "./protocol";

const PopulationMap = lazy(() => import("../population/PopulationMap"));
const countyId = (geoid: string) => geoid.slice(0, 5);

function Legend({ cuts, unit }: { cuts: number[]; unit: string }) {
  return (
    <ul className="community-legend" aria-label="Map legend">
      {palette.slice(0, cuts.length + 1).map((color, index) => (
        <li key={color}>
          <i style={{ background: color }} />
          {index === 0
            ? `≤ ${formatMeasure(cuts[0]!, unit)}`
            : index === cuts.length
              ? `> ${formatMeasure(cuts[index - 1]!, unit)}`
              : `> ${formatMeasure(cuts[index - 1]!, unit)} to ${formatMeasure(cuts[index]!, unit)}`}
        </li>
      ))}
      <li>
        <i className="community-map-missing" /> Unavailable
      </li>
      <li>
        <i className="community-map-selected" /> Study selection
      </li>
    </ul>
  );
}

export function Atlas({
  release,
  study,
  add,
}: {
  release: ResearchRelease;
  study: string[];
  add: (id: string) => void;
}) {
  const [parent, setParent] = useState<string>(release.state);
  const scope = scopes[release.state];
  const [key, setKey] = useState("uninsured");
  const [inspected, inspect] = useState("");
  const [query, setQuery] = useState("");
  const [visible, setVisible] = useState(12);
  const [showMap, setShowMap] = useState(false);
  const countyIndex = geographyIndex.counties[release.state] as [
    string,
    string,
  ][];
  const definition = mapIndicators.find((item) => item.key === key)!;
  const loadRows = useCallback(
    async (signal: AbortSignal) => {
      if (parent !== release.state) return release.getTracts(parent, signal);
      return showMap
        ? (await release.getCounties(signal)).filter(
            (row) => row[0] !== release.state,
          )
        : null;
    },
    [release, parent, showMap],
  );
  const rows = useResource(loadRows);
  const loadBoundaries = useCallback(
    (signal: AbortSignal) =>
      showMap ? release.getDisplay(parent, signal) : Promise.resolve(null),
    [release, parent, showMap],
  );
  const boundaries = useResource(loadBoundaries);
  const level = parent === release.state ? "county" : "tract";
  const cuts = release.manifest.classification[level][key]!;
  const values = useMemo(
    () =>
      new Map(
        rows.value?.map((row) => {
          const item = measure(definition, [row], release.manifest);
          return [
            row[0],
            {
              value: numeric(item.value),
              text: `${profileName(row)} · ${estimateText(item.value, item.unit)}`,
              unit: item.unit,
            },
          ];
        }),
      ),
    [definition, release, rows.value],
  );
  const unit = values.values().next().value?.unit ?? "";
  const selectedIds = useMemo(
    () => new Set(study.map((id) => (level === "county" ? countyId(id) : id))),
    [study, level],
  );
  const entries = rows.value ?? (parent === release.state ? countyIndex : []);
  const matches = entries.filter((row) =>
    `${row[0]} ${row[1]}`.toLowerCase().includes(query.trim().toLowerCase()),
  );

  return (
    <section className="community-panel" aria-labelledby="community-atlas">
      <div className="community-section-title">
        <h2 id="community-atlas">Study area atlas</h2>
        <a href={scopedRoute("community-population-explorer", release.state)}>
          Population Explorer
        </a>
      </div>
      <div className="community-atlas-controls">
        <label>
          Map geography
          <select
            value={parent}
            onChange={(event) => {
              setParent(event.target.value);
              setShowMap(true);
              inspect("");
              setQuery("");
              setVisible(12);
            }}
          >
            <option value={release.state}>
              {scope.name} {scope.county_plural}
            </option>
            {countyIndex.map((row) => (
              <option key={row[0]} value={row[0]}>
                {profileName(row)} tracts
              </option>
            ))}
          </select>
        </label>
        <label>
          Map indicator
          <select value={key} onChange={(event) => setKey(event.target.value)}>
            {mapIndicators.map((item) => (
              <option key={item.key} value={item.key}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {!showMap ? (
        <button type="button" onClick={() => setShowMap(true)}>
          Load atlas map
        </button>
      ) : boundaries.error ? (
        <p role="alert">
          {boundaries.error}{" "}
          <button type="button" onClick={boundaries.retry}>
            Retry map
          </button>
        </p>
      ) : boundaries.value && rows.value && unit ? (
        <>
          <Suspense fallback={<p role="status">Loading interactive map…</p>}>
            <PopulationMap
              display={boundaries.value}
              selected={inspected}
              selectedIds={selectedIds}
              values={values}
              select={inspect}
              cuts={cuts}
              label={`Study area choropleth, ${definition.label}`}
            />
          </Suspense>
          <Legend cuts={cuts} unit={unit} />
        </>
      ) : (
        !rows.error && <p role="status">Loading Census map…</p>
      )}
      {rows.error ? (
        <p role="alert">
          {rows.error}{" "}
          <button type="button" onClick={rows.retry}>
            Retry geography list
          </button>
        </p>
      ) : (
        <div className="community-geographic-list">
          {inspected && values.has(inspected) && (
            <div className="community-inspected">
              <span>{values.get(inspected)?.text}</span>
              <button type="button" onClick={() => add(inspected)}>
                Add selected geography
              </button>
            </div>
          )}
          <label>
            Find a geography by name or GEOID
            <input
              type="search"
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setVisible(12);
              }}
            />
          </label>
          <div
            className="community-scroll"
            role="region"
            aria-label="Geographic selection table"
            tabIndex={0}
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">Geography</th>
                  <th scope="col">{definition.label}</th>
                  <th scope="col">Study area</th>
                </tr>
              </thead>
              <tbody>
                {matches.slice(0, visible).map((row) => (
                  <tr key={row[0]} data-inspected={inspected === row[0]}>
                    <th scope="row">
                      <button
                        className="community-text-button"
                        type="button"
                        onClick={() => {
                          inspect(row[0]);
                          setShowMap(true);
                        }}
                      >
                        {profileName(row)}
                      </button>
                      <small>{row[0]}</small>
                    </th>
                    <td>
                      {values.get(row[0])?.text.split(" · ").at(-1) ?? "—"}
                    </td>
                    <td>
                      {study.includes(row[0]) ? (
                        "Included"
                      ) : (
                        <button
                          type="button"
                          onClick={() => add(row[0])}
                          aria-label={`Add ${profileName(row)} to study area`}
                        >
                          Add
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {rows.value && matches.length === 0 && (
            <p>No matching geographies.</p>
          )}
          {matches.length > visible && (
            <button
              type="button"
              onClick={() => setVisible((value) => value + 12)}
            >
              Show more geographies ({matches.length - visible})
            </button>
          )}
        </div>
      )}
    </section>
  );
}

type Feature = Display["features"][number];
function rings(feature: Feature) {
  const geometry = feature.geometry;
  return geometry.type === "Polygon"
    ? geometry.coordinates
    : geometry.coordinates.flat();
}

type ReportMapProps = {
  release: ResearchRelease;
  study: string[];
  definition: Definition;
};

export function ReportMap({ release, study, definition }: ReportMapProps) {
  const states = [...new Set(study.map((id) => id.slice(0, 2)))].filter(
    isState,
  );
  return states.map((state) => (
    <StateReportMap
      key={state}
      state={state}
      release={release}
      study={study.filter((id) => id.startsWith(state))}
      definition={definition}
    />
  ));
}

function StateReportMap({
  release,
  study,
  definition,
  state,
}: ReportMapProps & { state: StateCode }) {
  const counties = study.filter((id) => id.length === 5);
  const tractParents = [
    ...new Set(study.filter((id) => id.length === 11).map(countyId)),
  ];
  const load = useCallback(
    async (signal: AbortSignal) => {
      const selected = await release.forState(state, signal);
      const parents = [
        ...new Set(study.filter((id) => id.length === 11).map(countyId)),
      ];
      const statewide = study.some((id) => id.length !== 11);
      const [base, tracts, baseRows, rows] = await Promise.all([
        statewide ? selected.getDisplay(state, signal) : null,
        Promise.all(parents.map((id) => selected.getDisplay(id, signal))),
        statewide ? selected.getCounties(signal) : [selected.profile],
        Promise.all(parents.map((id) => selected.getTracts(id, signal))),
      ]);
      return {
        county: base?.features ?? [],
        tracts: tracts.flatMap((display) => display.features),
        profiles: new Map(
          [baseRows, ...rows].flat().map((row) => [row[0], row]),
        ),
        manifest: selected.manifest,
      };
    },
    [release, study, state],
  );
  const resource = useResource(load);
  if (resource.error)
    return (
      <p role="alert">
        Report map unavailable. {resource.error}{" "}
        <button
          type="button"
          className="community-screen"
          onClick={resource.retry}
        >
          Retry report map
        </button>
      </p>
    );
  if (!resource.value) return <p role="status">Loading report map…</p>;
  const { county, tracts, profiles, manifest } = resource.value;
  const statewide = study.includes(state);
  const focus = new Set([...counties, ...tractParents]);
  const features = [
    ...county.filter(
      (feature) => statewide || focus.has(feature.properties.geoid),
    ),
    ...tracts,
  ];
  const level = counties.length || statewide ? "county" : "tract";
  const cuts = manifest.classification[level][definition.key]!;
  let west = Infinity,
    east = -Infinity,
    south = Infinity,
    north = -Infinity;
  for (const point of features.flatMap((feature) => rings(feature).flat())) {
    west = Math.min(west, point[0]);
    east = Math.max(east, point[0]);
    south = Math.min(south, point[1]);
    north = Math.max(north, point[1]);
  }
  if (!features.length)
    return <p>The released map has no shapes for this selection.</p>;
  const correction = Math.cos(((north + south) * Math.PI) / 360);
  const scale = Math.min(
    570 / ((east - west) * correction),
    295 / (north - south),
  );
  const path = (feature: Feature) =>
    rings(feature)
      .map(
        (ring) =>
          ring
            .map(
              ([x, y], i) =>
                `${i ? "L" : "M"}${(300 + (x - (west + east) / 2) * scale * correction).toFixed(2)},${(160 - (y - (north + south) / 2) * scale).toFixed(2)}`,
            )
            .join("") + "Z",
      )
      .join("");
  const units = measure(
    definition,
    [profiles.values().next().value!],
    manifest,
  ).unit;
  return (
    <figure className="community-figure">
      <svg
        viewBox="0 0 600 320"
        role="img"
        aria-label={`Map of ${definition.label.toLowerCase()} in the study geography. Complete identifiers are in the geography table.`}
      >
        {features.map((feature) => {
          const id = feature.properties.geoid;
          const highlighted = study.includes(id);
          const row = profiles.get(id);
          const isContext =
            level === "county" ? id.length === 11 : id.length !== 11;
          const value =
            row && !isContext
              ? numeric(measure(definition, [row], manifest).value)
              : null;
          return (
            <path
              key={id}
              d={path(feature)}
              fillRule="evenodd"
              fill={
                isContext
                  ? "none"
                  : value === null
                    ? "#e6dfd4"
                    : palette[classIndex(value, cuts)]
              }
              stroke={highlighted ? "#874c12" : "#66596e"}
              strokeWidth={highlighted ? 2 : 0.65}
              strokeDasharray={!isContext && value === null ? "3 2" : undefined}
            />
          );
        })}
      </svg>
      <figcaption>
        {definition.label} · {scopes[state].name}{" "}
        {level === "county" ? scopes[state].county : "tract"} classification ·
        2024 TIGER/Line display boundaries. Outlines show study members.
      </figcaption>
      <Legend cuts={cuts} unit={units} />
    </figure>
  );
}
