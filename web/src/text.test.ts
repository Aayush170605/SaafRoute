import { expect, test } from "vitest";
import type { Incident, Tag } from "./api";
import { rolesIn } from "./auth";
import { airText, ALL_TAGS, bestTimeText, complete, greeting, percent, problemText, tap } from "./text";

test("changes are easy to read", () => {
  expect([0.004, 0.1, -0.314].map(percent)).toEqual(["same", "+10%", "\u221231%"]);
});

test("the air reading comes with India's limit and always with its age", () => {
  const now = new Date("2026-12-21T10:00:00Z");
  const data = { costs_version: 1, costs_made: "", old: false };
  const text = (pm25: number | null, pm25_time: string | null) => airText({ ...data, pm25, pm25_time }, now);
  expect(text(50.4, "2026-12-21T12:30:00+05:30")).toBe("Air at Hebbal: 50 \u00b5g/m\u00b3 of PM2.5, below India's daily limit of 60. Measured about 3 h ago.");
  expect(text(61.7, "2026-12-21T09:30:00Z")).toContain("62 \u00b5g/m\u00b3 of PM2.5, above India's daily limit of 60. Measured less than an hour ago.");
  expect(text(60.2, "2026-12-11T10:00:00Z")).toContain("right at India's daily limit of 60. Measured 10 days ago.");
  expect(text(null, null)).toContain("No air reading");
});

test("the best time to leave", () => {
  const hours = [{ time: "2026-12-21T09:10+05:30", pm25: 54, traffic: "jammed", breathed: 0 }, { time: "2026-12-21T15:00+05:30", pm25: 28, traffic: "usual", breathed: -0.56 }];
  expect(bestTimeText({ hours, best: 1, based_on: "" })).toMatch(/around 3:00\s?pm usually means .*about 56% less PM2.5/i);
  expect(bestTimeText({ hours, best: 1, based_on: "", forecast: true })).toContain("should mean");
  expect(bestTimeText({ hours, best: 0, based_on: "" })).toContain("Now is about as good");
});

test("tapping cards puts them in order", () => {
  const taps = (...tags: Tag[]) => tags.reduce<Tag[]>(tap, []);
  expect(taps("quietest", "cleanest")).toEqual(["quietest", "cleanest"]);
  expect(taps("quietest", "cleanest", "quietest")).toEqual(["cleanest"]); // a second tap takes it back
  expect(taps("quietest", "cleanest", "fastest", "shortest", "fastest")).toEqual(["fastest"]); // all have a number, so start again
});

test("tags that were not tapped keep their earlier order, at the end", () => {
  expect(complete(["cleanest"])).toEqual(["cleanest", "fastest", "shortest", "quietest"]);
  expect(complete(["shortest"], ["quietest", "cleanest", "shortest", "fastest"])).toEqual(["shortest", "quietest", "cleanest", "fastest"]);
  expect(complete([])).toEqual(ALL_TAGS);
});

test("the greeting goes by the time in Bengaluru", () => {
  const at = (time: string, name = "") => greeting(name, new Date(`2026-12-22T${time}:00+05:30`));
  expect(["03:59", "04:00", "11:59", "12:00", "16:59", "17:00"].map((t) => at(t))).toEqual(
    ["Good evening", "Good morning", "Good morning", "Good afternoon", "Good afternoon", "Good evening"]);
  expect(at("09:00", "Mira")).toBe("Good morning, Mira");
});

test("roles are read from a token, and rubbish means no roles", () => {
  const body = btoa(JSON.stringify({ realm_access: { roles: ["user", "reviewer"] } })).replace(/=/g, "");
  expect(rolesIn(`x.${body}.y`)).toEqual(["user", "reviewer"]);
  expect(rolesIn("rubbish")).toEqual([]);
});

test("a road problem in one line", () => {
  const now = new Date("2026-12-22T10:00:00+05:30");
  const p: Incident = { id: "1", kind: "roadwork", severity: "slow", road_name: "Kogilu Main Road", lat: 0, lon: 0, line: null, starts_at: "2026-12-22T09:00:00+05:30", ends_at: "2026-12-22T18:00:00+05:30" };
  expect(problemText(p, now)).toMatch(/^Road work, Kogilu Main Road, cars pass slowly, until 6:00\s?pm$/i);
  expect(problemText({ ...p, kind: "closed", severity: "closed", starts_at: "2026-12-22T17:00:00+05:30", ends_at: "2026-12-23T09:00:00+05:30" }, now))
    .toMatch(/^Road closed, Kogilu Main Road, from 5:00\s?pm until Wed 9:00\s?am$/i);
});
