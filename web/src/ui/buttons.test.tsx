// @vitest-environment happy-dom
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { searchPlaces } from "../api";
import { all, clear, draw, find, send, wait } from "../testing";
import { DecodeButton } from "./DecodeButton";
import { HOLD, HoldButton } from "./HoldButton";
import { SearchExpand } from "./SearchExpand";

vi.mock("../api", () => ({ searchPlaces: vi.fn() }));
const lessMovement = (on: boolean) => vi.stubGlobal("matchMedia", (q: string) => ({ matches: q.includes("reduced-motion") ? on : true }));
beforeEach(() => { vi.useFakeTimers(); lessMovement(false); });
afterEach(async () => { await clear(); vi.useRealTimers(); vi.unstubAllGlobals(); });

const pointer = (type: string) => new PointerEvent(type, { bubbles: true, button: 0, pointerId: 1 });
const key = (type: string, name: string, repeat = false) => new KeyboardEvent(type, { key: name, repeat, bubbles: true, cancelable: true });
const says = () => find("[role=status]").textContent;

// --- Hold to confirm ---
test("a short press does nothing and explains itself", async () => {
  const done = vi.fn(async () => {});
  await draw(<HoldButton onHold={done}>Hold to send</HoldButton>);
  await send(find("button"), pointer("pointerdown"));
  await wait(HOLD - 100);
  await send(find("button"), pointer("pointerup"));
  await wait(HOLD * 2);
  expect(done).not.toHaveBeenCalled();
  await send(find("button"), pointer("pointerdown"));
  await send(find("button"), pointer("pointerup"));
  expect(says()).toBe("Keep holding");
});

test("holding it does the work once and says how it went", async () => {
  const done = vi.fn(async () => "Sent.");
  await draw(<HoldButton onHold={done}>Hold to send</HoldButton>);
  await send(find("button"), pointer("pointerdown"));
  await wait(HOLD + 1);
  await wait(HOLD * 1.5); // still holding
  expect(done).toHaveBeenCalledTimes(1);
  expect(says()).toBe("Sent.");
});

test("sliding away takes it back", async () => {
  const done = vi.fn(async () => {});
  await draw(<HoldButton onHold={done}>Hold to send</HoldButton>);
  await send(find("button"), pointer("pointerdown"));
  await send(find("button"), pointer("pointerout")); // React makes "leave" from "out"
  await wait(HOLD * 2);
  expect(done).not.toHaveBeenCalled();
});

test.each([" ", "Enter"])("it can be held with the key '%s'", async (name) => {
  const done = vi.fn(async () => {});
  await draw(<HoldButton onHold={done}>Hold to send</HoldButton>);
  await send(find("button"), key("keydown", name));
  await wait(HOLD / 2);
  await send(find("button"), key("keydown", name, true)); // a held key repeats, which must not start the time again
  await wait(HOLD / 2 + 1);
  expect(done).toHaveBeenCalledTimes(1);
});

test("a screen reader can't hold, so it presses twice", async () => {
  const done = vi.fn(async () => {});
  await draw(<HoldButton onHold={done}>Hold to send</HoldButton>);
  const press = () => send(find("button"), new MouseEvent("click", { bubbles: true, detail: 0 }));
  await press();
  expect([done.mock.calls.length, says()]).toEqual([0, "Press again"]);
  await press();
  expect(done).toHaveBeenCalledTimes(1);
});

test("an error is shown, and it can be tried again", async () => {
  const done = vi.fn(async () => {}).mockRejectedValueOnce(new Error("Try again in a moment."));
  await draw(<HoldButton onHold={done}>Hold to send</HoldButton>);
  for (const expected of ["Try again in a moment.", ""]) {
    await send(find("button"), pointer("pointerdown"));
    await wait(HOLD + 1);
    expect(says()).toBe(expected);
  }
  expect(done).toHaveBeenCalledTimes(2);
});

test("switched off means switched off", async () => {
  const done = vi.fn(async () => {});
  await draw(<HoldButton onHold={done} disabled>Hold to send</HoldButton>);
  await send(find("button"), pointer("pointerdown"));
  await wait(HOLD * 2);
  await send(find("button"), new MouseEvent("click", { bubbles: true, detail: 0 }));
  expect([done.mock.calls.length, says()]).toEqual([0, ""]);
});

// --- Text decode ---
test("random letters turn into the words, but a screen reader always gets the words", async () => {
  vi.spyOn(Math, "random").mockReturnValue(0); // every random letter is an A
  await draw(<DecodeButton>Sign up</DecodeButton>);
  expect(find("button").textContent).toBe("AAAA AA");
  expect(find("button").getAttribute("aria-label")).toBe("Sign up");
  await wait(600);
  expect(find("button").textContent).toBe("Sign up");
  vi.restoreAllMocks();
});

test("nothing moves for people who asked for less movement", async () => {
  lessMovement(true);
  await draw(<DecodeButton>Sign up</DecodeButton>);
  expect(find("button").textContent).toBe("Sign up");
});

// --- Search that opens ---
const PLACES = [{ name: "Hebbal", kind: "area", lat: 13.04, lon: 77.59 }, { name: "Jakkur", kind: "area", lat: 13.08, lon: 77.61 }];

async function search() {
  const heard = { onOpen: vi.fn(), onPick: vi.fn(), onPoint: vi.fn() };
  vi.mocked(searchPlaces).mockReset().mockImplementation(async (text) => PLACES.filter((p) => p.name.toLowerCase().includes(text)));
  const show = (open: boolean) => draw(<SearchExpand mark="Start" label="Where from?" value={null} open={open} {...heard} />);
  await show(false);
  expect(find("button").textContent).toBe("Where from?"); // nothing is filled in beforehand
  await send(find("button"), new MouseEvent("click", { bubbles: true }));
  expect(heard.onOpen).toHaveBeenCalledWith(true);
  await show(true);
  await wait(1);
  return heard;
}
const rows = () => all("[role=option]").map((r) => r.querySelector("span")?.textContent ?? r.textContent);

test("it opens with places to pick, before anything is typed", async () => {
  const heard = await search();
  expect(rows()).toEqual(["Point at the map", "Hebbal", "Jakkur"]);
  await send(all("[role=option]")[2]!, new MouseEvent("click", { bubbles: true }));
  expect(heard.onPick).toHaveBeenCalledWith({ name: "Jakkur", lat: 13.08, lon: 77.61 });
});

test("the keyboard alone is enough", async () => {
  const heard = await search();
  for (const name of ["ArrowDown", "ArrowDown", "Enter"]) await send(find("input"), key("keydown", name));
  expect(heard.onPick).toHaveBeenCalledWith({ name: "Hebbal", lat: 13.04, lon: 77.59 });
  await send(find("input"), key("keydown", "Escape"));
  expect(heard.onOpen).toHaveBeenLastCalledWith(false);
});

test("or point at the map", async () => {
  const heard = await search();
  await send(all("[role=option]")[0]!, new MouseEvent("click", { bubbles: true }));
  expect(heard.onPoint).toHaveBeenCalled();
});

test("typing searches, and a place we don't know gets an answer", async () => {
  await search();
  const type = async (text: string) => {
    const box = find("input") as HTMLInputElement;
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(box, text); // as if typed, so React notices
    await send(box, new Event("input", { bubbles: true }));
    await wait(300);
  };
  await type("jak");
  expect(rows()).toEqual(["Point at the map", "Jakkur"]);
  await type("mumbai");
  expect(rows()).toEqual(["Point at the map"]);
  expect(says()).toContain("We don't know \u201cmumbai\u201d");
});
