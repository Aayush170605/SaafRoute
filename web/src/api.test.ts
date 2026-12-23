// @vitest-environment happy-dom
import { afterEach, expect, test, vi } from "vitest";
import { searchPlaces } from "./api";

const reply = (json: () => Promise<unknown>, status = 200) => vi.stubGlobal("fetch", vi.fn(async () => ({ ok: status < 400, status, json })));
afterEach(() => vi.unstubAllGlobals());

test("an answer that breaks off is never taken for an empty one", async () => {
  reply(async () => { throw new DOMException("They typed on", "AbortError"); });
  await expect(searchPlaces("heb")).rejects.toMatchObject({ name: "AbortError" });
  reply(async () => { throw new SyntaxError("Unexpected end of JSON input"); });
  await expect(searchPlaces("heb")).rejects.toThrow("Can't reach SaafRoute.");
});

test("a refusal is explained in the words of the server, or in ours if it has none", async () => {
  reply(async () => ({ detail: "Too many requests. Wait a minute." }), 429);
  await expect(searchPlaces("heb")).rejects.toThrow("Too many requests. Wait a minute.");
  reply(async () => { throw new SyntaxError("<html>"); }, 502);
  await expect(searchPlaces("heb")).rejects.toThrow("Something went wrong.");
});
