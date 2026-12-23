import type { Answer, BestTime, Incident, Problem, Severity, Tag } from "./api";

export const TAGS: Record<Tag, { name: string; means: string }> = {
  fastest: { name: "Fastest", means: "Least time on the road" },
  shortest: { name: "Shortest", means: "Fewest kilometres" },
  quietest: { name: "Quietest", means: "Least time on noisy roads" },
  cleanest: { name: "Cleanest", means: "Least PM2.5 and exhaust fumes" },
};
export const ALL_TAGS = Object.keys(TAGS) as Tag[];
export const PROBLEM_NAMES: Record<Problem, string> = {
  closed: "Road closed", flooded: "Flooded", roadwork: "Road work", crash: "Crash", slow: "Very slow",
};

export const SEVERITY_NAMES: Record<Severity, string> = { closed: "can't pass", slow: "pass slowly" };

export const percent = (v: number) =>
  Math.abs(v) < 0.005 ? "same" : `${v > 0 ? "+" : "\u2212"}${Math.round(Math.abs(v) * 100)}%`;

export const clock = (time: string) =>
  new Date(time).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" });

// "6:00 pm", or "Wed 6:00 pm" if that isn't today
export function when(time: string, now: Date): string {
  const day = (d: Date) => d.toLocaleDateString("en-IN", { weekday: "short", timeZone: "Asia/Kolkata" });
  const at = new Date(time);
  return day(at) === day(now) ? clock(time) : `${day(at)} ${clock(time)}`;
}

export function problemText(p: Incident, now: Date): string {
  const from = new Date(p.starts_at) > now ? `from ${when(p.starts_at, now)} ` : "";
  const passable = p.kind === "slow" || (p.kind === "closed" && p.severity === "closed") ? "" : `, cars ${SEVERITY_NAMES[p.severity]}`;
  return `${PROBLEM_NAMES[p.kind]}, ${p.road_name}${passable}${p.ends_at ? `, ${from}until ${when(p.ends_at, now)}` : ""}`;
}

const DAILY_LIMIT = 60;

export function airText(data: Answer["data"], now: Date): string {
  if (data.pm25 === null || data.pm25_time === null) return "No air reading yet. Using Hebbal's usual level.";
  const hours = (now.getTime() - new Date(data.pm25_time).getTime()) / 3_600_000;
  const age = hours < 1 ? "less than an hour ago" : hours < 48 ? `about ${Math.round(hours)} h ago` : `${Math.round(hours / 24)} days ago`;
  const pm = Math.round(data.pm25);
  // India's own limit for a whole day, so the number means something to people who don't know it (National Ambient Air Quality Standards)
  return `Air at Hebbal: ${pm} \u00b5g/m\u00b3 of PM2.5, ${pm > DAILY_LIMIT ? "above" : pm < DAILY_LIMIT ? "below" : "right at"} India's daily limit of ${DAILY_LIMIT}. Measured ${age}.`;
}

export function bestTimeText(b: BestTime): string {
  const best = b.hours[b.best];
  if (!best || b.best === 0) return "Now is about as good a time to leave as any in the next 12 hours.";
  return `Leaving around ${clock(best.time)} ${b.forecast ? "should mean" : "usually means"} breathing about ${Math.round(-best.breathed * 100)}% less PM2.5 than leaving now (estimated).`;
}

// What tapping a card does to the order. The first tap is number 1, the next number 2. Tapping a card again takes its number away,
// and a tap when all have one starts again from there.
export function tap(order: Tag[], tag: Tag): Tag[] {
  if (order.length === ALL_TAGS.length) return [tag];
  return order.includes(tag) ? order.filter((t) => t !== tag) : [...order, tag];
}

// The person's order, with the tags they didn't mention at the end, in their earlier order
export const complete = (order: Tag[], before: Tag[] = ALL_TAGS): Tag[] => [...order, ...before.filter((t) => !order.includes(t))];

export function greeting(name: string, now: Date): string {
  const hour = +now.toLocaleTimeString("en-GB", { hour: "2-digit", timeZone: "Asia/Kolkata" }).slice(0, 2);
  const words = hour < 4 || hour >= 17 ? "Good evening" : hour < 12 ? "Good morning" : "Good afternoon";
  return name ? `${words}, ${name}` : words;
}
