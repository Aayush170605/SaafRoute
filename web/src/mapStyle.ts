// The map under the routes: OpenFreeMap's quiet "positron" map, repainted in our own colours. It is there to help people find their
// way, so it stays pale: only the routes on top of it are dark. Big roads and well-known areas come first, small ones only from near.
import type { LayerSpecification, StyleSpecification } from "maplibre-gl";
import { CREAM, INK, MOSS, SAGE } from "./palette";

const POSITRON = "https://tiles.openfreemap.org/styles/positron";
const NOT_NEEDED = /shield|boundary|country|state|glacier|ice_shelf|residential|pier|airport|aeroway|casing|building|service|line_label/; // nothing that helps to choose a road
const SMALL = /minor|path/; // small streets are only drawn when the map is close enough. From far away they are one grey mesh
const BIG = ["match", ["get", "class"], ["motorway", "trunk", "primary"], true, false];
const AREA = ["match", ["get", "class"], ["suburb", "town", "city"], true, false]; // and not a village, a layout or a neighbourhood

// A paler shade: so much of a colour, and the rest is cream
const pale = (color: string, share: number) => ["interpolate", ["linear"], share, 0, CREAM, 1, color];

export function repaint(style: StyleSpecification): StyleSpecification {
  const layers = style.layers.filter((l) => !NOT_NEEDED.test(l.id));
  return { ...style, layers: layers.map((l) => ({ ...l, ...(SMALL.test(l.id) && l.type === "line" && { minzoom: 14 }), ...looks(l) }) as LayerSpecification) };
}

function looks({ id, type, paint, layout }: LayerSpecification): object {
  if (type === "background") return { paint: { "background-color": CREAM } };
  if (type === "symbol") return names(id, layout as object);
  if (type === "fill") return { paint: { "fill-color": pale(...(/water/.test(id) ? [MOSS, 0.42] : [SAGE, 0.22]) as [string, number]) } };
  if (/highway_m[oa]/.test(id)) return { // motorway and major: one plain line for each road, wide for the big ones
    layout: { ...layout, "line-cap": "round", "line-join": "round", "line-sort-key": ["case", BIG, 1, 0] },
    paint: { "line-color": ["case", BIG, pale(SAGE, 0.85), pale(SAGE, 0.5)],
      "line-width": ["interpolate", ["exponential", 1.4], ["zoom"], 10, ["case", BIG, 2.5, 1], 14, ["case", BIG, 6, 3], 20, ["case", BIG, 34, 24]] },
  };
  // Other lines keep their widths and dashes
  return { paint: { ...paint, "line-color": /dashline/.test(id) ? CREAM : /waterway/.test(id) ? pale(MOSS, 0.42) : pale(SAGE, 0.5) } };
}

function names(id: string, layout: object): object {
  const paint = { "text-color": INK, "text-halo-color": CREAM, "text-halo-width": 1.6, "icon-opacity": 0 };
  if (/name-major/.test(id)) return { paint, minzoom: 11, layout: { ...layout, "text-font": ["Noto Sans Bold"], "text-size": ["interpolate", ["linear"], ["zoom"], 11, 11, 14, 13], "text-offset": [0, 1.35] } };
  if (/^label/.test(id)) return { paint: { ...paint, "text-opacity": ["case", AREA, 1, 0.62] } };
  return { paint };
}

// If the map server can't be reached, routes are still drawn, on an empty map.
export const loadStyle = (): Promise<StyleSpecification> =>
  fetch(POSITRON).then((r) => r.json()).then(repaint).catch(() => ({ version: 8, sources: {}, layers: [{ id: "background", type: "background", paint: { "background-color": CREAM } }] }));
