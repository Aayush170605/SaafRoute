// How fast is the routing service alone? Run it with: ./start.sh load
// First a steady 200 requests a second, then as many as 16 users can get.
import { check } from "k6";
import { Client, StatusOK } from "k6/net/grpc";

const client = new Client();
client.load(["../proto"], "routing.proto");
const address = __ENV.ROUTING_ADDR || "127.0.0.1:50051";

export const options = {
  scenarios: {
    steady: { executor: "constant-arrival-rate", rate: 200, timeUnit: "1s", duration: "25s", preAllocatedVUs: 50, maxVUs: 200 },
    most: { executor: "constant-vus", vus: 16, duration: "20s", startTime: "28s" },
  },
  summaryTrendStats: ["avg", "med", "p(95)", "p(99)", "max"],
  thresholds: {
    "grpc_req_duration{scenario:steady}": ["p(95)<50"],
    "grpc_req_duration{scenario:most}": ["p(95)<1000"],
    "iterations{scenario:steady}": ["count>0"],
    "iterations{scenario:most}": ["count>0"],
    checks: ["rate==1"],
    dropped_iterations: ["count==0"],
  },
};

// Random trips across the whole map, so the test isn't one easy question again and again.
const between = (a, b) => a + Math.random() * (b - a);
const place = () => ({ lat: between(13.03, 13.14), lon: between(77.55, 77.65) });

// At least about 1 km apart. Two places at the same junction are correctly refused, which isn't a failure.
function trip() {
  for (;;) {
    const start = place(), end = place();
    if (Math.hypot(start.lat - end.lat, start.lon - end.lon) > 0.01) return { start, end, traffic: "usual" };
  }
}

export default function () {
  if (__ITER === 0) client.connect(address, { plaintext: true });
  const asked = trip();
  const reply = client.invoke("saafroute.routing.v1.Routing/FindRoutes", asked);
  const good = check(reply, { "got routes": (r) => r && r.status === StatusOK && r.message.routes.length > 0 });
  if (!good) console.error(JSON.stringify({ asked, status: reply.status, error: reply.error }));
}

export function handleSummary(data) {
  const time = (s) => data.metrics[`grpc_req_duration{scenario:${s}}`].values;
  const count = (s) => data.metrics[`iterations{scenario:${s}}`].values.count;
  const line = (name, s, seconds) =>
    `${name}: ${Math.round(count(s) / seconds)} requests a second, p50 ${time(s).med.toFixed(1)} ms, p95 ${time(s)["p(95)"].toFixed(1)} ms, p99 ${time(s)["p(99)"].toFixed(1)} ms`;
  const text = [line("Steady", "steady", 25), line("Most   ", "most", 20),
    `Failed: ${data.metrics.checks.values.fails} of ${data.metrics.checks.values.fails + data.metrics.checks.values.passes}`, ""].join("\n");
  return { stdout: text, "load/results/routing.json": JSON.stringify(data, null, 1), "load/results/routing.txt": text };
}
