// The shapes the gateway sends, and every call the page makes.
import { forgetSignIn, token } from "./auth";

export type Position = { lat: number; lon: number };
export type Place = Position & { name: string; kind: string };
export type Spot = Position & { name: string }; // where a trip starts or ends
export type Tag = "fastest" | "shortest" | "quietest" | "cleanest";
export type Wishes = { ranking: Tag[]; limit: number }; // what matters most comes first. limit 0.2: at most 20% longer than the fastest
export type Profile = Wishes & { name: string; saved: boolean };
export type Change = { time: number; pm25: number; fumes: number; crashes: number; noise: number };
export type Route = {
  tags: Tag[]; label: string; minutes: number; km: number; via: string; line: [number, number][]; stops: Position[]; google: string;
  expect: string; careful: boolean; // what Google Maps will show, and whether it could lead into a road that is closed
  change?: Change; different?: boolean; reason?: string; // compared with the fastest route, so that one has none
};
export type Answer = { // the routes are in the person's own order, so the first one is the recommended one
  routes: Route[]; summary: string; traffic: "quiet" | "usual" | "jammed"; metres_to_road: [number, number];
  priorities: Wishes & { source: "yours" | "usual" | "unavailable" | "asked" };
  data: { costs_version: number; costs_made: string; pm25: number | null; pm25_time: string | null; old: boolean };
};
export type BestTime = { hours: { time: string; pm25: number; traffic: string; breathed: number }[]; best: number; based_on: string; forecast?: boolean };
export type Problem = "closed" | "flooded" | "roadwork" | "crash" | "slow";
export type Severity = "closed" | "slow";
export type Incident = Position & {
  id: string; kind: Problem; severity: Severity; road_name: string; starts_at: string; ends_at: string | null;
  line: { type: "MultiLineString"; coordinates: [number, number][][] } | null;
};
// Only reviewers get these. `notice` is the text the agent read, `remark` is what our checks added.
export type Waiting = Incident & { note: string; notice: string; remark: string; metres: number; by_agent: boolean; reported_at: string };
export type Decision = { hours?: number; kind?: Problem; severity?: Severity; metres?: number };
export type Notice = { id: string; text: string; sent_at: string; status: "new" | "working" | "proposed" | "ignored" | "needs a person"; result: string };
export type Said = {
  form: unknown; understood: string[]; reply: string; trip: { start: Place; end: Place; answer: Answer } | null; save: Wishes | null;
};

async function call<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const key = await token();
  const headers: Record<string, string> = {};
  if (key) headers.Authorization = `Bearer ${key}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const lost = (e: Error): never => { throw e.name === "AbortError" ? e : new Error("Can't reach SaafRoute. Check your connection and try again."); }; // the browser only says "Failed to fetch"
  const reply = await fetch(`/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), signal }).catch(lost);
  if (reply.ok) return reply.json().catch(lost); // an answer can also break off in the middle, for example because they typed on
  const got = await reply.json().catch(() => null);
  if (reply.status === 401 && key) await forgetSignIn();
  throw new Error(typeof got?.detail === "string" ? got.detail : "Something went wrong. Try again in a moment.");
}

const point = (p: Position) => ({ lat: p.lat, lon: p.lon });

export const searchPlaces = (text: string, signal?: AbortSignal) => call<Place[]>("GET", `/places?q=${encodeURIComponent(text)}`, undefined, signal);
export const findRoutes = (start: Position, end: Position, wishes: Wishes, signal: AbortSignal) =>
  call<Answer>("POST", "/routes", { start: point(start), end: point(end), priorities: { ranking: wishes.ranking, limit: wishes.limit } }, signal);
export const getBestTime = () => call<BestTime>("GET", "/best-time");
export const getProfile = () => call<Profile>("GET", "/me/preferences");
export const saveProfile = (p: Wishes & { name?: string }) => call<unknown>("PUT", "/me/preferences", { name: p.name, ranking: p.ranking, limit: p.limit });
// Only the places go to the server. It makes the link itself and knows the address from the sign-in.
export const sendRoute = (start: Position, end: Position, route: Route, answer: Answer) =>
  call<unknown>("POST", "/me/send-route", { start: point(start), end: point(end), tags: route.tags, stops: route.stops, traffic: answer.traffic, limit: answer.priorities.limit });
export const getIncidents = () => call<Incident[]>("GET", "/incidents");
export const getWaiting = () => call<Waiting[]>("GET", "/incidents/waiting");
export const report = (kind: Problem, at: Position, note: string) => call<{ road_name: string; status: string }>("POST", "/reports", { kind, ...point(at), note });
export const approve = (id: string, changes: Decision) => call<unknown>("POST", `/incidents/${id}/approve`, changes);
export const reject = (id: string) => call<unknown>("POST", `/incidents/${id}/reject`);
export const endProblem = (id: string) => call<unknown>("POST", `/incidents/${id}/end`);
export const getNotices = () => call<Notice[]>("GET", "/notices");
export const handIn = (text: string) => call<unknown>("POST", "/notices", { text });
// `before` is the form of the last answer, so a follow-up question works. Nothing is kept on the server.
export const askAssistant = (text: string, before: unknown, usual: Wishes) =>
  call<Said>("POST", "/assistant", { text, before, usual: { ranking: usual.ranking, limit: usual.limit } });
