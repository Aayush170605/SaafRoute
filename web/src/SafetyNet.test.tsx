// @vitest-environment happy-dom
import { afterEach, expect, test, vi } from "vitest";
import { SafetyNet } from "./SafetyNet";
import { clear, draw, find } from "./testing";

afterEach(async () => { await clear(); vi.restoreAllMocks(); });

test("a page that breaks says so, and is never just empty", async () => {
  vi.spyOn(console, "error").mockImplementation(() => {}); // React reports the error too, which is right
  const Broken = () => { throw new Error("test"); };
  await draw(<SafetyNet><p>fine</p></SafetyNet>);
  expect(document.body.textContent).toBe("fine");
  await draw(<SafetyNet><Broken /></SafetyNet>);
  expect(find("[role=alert]").textContent).toBe("Sorry, something broke on this page.");
  expect(find("button")).not.toBeNull();
});
