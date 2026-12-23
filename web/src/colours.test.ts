// The app has five colours and no others: the four from the design, and one dark shade for words (palette.ts).
import { expect, test } from "vitest";
import type { StyleSpecification } from "maplibre-gl";
import { repaint } from "./mapStyle";
import * as palette from "./palette";

const OURS = Object.values(palette).map((c) => c.toLowerCase());
const sources = import.meta.glob(["./**/*.{ts,tsx,css}", "!./**/*.test.*", "../index.html", "../public/*.svg", "../../deploy/keycloak/theme/**/*.{css,js,svg}"],
  { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const named = /[:\s,(](white|black|red|green|blue|gr[ae]y|orange|yellow|brown|silver|navy|teal|purple|pink)\s*[;,)}]/i;

test("no other colour is written anywhere, also not on the sign-in page", () => {
  expect(Object.keys(sources).filter((f) => f.endsWith(".css"))).toHaveLength(2); // it really found the files, also on the sign-in page
  for (const [file, text] of Object.entries(sources)) {
    expect(text.length, `${file} came back empty`).toBeGreaterThan(50);
    const hex = [...text.matchAll(/#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b(?![\w-])/gi)].map((m) => m[0].toLowerCase()).filter((c) => !OURS.includes(c));
    expect(hex, file).toEqual([]);
    expect(text, file).not.toMatch(/\b(rgba?|hsla?|oklch|oklab|lab|lch|hwb)\(/i);
    if (/\.(css|svg)$/.test(file)) expect(text, file).not.toMatch(named);
  }
});

test("the map is painted in our colours too", () => {
  const layer = (id: string, type: string, paint: object = {}) => ({ id, type, source: "x", paint });
  const map = repaint({ version: 8, sources: {}, layers: [
    layer("background", "background", { "background-color": "#fff" }), layer("water", "fill"), layer("building", "fill"), layer("park", "fill", { "fill-color": "green" }),
    layer("highway_minor", "line", { "line-color": "red", "line-width": 2 }), layer("highway_major_casing", "line"), layer("highway_major_inner", "line"), layer("waterway", "line"),
    layer("label_town", "symbol", { "text-color": "blue" }), layer("highway-name-major", "symbol"), layer("highway-shield-us", "symbol"), layer("airport", "symbol"),
  ] } as unknown as StyleSpecification);
  // A paint can be a colour, or a rule that mixes or chooses colours
  const inside = (paint: unknown): string[] => (Array.isArray(paint) ? paint.flatMap(inside) : String(paint).startsWith("#") || paint === "green" || paint === "red" || paint === "blue" ? [String(paint).toLowerCase()] : []);
  const colours = map.layers.map((l) => Object.entries(l.paint ?? {}).filter(([k]) => k.endsWith("color")).flatMap(([, v]) => inside(v)));
  expect(colours.filter((c) => !c.length)).toEqual([]); // every layer has one of ours
  expect(colours.flat().filter((c) => !OURS.includes(c))).toEqual([]);
  // Nothing that doesn't help to choose a road, and small streets only from near
  expect(map.layers.map((l) => l.id)).toEqual(["background", "water", "park", "highway_minor", "highway_major_inner", "waterway", "label_town", "highway-name-major"]);
  expect(map.layers.find((l) => l.id === "highway_minor")).toMatchObject({ minzoom: 14, paint: { "line-width": 2 } });
});
