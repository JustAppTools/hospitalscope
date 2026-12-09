import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import type { FeatureCollection } from "geojson";
import { Crosshair, Minus, Plus } from "lucide-react";
import type {
  Coordinates,
  HospitalFacility,
  PopulationImpact,
} from "../domain/models";
import { countLabel, facilityStatusLabel } from "../ui/labels";

interface AccessMapProps {
  facilities: readonly HospitalFacility[];
  impacts?: readonly PopulationImpact[];
  selectedId: string;
  closedId?: string | null;
  showAssignments?: boolean;
  onSelect: (id: string) => void;
}

const texasBounds = L.latLngBounds([25.74, -106.65], [36.51, -93.45]);
const locations: readonly [string, number, number, boolean?][] = [
  ["TEXAS", 32.0, -100.27, true],
  ["NEW MEXICO", 34.59, -106.02, true],
  ["OKLAHOMA", 35.64, -97.35, true],
  ["LOUISIANA", 31.24, -91.9, true],
  ["MEXICO", 26.55, -103.15, true],
  ["GULF OF MEXICO", 26.18, -93.85, true],
  ["Amarillo", 35.22, -101.83],
  ["Lubbock", 33.58, -101.85],
  ["El Paso", 31.76, -106.48],
  ["Dallas", 32.78, -96.8],
  ["Austin", 30.27, -97.74],
  ["Houston", 29.76, -95.37],
  ["San Antonio", 29.42, -98.49],
  ["Corpus Christi", 27.8, -97.4],
];

const toLatLng = ({ latitude, longitude }: Coordinates): L.LatLngTuple => [
  latitude,
  longitude,
];

function fitTexas(map: L.Map) {
  const padding = map.getSize().x < 400 ? 20 : 29;
  map.fitBounds(texasBounds, { padding: [padding, padding], animate: false });
}

async function loadBoundary(
  file: string,
  signal: AbortSignal,
): Promise<FeatureCollection> {
  const response = await fetch(
    `${import.meta.env.BASE_URL}geography/${file}.geojson`,
    { signal },
  );
  if (!response.ok) throw new Error("Geographic context could not be loaded.");
  const data: unknown = await response.json();
  if (
    !data ||
    typeof data !== "object" ||
    !("type" in data) ||
    data.type !== "FeatureCollection" ||
    !("features" in data) ||
    !Array.isArray(data.features) ||
    !data.features.length
  ) {
    throw new Error("Geographic context has an invalid format.");
  }
  return data as FeatureCollection;
}

function addLabels(map: L.Map) {
  for (const [label, lat, lng, regional] of locations) {
    L.marker([lat, lng], {
      interactive: false,
      keyboard: false,
      icon: L.divIcon({
        className: regional ? "map-region-label" : "map-place-label",
        html: label,
        iconSize: [0, 0],
      }),
    }).addTo(map);
  }
}

function bindTooltip(layer: L.Layer, value: string) {
  const content = document.createElement("span");
  content.textContent = value;
  layer.bindTooltip(content, { direction: "top", offset: [0, -7] });
}

