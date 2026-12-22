// The shapes the gateway sends, and every call the page makes.
import { forgetSignIn, token } from "./auth";

export type Position = { lat: number; lon: number };
export type Place = Position & { name: string; kind: string };
export type Traffic = "" | "quiet" | "usual" | "jammed";
export type Priority = "time" | "air" | "safety" | "noise";
export type Priorities = { ranking: Priority[]; limit: number };
export type Change = { time: number; pm25: number; fumes: number; crashes: number; noise: number };
export type Route = {
  label: string; minutes: number; km: number; line: [number, number][]; stops: Position[]; google: string; score: number | null;
  change?: Change; different?: boolean; reason?: string;
};
export type Answer = {
  routes: Route[]; recommended: number; clear: boolean; summary: string; traffic: Exclude<Traffic, "">; metres_to_road: [number, number];
  priorities: Priorities & { source: "yours" | "usual" | "unavailable" };
  data: { costs_version: number; costs_made: string; pm25: number | null; pm25_time: string | null; old: boolean };
};
export type BestTime = { hours: { time: string; pm25: number; traffic: string; breathed: number }[]; best: number; based_on: string };
export type Problem = "closed" | "flooded" | "roadwork" | "crash" | "slow";
export type Incident = Position & { id: string; kind: Problem; road_name: string; ends_at?: string; note?: string; reported_at?: string };

async function call<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const key = await token();
  const headers: Record<string, string> = {};
  if (key) headers.Authorization = `Bearer ${key}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const reply = await fetch(`/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), signal });
  const got = await reply.json().catch(() => null);
  if (reply.ok) return got as T;
  if (reply.status === 401 && key) await forgetSignIn();
  throw new Error(typeof got?.detail === "string" ? got.detail : "Something went wrong. Try again in a moment.");
}

const point = (p: Position) => ({ lat: p.lat, lon: p.lon });

export const searchPlaces = (text: string, signal?: AbortSignal) => call<Place[]>("GET", `/places?q=${encodeURIComponent(text)}`, undefined, signal);
export const findRoutes = (start: Position, end: Position, traffic: Traffic, signal: AbortSignal) =>
  call<Answer>("POST", "/routes", { start: point(start), end: point(end), traffic }, signal);
export const getBestTime = () => call<BestTime>("GET", "/best-time");
export const getPriorities = () => call<Priorities & { saved: boolean }>("GET", "/me/preferences");
export const savePriorities = (p: Priorities) => call<unknown>("PUT", "/me/preferences", p);
// Only the places go to the server. It makes the link itself and knows the address from the sign-in.
export const sendRoute = (start: Position, end: Position, route: Route, traffic: Traffic) =>
  call<unknown>("POST", "/me/send-route", { start: point(start), end: point(end), stops: route.stops, traffic });
export const getIncidents = () => call<Incident[]>("GET", "/incidents");
export const getWaiting = () => call<Incident[]>("GET", "/incidents/waiting");
export const report = (kind: Problem, at: Position, note: string) => call<Incident>("POST", "/reports", { kind, ...point(at), note });
export const approve = (id: string, hours: number) => call<unknown>("POST", `/incidents/${id}/approve`, { hours });
export const reject = (id: string) => call<unknown>("POST", `/incidents/${id}/reject`);
