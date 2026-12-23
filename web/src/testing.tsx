// Helpers for tests that draw a real component. They need "// @vitest-environment happy-dom" at the top of the test.
import { act, type ReactNode } from "react";
import { createRoot, type Root } from "react-dom/client";
import { vi } from "vitest";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
let root: Root | null = null;

export async function draw(what: ReactNode) {
  if (!root) root = createRoot(document.body.appendChild(document.createElement("div")));
  await act(async () => root!.render(what));
}
export async function clear() {
  await act(async () => root?.unmount());
  root = null;
  document.body.innerHTML = "";
}
export const wait = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); }); // needs vi.useFakeTimers()
export const send = (to: Element, event: Event) => act(async () => { to.dispatchEvent(event); });
export const find = (css: string) => document.querySelector<HTMLElement>(css)!;
export const all = (css: string) => [...document.querySelectorAll<HTMLElement>(css)];
