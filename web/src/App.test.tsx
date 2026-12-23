// @vitest-environment happy-dom
// Who sees what: strangers the welcome page, new people the questions, everyone else the planner.
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { getProfile, type Profile, saveProfile } from "./api";
import { App } from "./App";
import { type SignIn, startSignIn } from "./auth";
import { all, clear, draw, find, send, wait } from "./testing";
import { HOLD } from "./ui/HoldButton";

vi.mock("./auth", () => ({ startSignIn: vi.fn(), onSignInChange: vi.fn() }));
vi.mock("./api", () => ({ getProfile: vi.fn(), saveProfile: vi.fn(async () => ({ saved: true })) }));
vi.mock("./Welcome", () => ({ Welcome: () => <p>welcome page</p> }));
vi.mock("./Planner", () => ({ Planner: (p: { profile: Profile; trouble: string }) => <p>planner {p.profile.ranking.join()} {p.profile.limit} {p.trouble}</p> }));

const SAVED: Profile = { name: "Mira", ranking: ["quietest", "cleanest", "fastest", "shortest"], limit: 0.1, saved: true };
const page = () => document.body.textContent;
async function open(account: Partial<SignIn>) {
  vi.mocked(startSignIn).mockResolvedValue({ possible: true, person: null, testInbox: "", ...account });
  await draw(<App />);
}
const mira = { person: { email: "mira@example.com", reviewer: false } };
const press = (name: string) => send(all("button").find((b) => b.getAttribute("aria-label") === name)!, new MouseEvent("click", { bubbles: true, detail: 1 }));
const hold = async (name: string) => { await send(all("button").find((b) => b.getAttribute("aria-label") === name)!, new PointerEvent("pointerdown", { bubbles: true, button: 0, pointerId: 1 })); await wait(HOLD + 1); };

beforeEach(() => { vi.useFakeTimers(); sessionStorage.clear(); vi.mocked(getProfile).mockReset().mockResolvedValue(SAVED); vi.mocked(saveProfile).mockClear(); });
afterEach(async () => { await clear(); vi.useRealTimers(); });

test("without signing in there is only the welcome page, and nothing is asked from the server", async () => {
  await open({});
  expect(page()).toBe("welcome page");
  expect(getProfile).not.toHaveBeenCalled();
});

test("someone we know goes straight to the planner, with their own order", async () => {
  await open(mira);
  expect(page()).toContain("planner quietest,cleanest,fastest,shortest 0.1");
});

test("someone new answers three questions, and the answers are saved in their order", async () => {
  vi.mocked(getProfile).mockResolvedValue({ name: "", ranking: ["fastest", "shortest", "quietest", "cleanest"], limit: 0.2, saved: false });
  await open(mira);
  expect(page()).toContain("Question 1 of 3");
  await press("Skip");
  expect(page()).toContain("Question 2 of 3");
  expect(all("button")[0]!.hasAttribute("disabled")).toBe(true); // nothing is chosen for them, so there is no "Next" yet
  for (const name of ["Cleanest", "Shortest"]) await send(all(".card").find((c) => c.textContent!.includes(name))!.querySelector("input")!, new MouseEvent("click", { bubbles: true }));
  await press("Next");
  expect(page()).toContain("Question 3 of 3");
  await send(all(".card input")[2]!, new MouseEvent("click", { bubbles: true })); // 30% longer
  await hold("Hold to start");
  expect(saveProfile).toHaveBeenCalledWith({ name: "", ranking: ["cleanest", "shortest", "fastest", "quietest"], limit: 0.3, saved: true });
  expect(page()).toContain("planner cleanest,shortest,fastest,quietest 0.3");
});

test("if the answers can't be loaded, the planner still works and says so, instead of asking everything again", async () => {
  vi.mocked(getProfile).mockRejectedValue(new Error("Your preferences can't be loaded right now."));
  await open(mira);
  expect(page()).toMatch(/^planner fastest.*can't be loaded right now\. Until then the fastest route comes first\.$/);
});

test("where there is no sign-in at all, the answers stay in the browser tab", async () => {
  await open({ possible: false });
  expect(page()).toContain("Your answers stay in this browser tab only.");
  await press("Skip");
  await send(find(".card input"), new MouseEvent("click", { bubbles: true }));
  await press("Next");
  await send(find(".card input"), new MouseEvent("click", { bubbles: true }));
  await hold("Hold to start");
  expect(page()).toContain("planner fastest");
  expect(saveProfile).not.toHaveBeenCalled();
  expect(JSON.parse(sessionStorage.getItem("answers")!)).toMatchObject({ limit: 0.1, saved: true });
});
