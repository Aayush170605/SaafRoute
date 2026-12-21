import { expect, test } from "vitest";
import type { Place } from "./api";
import { airText, findPlace, percent } from "./text";

const places: Place[] = [
  { name: "Hebbal", kind: "area", lat: 13.03, lon: 77.59 },
  { name: "Hebbal", kind: "station", lat: 13.04, lon: 77.58 },
];

test("changes are easy to read", () => {
  expect([0.004, 0.1, -0.314].map(percent)).toEqual(["same", "+10%", "\u221231%"]);
});

test("a place is found by its full text or its name", () => {
  expect(findPlace(places, "Hebbal (station)")?.lat).toBe(13.04);
  expect(findPlace(places, " hebbal ")?.lat).toBe(13.03);
  expect(findPlace(places, "Nowhere")).toBeUndefined();
});

test("the age of the air reading is always shown", () => {
  const now = new Date("2026-12-21T10:00:00Z");
  const data = { costs_version: 1, costs_made: "", old: false };
  expect(airText({ ...data, pm25: 50.4, pm25_time: "2026-12-21T12:30:00+05:30" }, now)).toContain("50 \u00b5g/m\u00b3 of PM2.5, measured about 3 h ago");
  expect(airText({ ...data, pm25: 50, pm25_time: "2026-12-11T10:00:00Z" }, now)).toContain("10 days ago");
  expect(airText({ ...data, pm25: null, pm25_time: null }, now)).toContain("No air reading");
});
