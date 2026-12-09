import { useCallback, useState } from "react";
import { Building2, Search } from "lucide-react";
import {
  facilityClasses,
  type AccessibilityDataset,
  type FacilityClass,
} from "../domain/models";
import { AccessMap } from "../map/AccessMap";
import { FacilityDetails } from "./FacilityDetails";
import { facilityClassLabel, facilityStatusLabel } from "./labels";

export function Explorer({ dataset }: { dataset: AccessibilityDataset }) {
  const [query, setQuery] = useState("");
  const [classification, setClassification] = useState<FacilityClass | "">("");
  const [availableOnly, setAvailableOnly] = useState(false);
  const [selectedId, setSelectedId] = useState("");
  const select = useCallback((id: string) => setSelectedId(id), []);
  const search = query.trim().toLowerCase();
  const facilities = dataset.facilities.filter(
    (facility) =>
      (!classification || classification === facility.classification) &&
      (!availableOnly || facility.status === "available") &&
      `${facility.name} ${facility.area}`.toLowerCase().includes(search),
  );
  const selected = facilities.find(({ id }) => id === selectedId);

  return (
    <div className="workspace-grid explorer-grid">
      <section
        className="panel map-panel"
        aria-labelledby="explorer-map-heading"
      >
        <header className="panel-head">
          <div>
            <h2 id="explorer-map-heading">Texas hospital map</h2>
            <p>Select a marker to inspect a synthetic facility.</p>
          </div>
        </header>
        <AccessMap
          facilities={facilities}
          selectedId={selected?.id ?? ""}
          onSelect={select}
        />
        <footer className="panel-foot">
          <span>Texas · Synthetic hospital locations</span>
          <span>{facilities.length} visible</span>
        </footer>
      </section>
      <section
        className="panel explorer-search"
        aria-labelledby="facility-search-heading"
      >
        <header className="panel-head">
          <div>
            <h2 id="facility-search-heading">Find a facility</h2>
            <p>Search by facility name or region.</p>
          </div>
        </header>
        <div className="explorer-body">
          <label className="field">
            <span>Facility search</span>
            <span className="input-with-icon">
              <Search size={17} />
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.currentTarget.value)}
                placeholder="Search hospitals"
              />
            </span>
          </label>
          <label className="field">
            <span>Classification</span>
            <select
              value={classification}
              onChange={(event) => {
                const value = event.currentTarget.value;
                setClassification(
                  facilityClasses.find((item) => item === value) ?? "",
                );
              }}
            >
              <option value="">All facility types</option>
              {facilityClasses.map((item) => (
                <option key={item} value={item}>
                  {facilityClassLabel[item]}
                </option>
              ))}
            </select>
          </label>
          <label className="check-field">
            <input
              type="checkbox"
              checked={availableOnly}
              onChange={(event) =>
                setAvailableOnly(event.currentTarget.checked)
              }
            />{" "}
            Available facilities only
          </label>
          {selected && <FacilityDetails facility={selected} />}
          <p className="result-count" role="status">
            {facilities.length}{" "}
            {facilities.length === 1 ? "facility" : "facilities"} found
          </p>
          {facilities.length ? (
            <ul className="facility-results" aria-label="Matching facilities">
              {facilities.map((facility) => (
                <li key={facility.id}>
                  <button
                    type="button"
                    aria-pressed={selectedId === facility.id}
                    onClick={() => select(facility.id)}
                  >
                    <Building2 size={16} />
                    <span>
                      <strong>{facility.name}</strong>
                      <small>
                        {facility.area} · {facilityStatusLabel[facility.status]}
                      </small>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="empty-note">
              No facilities match your search and filters.
            </p>
          )}
          {(query || classification || availableOnly) && (
            <button
              type="button"
              className="button secondary full"
              onClick={() => {
                setQuery("");
                setClassification("");
                setAvailableOnly(false);
              }}
            >
              Clear search and filters
            </button>
          )}
        </div>
      </section>
    </div>
  );
}
