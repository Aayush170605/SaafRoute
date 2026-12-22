import type { Answer, BestTime, Place, Priority, Problem } from "./api";

export const PRIORITY_NAMES: Record<Priority, string> = { time: "Short time", air: "Clean air", safety: "Fewer crashes", noise: "Less noise" };
export const PROBLEM_NAMES: Record<Problem, string> = {
  closed: "Road closed", flooded: "Flooded", roadwork: "Road work", crash: "Crash", slow: "Very slow",
};

export const percent = (v: number) =>
  Math.abs(v) < 0.005 ? "same" : `${v > 0 ? "+" : "\u2212"}${Math.round(Math.abs(v) * 100)}%`;

export const placeText = (p: Place) => `${p.name} (${p.kind})`;

export const clock = (time: string) =>
  new Date(time).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" });

export function airText(data: Answer["data"], now: Date): string {
  if (data.pm25 === null || data.pm25_time === null) return "No air reading yet. Using Hebbal's usual level.";
  const hours = (now.getTime() - new Date(data.pm25_time).getTime()) / 3_600_000;
  const age = hours < 1 ? "less than an hour ago" : hours < 48 ? `about ${Math.round(hours)} h ago` : `${Math.round(hours / 24)} days ago`;
  return `Air at Hebbal: ${Math.round(data.pm25)} \u00b5g/m\u00b3 of PM2.5, measured ${age}.`;
}

export function bestTimeText(b: BestTime): string {
  const best = b.hours[b.best];
  if (!best || b.best === 0) return "Now is about as good a time to leave as any in the next 12 hours.";
  return `Leaving around ${clock(best.time)} usually means breathing about ${Math.round(-best.breathed * 100)}% less PM2.5 than leaving now, ` +
    "because the air is cleaner, the roads are quieter, or both (estimated).";
}

// Moves one item of a list up or down. Used by dragging and by the arrow buttons.
export function move<T>(list: T[], from: number, to: number): T[] {
  if (to < 0 || to >= list.length || from === to) return list;
  const next = [...list];
  next.splice(to, 0, ...next.splice(from, 1));
  return next;
}
