import { useCallback, useState } from "react";
import { useResource } from "../finance/useResource";
import { sourceNames } from "../provider/dataset";
import { pilotSearch } from "./assets";
import geographyIndex from "./geography-index.json";
import { scopedRoute, scopes, stateCodes, type StateCode } from "./scopes";

const requested = (key: string, value: string) =>
  new URLSearchParams({ [key]: value });

export default function PilotSearch({ state }: { state: StateCode }) {
  const [query, setQuery] = useState("");
  const [providerScope, setProviderScope] = useState<StateCode | "pilot">(
    state,
  );
  const [enabled, setEnabled] = useState(false);
  const [mode, setMode] = useState<"geography" | "provider">("geography");
  const load = useCallback(
    async (signal: AbortSignal) => {
      if (!enabled || mode !== "provider") return null;
      const selected = providerScope === "pilot" ? stateCodes : [providerScope];
      return (
        await Promise.all(
          selected.map(async (fips) => {
            const rows = await pilotSearch(fips, signal);
            return rows.map(([ccn, name, city, source]) => ({
              fips,
              ccn,
              name,
              city,
              source,
            }));
          }),
        )
      ).flat();
    },
    [enabled, mode, providerScope],
  );
  const resource = useResource(load);
  const term = query.trim().toLocaleLowerCase("en-US");
  const locations =
    term && mode === "geography"
      ? stateCodes
          .flatMap((fips) =>
            [[fips, scopes[fips].name], ...geographyIndex.counties[fips]].map(
              ([id, name]) => ({ fips, id: id!, name: name! }),
            ),
          )
          .filter(({ id, name }) =>
            `${id} ${name}`.toLocaleLowerCase("en-US").includes(term),
          )
      : [];
  const matches =
    term && resource.value
      ? resource.value.filter(({ ccn, name, city }) =>
          `${ccn} ${name} ${city ?? ""}`
            .toLocaleLowerCase("en-US")
            .includes(term),
        )
      : [];
  return (
    <section
      className="panel info-section"
      aria-labelledby="pilot-search-title"
    >
      <h2 id="pilot-search-title">Search the pilot</h2>
      <div className="research-search">
        <label>
          Search for
          <select
            value={mode}
            onChange={(event) => {
              setMode(
                event.target.value === "provider" ? "provider" : "geography",
              );
              setEnabled(false);
            }}
          >
            <option value="geography">State, county or parish</option>
            <option value="provider">CMS provider observation</option>
          </select>
        </label>
        {mode === "provider" && (
          <label>
            Provider search coverage
            <select
              value={providerScope}
              onChange={(event) => {
                setEnabled(false);
                setProviderScope(event.target.value as StateCode | "pilot");
              }}
            >
              {stateCodes.map((id) => (
                <option value={id} key={id}>
                  {scopes[id].name}
                </option>
              ))}
              <option value="pilot">All three pilot states</option>
            </select>
          </label>
        )}
        <label>
          Name or exact identifier
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        {mode === "provider" && (
          <button
            type="button"
            className="button secondary"
            onClick={() => setEnabled(true)}
          >
            Load provider search
          </button>
        )}
      </div>
      {mode === "provider" &&
        enabled &&
        (resource.error ? (
          <p role="alert">
            {resource.error}{" "}
            <button type="button" onClick={resource.retry}>
              Retry search
            </button>
          </p>
        ) : resource.value ? (
          <p role="status">{matches.length} matching source observations</p>
        ) : (
          <p role="status">Loading compact provider indexes…</p>
        ))}
      {mode === "geography" && term && (
        <p role="status">{locations.length} matching geographies</p>
      )}
      <ul className="research-search-results">
        {mode === "geography"
          ? locations.slice(0, 15).map(({ id, name, fips }) => (
              <li key={id}>
                <a
                  href={scopedRoute(
                    "community-population-explorer",
                    fips,
                    requested("geoid", id),
                  )}
                >
                  {name}
                </a>{" "}
                · {id}
              </li>
            ))
          : matches.slice(0, 15).map(({ ccn, name, city, source, fips }, i) => (
              <li key={i}>
                <a
                  href={scopedRoute(
                    "provider-explorer",
                    fips,
                    requested("ccn", ccn),
                  )}
                >
                  {name}
                </a>{" "}
                · {ccn} · {city ? `${city}, ` : ""}
                {scopes[fips].name} · {sourceNames[source]}
              </li>
            ))}
      </ul>
    </section>
  );
}
