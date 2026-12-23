// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { approve, getNotices, getWaiting, type Notice, reject, type Waiting } from "./api";
import { Review } from "./Review";
import { all, clear, draw, find, send, wait } from "./testing";

vi.mock("./api", async (real) => ({ ...(await real<typeof import("./api")>()), approve: vi.fn(), reject: vi.fn(), getWaiting: vi.fn(), getNotices: vi.fn() }));

const NOW = "2026-12-23T03:00:00Z"; // 8:30 in the morning in Bengaluru
const proposal = (starts_at: string) => ({
  id: "1", kind: "closed", severity: "closed", road_name: "Jakkur Main Road", lat: 13.08, lon: 77.61, starts_at, ends_at: "2026-12-23T08:30:00Z", line: { type: "MultiLineString", coordinates: [] },
  note: "", notice: "Jakkur Main Road is closed for pipeline work", remark: "Nobody said when it ends, so this is a guess.", metres: 300, by_agent: true, reported_at: NOW,
}) as unknown as Waiting;
const READ: Notice = { id: "2", text: "Jakkur Main Road is closed for pipeline work", sent_at: NOW, status: "proposed", result: "Jakkur Main Road, closed." };

const hold = async (name: string) => {
  const button = all("button").find((b) => b.textContent!.includes(name))!;
  await send(button, new PointerEvent("pointerdown", { bubbles: true, button: 0, isPrimary: true }));
  await wait(2000);
};

beforeEach(() => {
  vi.useFakeTimers({ now: new Date(NOW) });
  vi.stubGlobal("matchMedia", () => ({ matches: true }));
  for (const f of [approve, reject]) vi.mocked(f).mockReset().mockResolvedValue({} as never);
  vi.mocked(getNotices).mockResolvedValue([READ]);
});
afterEach(async () => { await clear(); vi.useRealTimers(); vi.unstubAllGlobals(); });

test.each([
  [NOW, "Jakkur Main Road", "Approved. Routes follow in a few seconds."],
  ["2026-12-23T04:30:00Z", "Jakkur Main Road, from 10:00 am", "Approved. Routes follow from 10:00 am."], // it hasn't begun yet, so don't promise new routes now
])("a reviewer sees the notice, holds the button, and reads what happens next (starts %s)", async (starts, title, message) => {
  vi.mocked(getWaiting).mockResolvedValueOnce([proposal(starts)]).mockResolvedValue([]);
  const decided = vi.fn();
  await draw(<Review onDecided={decided} onLook={vi.fn()} />);
  expect([find("h1").textContent, find("article h2").textContent, find("blockquote").textContent]).toEqual(["1 waiting for you", title, READ.text]);
  expect(approve).not.toHaveBeenCalled(); // seeing it changes nothing
  await hold("Hold to approve");
  expect(vi.mocked(approve).mock.calls).toEqual([["1", { kind: "closed", severity: "closed", metres: 300 }]]);
  expect([find("h1").textContent, find("[role=status]").textContent, decided.mock.calls.length]).toEqual(["Nothing is waiting", message, 1]);
  expect(find(".list").textContent).not.toContain("waits"); // the list of notices stays true after the decision
});

test("rejecting changes no road", async () => {
  vi.mocked(getWaiting).mockResolvedValueOnce([proposal(NOW)]).mockResolvedValue([]);
  await draw(<Review onDecided={vi.fn()} onLook={vi.fn()} />);
  await hold("Hold to reject");
  expect([vi.mocked(reject).mock.calls, vi.mocked(approve).mock.calls]).toEqual([[["1"]], []]);
  expect(find("[role=status]").textContent).toBe("Rejected.");
});
