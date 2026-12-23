// People asking for routes, through the front door: gateway, then recommendation, then routing. A guest's request, so
// there is no sign-in. The failure tests (tests/failures/run.py) run this while they break things.
import http from "k6/http";
import { check } from "k6";
import { Counter } from "k6/metrics";

const web = __ENV.WEB || "http://localhost:8000";
const failures = new Counter("failures");
const seconds = __ENV.SECONDS || "3600"; // normally run.py stops us when its test is done

export const options = {
  scenarios: {
    people: __ENV.USERS
      ? { executor: "constant-vus", vus: Number(__ENV.USERS), duration: `${seconds}s`, gracefulStop: "15s" } // as fast as they can
      : { executor: "constant-arrival-rate", rate: Number(__ENV.RATE || 50), timeUnit: "1s", duration: `${seconds}s`, preAllocatedVUs: 60, maxVUs: 300, gracefulStop: "15s" },
  },
  summaryTrendStats: ["med", "p(95)", "p(99)", "max"],
};

// Random trips across the whole map, at least about 1 km apart, so it isn't one easy question again and again.
const between = (a, b) => a + Math.random() * (b - a);
const place = () => ({ lat: between(13.03, 13.14), lon: between(77.55, 77.65) });
function trip() {
  for (;;) {
    const start = place(), end = place();
    if (Math.hypot(start.lat - end.lat, start.lon - end.lon) > 0.01) return { start, end, traffic: "usual" };
  }
}

export default function () {
  const reply = http.post(`${web}/api/routes`, JSON.stringify(trip()), { headers: { "Content-Type": "application/json" }, timeout: "10s" });
  const good = check(reply, { "got routes": (r) => r.status === 200 && r.json("routes").length > 0 });
  if (!good) failures.add(1, { status: String(reply.status), why: reply.error || "" });
  if (!good) console.error(`${new Date().toISOString()} status ${reply.status} ${reply.error || String(reply.body).slice(0, 120)}`);
}

export function handleSummary(data) {
  return { [__ENV.OUT || "load/results/gateway.json"]: JSON.stringify(data, null, 1) };
}
