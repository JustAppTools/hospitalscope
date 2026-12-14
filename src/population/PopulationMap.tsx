import { memo, useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import type { Display } from "./dataset";
import { classIndex, palette } from "./measures";

type Props = {
  display: Display;
  selected: string;
  selectedIds?: ReadonlySet<string>;
  label: string;
  cuts: number[];
  values: Map<string, { value: number | null; text: string }>;
  select: (geoid: string) => void;
};

function isSelected(geoid: string, props: Props) {
  return props.selected === geoid || Boolean(props.selectedIds?.has(geoid));
}

function style(geoid: string, props: Props): L.PathOptions {
  const selected = isSelected(geoid, props);
  const value = props.values.get(geoid)?.value ?? null;
  return {
    color: selected ? "#874c12" : "#66596e",
    weight: selected ? 3 : 0.8,
    fillColor:
      value === null ? "#e6dfd4" : palette[classIndex(value, props.cuts)],
    fillOpacity: 1,
    dashArray: value === null ? "3 3" : undefined,
  };
}

export default memo(function PopulationMap(props: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const layer = useRef<L.GeoJSON | null>(null);
  const current = useRef(props);

  useEffect(() => {
    current.current = props;
  }, [props]);

  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    const view = L.map(node, {
      zoomSnap: 0.25,
      zoomAnimation: false,
      scrollWheelZoom: false,
      minZoom: 3,
      maxZoom: 15,
      keyboard: true,
    });
    view.attributionControl
      .setPrefix(false)
      .addAttribution("U.S. Census Bureau · TIGER/Line 2024");
    map.current = view;
    const observer = new ResizeObserver(() =>
      view.invalidateSize({ pan: false }),
    );
    observer.observe(node);
    return () => {
      observer.disconnect();
      view.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    const view = map.current;
    if (!view) return;
    const shapes = L.geoJSON(props.display, {
      style: (feature) =>
        style(feature?.properties.geoid ?? "", current.current),
      onEachFeature: (feature, path) => {
        const id = feature.properties.geoid;
        path.on("click", () => current.current.select(id));
        path.bindTooltip(
          () => {
            const text = document.createElement("span");
            text.textContent = current.current.values.get(id)?.text ?? id;
            return text;
          },
          { sticky: true },
        );
      },
    }).addTo(view);
    view.fitBounds(shapes.getBounds(), { padding: [17, 17], animate: false });
    layer.current = shapes;
    return () => {
      shapes.remove();
      layer.current = null;
    };
  }, [props.display]);

  useEffect(() => {
    const shapes = layer.current;
    if (!shapes) return;
    shapes.setStyle((feature) => style(feature?.properties.geoid ?? "", props));
    shapes.eachLayer((path) => {
      if (
        path instanceof L.Path &&
        "feature" in path &&
        isSelected(
          (path.feature as { properties: { geoid: string } }).properties.geoid,
          props,
        )
      )
        path.bringToFront();
    });
  }, [props]);

  function reset() {
    const shapes = layer.current;
    if (shapes)
      map.current?.stop().fitBounds(shapes.getBounds(), {
        padding: [17, 17],
        animate: false,
      });
  }

  return (
    <div className="pop-map-frame">
      <div
        ref={ref}
        className="pop-map"
        role="region"
        aria-label={props.label}
      />
      <button type="button" className="pop-map-reset" onClick={reset}>
        Reset map
      </button>
    </div>
  );
});
