import type { Answer, Place } from "./api";

export const percent = (v: number) =>
  Math.abs(v) < 0.005 ? "same" : `${v > 0 ? "+" : "\u2212"}${Math.round(Math.abs(v) * 100)}%`;

export const placeText = (p: Place) => `${p.name} (${p.kind})`;

// Accepts the full text from the list, or just the name in any case.
export function findPlace(places: Place[], typed: string): Place | undefined {
  const text = typed.trim().toLowerCase();
  return places.find((p) => placeText(p).toLowerCase() === text) ?? places.find((p) => p.name.toLowerCase() === text);
}

export function airText(data: Answer["data"], now: Date): string {
  if (data.pm25 === null || data.pm25_time === null) return "No air reading yet. Using Hebbal's usual level.";
  const hours = (now.getTime() - new Date(data.pm25_time).getTime()) / 3_600_000;
  const age = hours < 1 ? "less than an hour ago" : hours < 48 ? `about ${Math.round(hours)} h ago` : `${Math.round(hours / 24)} days ago`;
  return `Air at Hebbal: ${Math.round(data.pm25)} \u00b5g/m\u00b3 of PM2.5, measured ${age}.`;
}
