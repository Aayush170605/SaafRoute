// The shapes the API sends, and the two calls the page makes.
export type Position = { lat: number; lon: number };
export type Place = Position & { name: string; kind: string };
export type Traffic = "" | "quiet" | "usual" | "jammed";
export type Change = { time: number; pm25: number; fumes: number; crashes: number; noise: number };
export type Route = {
  label: string; minutes: number; km: number; line: [number, number][]; google: string;
  change?: Change; different?: boolean; reason?: string;
};
export type Answer = {
  routes: Route[]; suggested: number; traffic: Exclude<Traffic, "">; metres_to_road: [number, number];
  data: { costs_version: number; costs_made: string; pm25: number | null; pm25_time: string | null; old: boolean };
};

async function read<T>(reply: Response): Promise<T> {
  const body = await reply.json().catch(() => null);
  if (reply.ok) return body as T;
  const detail: unknown = body?.detail;
  throw new Error(typeof detail === "string" ? detail : "Something went wrong. Try again in a moment.");
}

export const getPlaces = () => fetch("/api/places").then((r) => read<Place[]>(r));

export const findRoutes = (start: Position, end: Position, traffic: Traffic, signal: AbortSignal) =>
  fetch("/api/routes", {
    method: "POST", signal, headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ start: { lat: start.lat, lon: start.lon }, end: { lat: end.lat, lon: end.lon }, traffic }),
  }).then((r) => read<Answer>(r));
