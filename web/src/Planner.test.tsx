// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import box from "../../services/environment/config.py?raw";
import { type Answer, findRoutes, type Position, type Profile, type Spot } from "./api";
import { EAST, NORTH, SOUTH, WEST } from "./area";
import { Planner } from "./Planner";
import { all, clear, draw, find, send, wait } from "./testing";

const HEBBAL = { name: "Hebbal", kind: "area", lat: 13.04, lon: 77.59 }, JAKKUR = { name: "Jakkur", kind: "area", lat: 13.08, lon: 77.61 };
let tap: (at: Position) => void; // a tap on the map
vi.mock("./RouteMap", () => ({ RouteMap: (p: { onTap: (at: Position) => void }) => { tap = p.onTap; return null; } })); // it needs a graphics card
vi.mock("./api", async (real) => ({
  ...(await real<typeof import("./api")>()),
  findRoutes: vi.fn(), getBestTime: vi.fn(async () => { throw new Error(); }), getIncidents: vi.fn(async () => []), searchPlaces: vi.fn(async () => [HEBBAL, JAKKUR]),
}));

const ME: Profile = { name: "Mira", ranking: ["quietest", "cleanest", "fastest", "shortest"], limit: 0.1, saved: true };
const change = { time: 0, distance: 0, pm25: 0, fumes: 0, crashes: 0, noise: 0 };
const ANSWER = {
  routes: [{ tags: ["quietest"], label: "Quietest", minutes: 21, km: 6, via: "Bellary Road", reason: "4 min longer than the fastest.", change, line: [[77.59, 13.04], [77.61, 13.08]], stops: [], google: "https://www.google.com/maps/dir/?api=1", expect: "Google Maps should show 6 to 7.2 km.", careful: false }],
  summary: "This is the quietest route within 10% extra time.", priorities: { ranking: ME.ranking, limit: 0.1, source: "asked" },
  traffic: "usual", metres_to_road: [5, 9], data: { costs_version: 1, costs_made: "", pm25: 40, pm25_time: "2026-12-22T10:00:00Z", old: false },
} as unknown as Answer;

const click = (what: HTMLElement) => send(what, new MouseEvent("click", { bubbles: true, detail: 1 }));
const ends = () => all(".search").map((s) => s.querySelector("button")?.textContent?.replace(/^.*: |\. Change it$/g, "") ?? "(open)");
const pick = async (name: string) => { await wait(1); await click(all("[role=option]").find((o) => o.textContent!.startsWith(name))!); };
const open = (which: number) => click(all(".search")[which]!.querySelector("button")!);
const asked = () => vi.mocked(findRoutes).mock.calls.map(([from, to]) => `${(from as Spot).name} to ${(to as Spot).name}`);

beforeEach(async () => {
  vi.useFakeTimers();
  vi.stubGlobal("matchMedia", () => ({ matches: true }));
  vi.mocked(findRoutes).mockReset().mockResolvedValue(ANSWER);
  await draw(<Planner account={{ possible: true, person: { email: "mira@example.com", reviewer: false }, testInbox: "" }} profile={ME} trouble="" onSave={vi.fn()} />);
});
afterEach(async () => { await clear(); vi.useRealTimers(); vi.unstubAllGlobals(); });

test("nothing is filled in at first. Two taps, and the routes come by themselves, with this person's wishes", async () => {
  expect(ends()).toEqual(["Where from?", "Where to?"]);
  await open(0);
  await pick("Jakkur");
  expect([ends(), asked()]).toEqual([["Jakkur", "(open)"], []]); // the second one opens by itself
  await pick("Hebbal");
  expect([ends(), asked()]).toEqual([["Jakkur", "Hebbal"], ["Jakkur to Hebbal"]]);
  expect(vi.mocked(findRoutes).mock.calls[0]![2]).toBe(ME);
  expect(find(".routes").textContent).toMatch(/Recommended.*Quietest/s);
});

test("picking the other end's place turns the trip around", async () => {
  await open(0);
  await pick("Jakkur");
  await pick("Jakkur"); // the same place again, so they go there, and we ask where they start
  expect([ends(), asked()]).toEqual([["(open)", "Jakkur"], []]);
  await pick("Hebbal");
  await open(0);
  await pick("Jakkur");
  expect([ends(), asked()]).toEqual([["Jakkur", "Hebbal"], ["Hebbal to Jakkur", "Jakkur to Hebbal"]]);
});

test("both places can be tapped on the map, but not outside the area we know", async () => {
  const at = async (lat: number, lon: number) => { tap({ lat, lon }); await wait(1); };
  await at(12.97, 77.59);
  expect(document.body.textContent).toContain("inside the line");
  await at(13.05, 77.6);
  await at(13.09, 77.62);
  expect([ends(), asked()]).toEqual([["Map point", "Map point"], ["Map point to Map point"]]);
  await at(13.1, 77.63); // both are known, so this was a mistake and changes nothing
  expect(asked()).toHaveLength(1);
});

test("the page says beforehand what Google Maps will show, beside the code for the phone and after opening it here", async () => {
  await open(0);
  await pick("Jakkur");
  await pick("Hebbal");
  const says = () => document.body.textContent!.split("Google Maps should show 6 to 7.2 km.").length - 1;
  expect(says()).toBe(0);
  const link = find(".share a") as HTMLAnchorElement;
  expect([link.href, link.target]).toEqual(["https://www.google.com/maps/dir/?api=1", "_blank"]);
  link.addEventListener("click", (e) => e.preventDefault()); // the test must not leave the page
  await click(link);
  expect(says()).toBe(1);
  await click(all(".extras button")[0]!);
  expect([says(), all(".qr").length]).toEqual([2, 1]);
});

test("if Google Maps could lead into a closed road, the page says so before anyone opens it", async () => {
  vi.mocked(findRoutes).mockResolvedValue({ ...ANSWER, routes: [{ ...ANSWER.routes[0]!, careful: true, expect: "Careful: a road is closed." }] });
  await open(0);
  await pick("Jakkur");
  await pick("Hebbal");
  expect(find(".share .careful").textContent).toBe("Careful: a road is closed.");
});

test("a trip that can't be planned gets a reason, and no old routes stay", async () => {
  vi.mocked(findRoutes).mockResolvedValueOnce(ANSWER).mockRejectedValueOnce(new Error("There is no driving route between these places."));
  await open(0);
  await pick("Jakkur");
  await pick("Hebbal");
  expect(all(".routes")).toHaveLength(1);
  await open(0);
  await pick("Hebbal");
  expect(all(".routes")).toHaveLength(0);
  expect(document.body.textContent).toContain("There is no driving route between these places.");
});

test("the page and the server know the same area", () => {
  expect(box.match(/^BOX = \(([^)]+)\)/m)?.[1]?.split(",").map(Number)).toEqual([WEST, SOUTH, EAST, NORTH]);
});
