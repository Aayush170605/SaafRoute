// The map behind everything. React decides what to show, and this keeps the MapLibre map in step with it.
import { type RefObject, useEffect, useRef, useState } from "react";
import { AttributionControl, type GeoJSONSource, LngLatBounds, Map, Marker, Popup, setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import "maplibre-gl/dist/maplibre-gl.css";
import type { Geometry } from "geojson";
import type { Incident, Position, Route, Spot } from "./api";
import { EAST, NORTH, SOUTH, WEST } from "./area";
import { loadStyle } from "./mapStyle";
import { MapWords, OnMap } from "./MapWords";
import { CREAM, INK, MOSS, YELLOW } from "./palette";
import { calm } from "./scramble";
import { problemText } from "./text";

setWorkerUrl(workerUrl); // MapLibre draws in a background worker, which the bundler puts in its own file

type Props = {
  routes: Route[]; chosen: number; onChoose: (route: number) => void;
  start: Spot | null; end: Spot | null; onTap: (at: Position) => void; pointing: boolean;
  problems: Incident[]; looking: Incident | null; problemAt: Position | null;
  panel: RefObject<HTMLElement | null>; // it covers a part of the map, so routes must fit beside it
};
type Lines = { line: number[][] | number[][][]; about?: Record<string, unknown> }[];

const EDGE = [[WEST, SOUTH], [EAST, SOUTH], [EAST, NORTH], [WEST, NORTH], [WEST, SOUTH]];
const EVERYWHERE = [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]];
const DRAWING = 700; // milliseconds
const REACH = 14; // a finger is not very exact, so a tap this many pixels beside a route still counts

const asData = (lines: Lines) => ({
  type: "FeatureCollection" as const,
  features: lines.map(({ line, about = {} }) => ({
    type: "Feature" as const, properties: about,
    geometry: { type: Array.isArray(line[0]?.[0]) ? "MultiLineString" : "LineString", coordinates: line } as Geometry,
  })),
});

// A small arrowhead that points to the right. The map turns it along the route
function arrow() {
  const size = 32, canvas = Object.assign(document.createElement("canvas"), { width: size, height: size }), pen = canvas.getContext("2d")!;
  Object.assign(pen, { strokeStyle: YELLOW, lineWidth: 5, lineCap: "round", lineJoin: "round" });
  pen.moveTo(11, 8); pen.lineTo(20, 16); pen.lineTo(11, 24); pen.stroke();
  return pen.getImageData(0, 0, size, size);
}

// Our own lines, under the names of places so that those stay readable. The chosen route is the darkest line on the map, with arrows
// in the direction of the trip. A rim of cream keeps every route apart from the roads below it.
function addLayers(m: Map) {
  const names = m.getStyle().layers.find((l) => l.type === "symbol")?.id;
  const layer = (id: string, source: string, color: string, width: number, more: object = {}, paint: object = {}) => m.addLayer({
    id, source, type: "line", layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": color, "line-width": width, ...paint }, ...more,
  } as Parameters<Map["addLayer"]>[0], names);
  const along = (id: string, source: string, image: string, space: number, block: boolean, before?: string) => m.addLayer({
    id, source, type: "symbol", layout: { "symbol-placement": "line", "symbol-spacing": space, "icon-image": image, "icon-allow-overlap": true, "icon-ignore-placement": !block },
  }, before);
  for (const source of ["others", "walk", "chosen", "arrows", "problems"]) m.addSource(source, { type: "geojson", data: asData([]) });
  layer("others-edge", "others", CREAM, 10);
  layer("others", "others", MOSS, 5.5);
  layer("walk", "walk", INK, 4, {}, { "line-dasharray": [0, 2] }); // round dots
  layer("chosen-edge", "chosen", CREAM, 15);
  layer("chosen", "chosen", INK, 10);
  m.addImage("our-arrow", arrow(), { pixelRatio: 2 }); // "our", because the map has pictures of its own
  along("arrows", "arrows", "our-arrow", 42, false, names);
  // Nothing to see, but the map keeps its own words away from it. So no name is ever written across a route
  m.addImage("our-nothing", new ImageData(10, 10));
  for (const source of ["others", "arrows"]) along(`${source}-free`, source, "our-nothing", 12, true);
  // A closed road looks like a barrier. Where cars can still pass, there are only dashes
  const closed = { filter: ["get", "closed"] }, flat = { layout: { "line-cap": "butt" } };
  layer("closed", "problems", INK, 7, closed);
  layer("closed-tape", "problems", CREAM, 4, { ...closed, ...flat }, { "line-dasharray": [1.5, 1.5] });
  layer("slow", "problems", INK, 5, { filter: ["!", ["get", "closed"]], ...flat }, { "line-dasharray": [1, 1] });
  // Everything outside our area fades, so nobody has to guess where we know the roads
  m.addSource("outside", { type: "geojson", data: { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [EVERYWHERE, EDGE] } } });
  m.addLayer({ id: "outside", source: "outside", type: "fill", paint: { "fill-color": CREAM, "fill-opacity": 0.65 } });
  m.addSource("edge", { type: "geojson", data: asData([{ line: EDGE }]) });
  m.addLayer({ id: "edge", source: "edge", type: "line", paint: { "line-color": MOSS, "line-width": 1.5 } });
}

