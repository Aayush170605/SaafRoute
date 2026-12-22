import { useEffect, useRef } from "react";
import { type GeoJSONSource, LngLatBounds, Map, Marker, NavigationControl, Popup, setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import "maplibre-gl/dist/maplibre-gl.css";
import type { Incident, Position, Route } from "./api";
import { colorOf } from "./colors";
import { clock, PROBLEM_NAMES } from "./text";

setWorkerUrl(workerUrl); // MapLibre draws in a background worker, which the bundler puts in its own file

type Props = { routes: Route[]; chosen: number; start: Position | null; end: Position | null; problems: Incident[]; problemAt: Position | null; onPick: (p: Position) => void };

// React decides what to show. This component keeps the MapLibre map in step with it.
export function RouteMap({ routes, chosen, start, end, problems, problemAt, onPick }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<Map | null>(null);
  const pick = useRef(onPick);
  pick.current = onPick;

  useEffect(() => {
    const m = new Map({
      container: box.current!, style: "https://tiles.openfreemap.org/styles/positron",
      bounds: [[77.555, 13.03], [77.645, 13.14]], attributionControl: { compact: false },
    });
    m.addControl(new NavigationControl({ showCompass: false }));
    m.on("click", (e) => pick.current({ lat: +e.lngLat.lat.toFixed(6), lon: +e.lngLat.lng.toFixed(6) }));
    map.current = m;
    return () => { map.current = null; m.remove(); };
  }, []);

  // The chosen route is drawn last, so it sits on top.
  useEffect(() => {
    const m = map.current!;
    const order = routes.map((_, i) => i).sort((a, b) => Number(a === chosen) - Number(b === chosen));
    const data = {
      type: "FeatureCollection" as const,
      features: order.map((i) => ({
        type: "Feature" as const, properties: { color: colorOf(i, chosen), width: i === chosen ? 6 : 4 },
        geometry: { type: "LineString" as const, coordinates: routes[i]!.line },
      })),
    };
    const draw = () => {
      const source = m.getSource<GeoJSONSource>("routes");
      if (source) { source.setData(data); return; }
      m.addSource("routes", { type: "geojson", data });
      const layout = { "line-cap": "round", "line-join": "round" } as const;
      m.addLayer({ id: "edge", type: "line", source: "routes", layout, paint: { "line-color": "#fff", "line-width": ["+", ["get", "width"], 3] } });
      m.addLayer({ id: "routes", type: "line", source: "routes", layout, paint: { "line-color": ["get", "color"], "line-width": ["get", "width"] } });
    };
    if (m.isStyleLoaded() || m.getSource("routes")) { draw(); return; }
    m.once("load", draw);
    return () => { m.off("load", draw); };
  }, [routes, chosen]);

  useEffect(() => {
    if (!routes.length) return;
    const bounds = new LngLatBounds();
    routes.forEach((r) => r.line.forEach((p) => bounds.extend(p)));
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    map.current!.fitBounds(bounds, { padding: 60, duration: still ? 0 : 600 });
  }, [routes]);

  usePin(map, start, "#191919");
  usePin(map, end, "#257de0");
  usePin(map, problemAt, "#c0282d");

  useEffect(() => {
    const pins = problems.map((p) => {
      const sign = document.createElement("div");
      sign.className = "sign"; sign.textContent = "!"; sign.setAttribute("aria-label", `${PROBLEM_NAMES[p.kind]}, ${p.road_name}`);
      const words = new Popup({ offset: 14 }).setText(`${PROBLEM_NAMES[p.kind]}, ${p.road_name}, until ${clock(p.ends_at!)}`); // setText, so it can't be code
      return new Marker({ element: sign }).setLngLat([p.lon, p.lat]).setPopup(words).addTo(map.current!);
    });
    return () => pins.forEach((p) => p.remove());
  }, [problems]);
  return <div ref={box} className="map" role="application" aria-label="Map of routes" />;
}

function usePin(map: React.RefObject<Map | null>, at: Position | null, color: string) {
  useEffect(() => {
    if (!at || !map.current) return;
    const pin = new Marker({ color }).setLngLat([at.lon, at.lat]).addTo(map.current);
    return () => { pin.remove(); };
  }, [map, at, color]);
}
