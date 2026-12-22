import { expect, test } from "vitest";
import { rolesIn } from "./auth";
import { airText, bestTimeText, move, percent } from "./text";

test("changes are easy to read", () => {
  expect([0.004, 0.1, -0.314].map(percent)).toEqual(["same", "+10%", "\u221231%"]);
});

test("the age of the air reading is always shown", () => {
  const now = new Date("2026-12-21T10:00:00Z");
  const data = { costs_version: 1, costs_made: "", old: false };
  expect(airText({ ...data, pm25: 50.4, pm25_time: "2026-12-21T12:30:00+05:30" }, now)).toContain("50 \u00b5g/m\u00b3 of PM2.5, measured about 3 h ago");
  expect(airText({ ...data, pm25: 50, pm25_time: "2026-12-11T10:00:00Z" }, now)).toContain("10 days ago");
  expect(airText({ ...data, pm25: null, pm25_time: null }, now)).toContain("No air reading");
});

test("the best time to leave", () => {
  const hours = [{ time: "2026-12-21T09:10+05:30", pm25: 54, traffic: "jammed", breathed: 0 }, { time: "2026-12-21T15:00+05:30", pm25: 28, traffic: "usual", breathed: -0.56 }];
  expect(bestTimeText({ hours, best: 1, based_on: "" })).toMatch(/around 3:00\s?pm .*about 56% less PM2.5/i);
  expect(bestTimeText({ hours, best: 0, based_on: "" })).toContain("Now is about as good");
});

test("moving a priority", () => {
  expect(move(["a", "b", "c"], 2, 0)).toEqual(["c", "a", "b"]);
  expect(move(["a", "b", "c"], 0, 1)).toEqual(["b", "a", "c"]);
  expect(move(["a", "b"], 0, -1)).toEqual(["a", "b"]);
});

test("roles are read from a token, and rubbish means no roles", () => {
  const body = btoa(JSON.stringify({ realm_access: { roles: ["user", "reviewer"] } })).replace(/=/g, "");
  expect(rolesIn(`x.${body}.y`)).toEqual(["user", "reviewer"]);
  expect(rolesIn("rubbish")).toEqual([]);
});