export function RouteMap({ routes, chosen, onChoose, start, end, onTap, pointing, problems, looking, problemAt, panel }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<Map | null>(null);
  const [ready, setReady] = useState(false);
  const tell = useRef({ onTap, onChoose, pointing });
  tell.current = { onTap, onChoose, pointing };
  const set = (source: string, lines: Lines) => void map.current!.getSource<GeoJSONSource>(source)!.setData(asData(lines));

  useEffect(() => {
    const m = new Map({ container: box.current!, bounds: [WEST, SOUTH, EAST, NORTH], fitBoundsOptions: { padding: room(panel.current, false, true) }, attributionControl: false });
    m.addControl(new AttributionControl({ compact: false }), "top-right");
    const others = (at: { x: number; y: number }) => m.getLayer("others")
      ? m.queryRenderedFeatures([[at.x - REACH, at.y - REACH], [at.x + REACH, at.y + REACH]], { layers: ["others"] })[0] : undefined;
    m.on("click", (e) => {
      if (!tell.current.pointing && e.originalEvent.target !== m.getCanvas()) return; // a sign on the map, which opens its own note
      const other = tell.current.pointing ? undefined : others(e.point);
      if (other) tell.current.onChoose(other.properties.route);
      else tell.current.onTap({ lat: +e.lngLat.lat.toFixed(6), lon: +e.lngLat.lng.toFixed(6) });
    });
    m.on("mousemove", (e) => { m.getCanvas().style.cursor = tell.current.pointing ? "crosshair" : others(e.point) ? "pointer" : ""; });
    m.once("load", () => { addLayers(m); setReady(true); });
    map.current = m;
    let gone = false;
    void loadStyle().then((style) => { if (!gone) m.setStyle(style); });
    return () => { gone = true; map.current = null; setReady(false); m.remove(); };
  }, [panel]);

  // The chosen route draws itself from start to end
  useEffect(() => {
    if (!ready) return;
    set("others", routes.flatMap((r, i) => (i === chosen ? [] : [{ line: r.line, about: { route: i } }])));
    const line = routes[chosen]?.line;
    set("arrows", []);
    // A place can be a few steps from the nearest road. Dots show that this part isn't driven
    set("walk", line && start && end ? [{ line: [[start.lon, start.lat], line[0]!] }, { line: [line.at(-1)!, [end.lon, end.lat]] }] : []);
    if (!line) { set("chosen", []); return; }
    const show = (share: number) => {
      set("chosen", [{ line: line.slice(0, Math.max(2, Math.ceil(line.length * share))) }]);
      if (share === 1) set("arrows", [{ line }]);
    };
    if (calm()) { show(1); return; }
    const began = performance.now();
    const timer = setInterval(() => {
      const done = Math.min(1, (performance.now() - began) / DRAWING);
      show(1 - (1 - done) ** 3); // quick at first, then slower
      if (done === 1) clearInterval(timer);
    }, 30);
    return () => clearInterval(timer);
  }, [ready, routes, chosen]);

  const move = { duration: calm() ? 0 : 800 };
  useEffect(() => { // show all routes, or the places while there are none
    const m = map.current!, free = room(panel.current, routes.length > 0, true), bounds = new LngLatBounds();
    routes.forEach((r) => r.line.forEach((p) => bounds.extend(p)));
    if (!routes.length) {
      const places = [start, end].filter((p) => p !== null);
      const canSee = ({ lat, lon }: Position) => {
        const { x, y } = m.project([lon, lat]), { clientWidth, clientHeight } = m.getContainer();
        return x > free.left && x < clientWidth - free.right && y > free.top && y < clientHeight - free.bottom;
      };
      if (places.every(canSee)) return; // they may just have pointed at it. Then the map must not move away
      places.forEach((p) => bounds.extend([p.lon, p.lat]));
    }
    m.fitBounds(bounds, { ...move, padding: free, maxZoom: routes.length ? 14.5 : 13 });
  }, [routes, start, end]);
  useEffect(() => { if (looking) map.current!.easeTo({ ...move, center: [looking.lon, looking.lat], zoom: 14.5, padding: room(panel.current, false, true) }); }, [looking]);
  // The line around our area matters while they choose a place. After that it would only look like another route
  useEffect(() => { if (ready) map.current!.setLayoutProperty("edge", "visibility", routes.length && !pointing ? "none" : "visible"); }, [ready, routes, pointing]);

  useEffect(() => {
    if (!ready) return;
    const shown = looking && !problems.some((p) => p.id === looking.id) ? [...problems, looking] : problems;
    set("problems", shown.flatMap((p) => (p.line ? [{ line: p.line.coordinates, about: { closed: p.severity === "closed" } }] : [])));
    const signs = shown.map((p) => {
      const words = problemText(p, new Date());
      const sign = Object.assign(document.createElement("div"), { className: "sign", ariaLabel: words });
      sign.append(Object.assign(document.createElement("span"), { textContent: p === looking ? "?" : "!" }));
      return new Marker({ element: sign }).setLngLat([p.lon, p.lat]).setPopup(new Popup({ offset: 16, closeButton: false }).setText(words)).addTo(map.current!); // setText, so it can't be code
    });
    return () => signs.forEach((s) => s.remove());
  }, [ready, problems, looking]);

  const free = () => {
    const covered = room(panel.current, true), { clientWidth, clientHeight } = box.current!;
    return { left: covered.left, top: covered.top, right: clientWidth - covered.right, bottom: clientHeight - covered.bottom };
  };
  return (
    <>
      <div ref={box} className="map" role="application" aria-label="Map of your routes" />
      {ready && <MapWords map={map.current!} start={start} end={end} routes={routes} chosen={chosen} onChoose={(i) => { if (!pointing) onChoose(i); }} free={free} />}
      {ready && problemAt && <OnMap map={map.current!} at={[problemAt.lon, problemAt.lat]}><div className="sign"><span>!</span></div></OnMap>}
    </>
  );
}

// How much of each side of the map is covered. The panel is beside it on a wide screen and under it on a phone, where it grows to
// 62% of the height (see style.css) as soon as there are routes. The names of the map's makers are at the top.
// fit: with enough room for the flags too, which stick out over the ends of a route.
function room(panel: HTMLElement | null, routes = false, fit = false) {
  const box = panel?.getBoundingClientRect(), phone = box !== undefined && box.width > innerWidth * 0.7;
  const [side, more] = !fit ? [8, 8] : phone ? [42, 42] : [110, 64];
  return { top: 20 + more, right: side, bottom: more + (phone ? (routes ? innerHeight * 0.62 : box.height) : 0), left: side + (phone ? 0 : box?.right ?? 0) };
}
