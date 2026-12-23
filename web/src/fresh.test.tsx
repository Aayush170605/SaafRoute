// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { type Answer, findRoutes, type Incident } from "./api";
import { useFreshRoutes } from "./fresh";
import { clear, draw, wait } from "./testing";

vi.mock("./api", () => ({ findRoutes: vi.fn() }));
const here = { lat: 13.04, lon: 77.59 }, there = { lat: 13.1, lon: 77.6 };
const closed = [{ id: "7", severity: "closed" }] as Incident[], none: Incident[] = [];
const answer = (costs_version: number) => ({ routes: [], priorities: { ranking: ["quietest"], limit: 0.1 }, data: { costs_version } }) as unknown as Answer;
const asked = vi.mocked(findRoutes);

type Props = { problems: Incident[]; got: Answer | null; onNew: (a: Answer) => void };
function Page({ problems, got, onNew }: Props) { useFreshRoutes(problems, here, there, got, onNew); return null; }

beforeEach(() => { vi.useFakeTimers(); asked.mockReset(); });
afterEach(async () => { await clear(); vi.useRealTimers(); });

test("when a road closes, it asks until the answer comes from newer road costs", async () => {
  const onNew = vi.fn(), old = answer(4), fresh = answer(5);
  asked.mockResolvedValueOnce(answer(4)).mockResolvedValue(fresh); // routing hasn't heard of it at first
  await draw(<Page problems={none} got={old} onNew={onNew} />);
  await wait(30_000);
  expect(asked).not.toHaveBeenCalled(); // nothing changed, so nothing is asked
  await draw(<Page problems={closed} got={old} onNew={onNew} />);
  await wait(3000);
  expect([asked.mock.calls.length, onNew.mock.calls.length]).toEqual([1, 0]);
  await wait(3000);
  expect(onNew).toHaveBeenCalledWith(fresh);
  expect(asked.mock.calls[0]!.slice(0, 3)).toEqual([here, there, old.priorities]); // the same wishes as before
  await draw(<Page problems={closed} got={fresh} onNew={onNew} />);
  await wait(30_000);
  expect(asked).toHaveBeenCalledTimes(2);
});

test("it gives up after a while", async () => {
  const onNew = vi.fn(), old = answer(4);
  asked.mockResolvedValue(old);
  await draw(<Page problems={none} got={old} onNew={onNew} />);
  await draw(<Page problems={closed} got={old} onNew={onNew} />);
  await wait(120_000);
  expect([asked.mock.calls.length, onNew.mock.calls.length]).toEqual([6, 0]);
});

test("a new search in between is never overwritten by the old trip", async () => {
  const onNew = vi.fn(), old = answer(4);
  asked.mockImplementation(() => new Promise((done) => { setTimeout(() => done(answer(5)), 2000); })); // a slow answer
  await draw(<Page problems={none} got={old} onNew={onNew} />);
  await draw(<Page problems={closed} got={old} onNew={onNew} />);
  await wait(4000); // asked, not answered yet
  await draw(<Page problems={closed} got={answer(5)} onNew={onNew} />);
  await wait(30_000);
  expect([asked.mock.calls.length, onNew.mock.calls.length]).toEqual([1, 0]);
});

test("nothing happens while there is no trip", async () => {
  await draw(<Page problems={none} got={null} onNew={vi.fn()} />);
  await draw(<Page problems={closed} got={null} onNew={vi.fn()} />);
  await wait(30_000);
  expect(asked).not.toHaveBeenCalled();
});