export function AccessMap({
  facilities,
  impacts,
  selectedId,
  closedId,
  showAssignments = false,
  onSelect,
}: AccessMapProps) {
  const element = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markerLayers = useRef(new Map<string, L.Marker>());
  const [boundaryStatus, setBoundaryStatus] = useState<
    "loading" | "ready" | "degraded"
  >("loading");

  useEffect(() => {
    if (!element.current) return;
    const controller = new AbortController();
    const map = L.map(element.current, {
      zoomControl: false,
      attributionControl: false,
      scrollWheelZoom: false,
      zoomSnap: 0,
      zoomDelta: 0.65,
      minZoom: 4,
      maxZoom: 12,
      maxBounds: [
        [15, -122],
        [45, -80],
      ],
      maxBoundsViscosity: 0.85,
      zoomAnimation: false,
    });
    mapRef.current = map;
    const mapElement = map.getContainer();
    mapElement.addEventListener("keydown", handleMapKey);
    function handleMapKey(event: KeyboardEvent) {
      if (
        event.target === mapElement &&
        ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(event.key)
      ) {
        event.preventDefault();
      }
    }

    fitTexas(map);
    addLabels(map);
    const contextPane = map.createPane("geography");
    contextPane.style.zIndex = "300";
    contextPane.style.pointerEvents = "none";
    const geographies = [
      loadBoundary("region", controller.signal).then((data) => {
        if (controller.signal.aborted) return;
        L.geoJSON(data, {
          pane: "geography",
          interactive: false,
          style: (feature) =>
            feature?.properties?.STATEFP === "48"
              ? {
                  color: "#7094ae",
                  opacity: 0.82,
                  weight: 1.25,
                  fillColor: "#243e5b",
                  fillOpacity: 0.98,
                }
              : {
                  color: "#3e5874",
                  opacity: 0.65,
                  weight: 0.8,
                  fillColor: "#182c45",
                  fillOpacity: 0.88,
                },
        })
          .addTo(map)
          .bringToBack();
      }),
      loadBoundary("texas-counties", controller.signal).then((data) => {
        if (controller.signal.aborted) return;
        L.geoJSON(data, {
          pane: "geography",
          interactive: false,
          style: { color: "#65829e", opacity: 0.34, weight: 0.55, fill: false },
        }).addTo(map);
      }),
    ];
    void Promise.allSettled(geographies).then((layers) => {
      if (!controller.signal.aborted) {
        setBoundaryStatus(
          layers.every(({ status }) => status === "fulfilled")
            ? "ready"
            : "degraded",
        );
      }
    });
    const observer = new ResizeObserver(() =>
      map.invalidateSize({ pan: false }),
    );
    observer.observe(map.getContainer());
    return () => {
      controller.abort();
      observer.disconnect();
      mapElement.removeEventListener("keydown", handleMapKey);
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const layers = L.layerGroup().addTo(map);
    const known = new Map(
      facilities.map((facility) => [facility.id, facility]),
    );
    for (const impact of impacts ?? []) {
      const { unit, scenario, outcome } = impact;
      const location = toLatLng(unit.coordinates);
      const affected = outcome !== "unchanged";
      const color = affected ? "#ffbb7d" : "#9fc8fc";
      if (showAssignments && scenario.kind === "reachable") {
        const hospital = known.get(scenario.facilityId);
        if (hospital) {
          L.polyline([location, toLatLng(hospital.coordinates)], {
            color,
            opacity: affected ? 0.94 : 0.48,
            weight: affected ? 1.55 : 1,
            dashArray: "4 4",
            interactive: false,
          }).addTo(layers);
        }
      }
      const dot = L.marker(location, {
        keyboard: false,
        icon: L.divIcon({
          className: `population-location ${affected ? "population-location--affected" : ""}`,
          iconSize: [10, 10],
          iconAnchor: [5, 5],
        }),
      }).addTo(layers);
      bindTooltip(
        dot,
        `${unit.name} · ${countLabel(unit.population)} synthetic residents`,
      );
    }
    return () => {
      layers.remove();
    };
  }, [facilities, impacts, showAssignments]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const layers = L.layerGroup().addTo(map);
    const markers = markerLayers.current;
    for (const facility of facilities) {
      const state = facility.id === closedId ? "closed" : facility.status;
      const description =
        state === "closed"
          ? "Hypothetical closure"
          : facilityStatusLabel[state];
      const marker = L.marker(toLatLng(facility.coordinates), {
        title: `${facility.name} — ${description}`,
        icon: L.divIcon({
          html: '<span class="hospital-glyph" aria-hidden="true"></span>',
          className: `hospital-marker hospital-marker--${state}`,
          iconSize: [22, 22],
          iconAnchor: [11, 11],
        }),
        zIndexOffset: 200,
      }).addTo(layers);
      marker.on("click", () => onSelect(facility.id));
      const button = marker.getElement();
      button?.setAttribute(
        "aria-label",
        `Select ${facility.name} on map (${description.toLowerCase()})`,
      );
      button?.setAttribute("aria-pressed", "false");
      button?.addEventListener("keydown", (event) => {
        if (event.key === " ") {
          event.preventDefault();
          onSelect(facility.id);
        }
      });
      bindTooltip(marker, `${facility.name} · ${description}`);
      markers.set(facility.id, marker);
    }
    return () => {
      layers.remove();
      markers.clear();
    };
  }, [closedId, facilities, onSelect]);

  useEffect(() => {
    for (const [id, marker] of markerLayers.current) {
      const selected = id === selectedId;
      marker.getElement()?.setAttribute("aria-pressed", String(selected));
      marker
        .getElement()
        ?.classList.toggle("hospital-marker--selected", selected);
      marker.setZIndexOffset(selected ? 400 : 200);
    }
  }, [selectedId, facilities, closedId, onSelect]);

  return (
    <div className="map-field">
      <div
        ref={element}
        className="map-viewport"
        aria-label="Interactive Texas map"
        role="region"
      />
      {boundaryStatus === "loading" && (
        <p className="map-notice" role="status">
          Loading geographic context…
        </p>
      )}
      {boundaryStatus === "degraded" && (
        <p className="map-notice" role="status">
          Some boundaries are unavailable. Facility points and calculations
          remain available.
        </p>
      )}
      <div className="map-tools" role="group" aria-label="Map controls">
        <button
          type="button"
          aria-label="Zoom in"
          title="Zoom in"
          onClick={() => mapRef.current?.zoomIn()}
        >
          <Plus size={17} />
        </button>
        <button
          type="button"
          aria-label="Zoom out"
          title="Zoom out"
          onClick={() => mapRef.current?.zoomOut()}
        >
          <Minus size={17} />
        </button>
        <button
          type="button"
          aria-label="Reset map view"
          title="Reset map view"
          onClick={() => {
            if (mapRef.current) fitTexas(mapRef.current);
          }}
        >
          <Crosshair size={16} />
        </button>
      </div>
      <ul className="map-legend" aria-label="Map legend">
        <li>
          <span className="legend-hospital legend-hospital--available" />
          Available hospital
        </li>
        <li>
          <span className="legend-hospital legend-hospital--inactive" />
          Unavailable or unknown
        </li>
        {impacts && (
          <li>
            <span className="legend-point" />
            Population point
          </li>
        )}
        {closedId && (
          <li>
            <span className="legend-hospital legend-hospital--closed" />
            Hypothetical closure
          </li>
        )}
        {closedId && (
          <li>
            <span className="legend-point legend-point--affected" />
            Affected point
          </li>
        )}
      </ul>
      <a
        className="map-attribution"
        href="https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html"
      >
        U.S. Census Bureau boundaries
      </a>
    </div>
  );
}
