import { expect, test } from "vitest";
import { decode, fillPage, LONGEST, settleTimes, wrap } from "./scramble";

const PARTS = ["one two three", "four", "five six seven eight"];
const read = (lines: ReturnType<typeof wrap>) => lines.map((line) => line.map((run) => run.text).join(""));

test("words become readable from the start, and spaces keep their places", () => {
  const x = () => "x";
  expect(decode("go home", 0, x)).toBe("xx xxxx");
  expect(decode("go home", 0.6, x)).toBe("go hxxx");
  expect(decode("go home", 1, x)).toBe("go home");
});

test("the parts run on as one paragraph, and no line is too long", () => {
  const lines = wrap(PARTS, 14);
  expect(read(lines).join(" ")).toBe(PARTS.join(" ")); // nothing lost, nothing twice
  expect(Math.max(...read(lines).map((l) => l.length))).toBeLessThanOrEqual(14);
  // each piece still knows its part, so it gets the right colour
  expect(lines.flat().filter((run) => run.part === 2).map((run) => run.text).join(" ")).toBe(PARTS[2]);
});

test("the page is full of letters, with the paragraph in the middle", () => {
  const page = fillPage(wrap(PARTS, 14), 20, 9, 2);
  expect(page).toHaveLength(9);
  expect(new Set(read(page).map((line) => line.length))).toEqual(new Set([20]));
  const used = page.map((line) => line.some((run) => run.part >= 0));
  expect(used.indexOf(true)).toBe(Math.floor((9 - used.filter(Boolean).length) / 2));
});

test("every letter settles in time, and the paragraph from top to bottom", () => {
  const page = fillPage(wrap(PARTS, 14), 20, 9, 2);
  const latest = settleTimes(page, () => 0.999), words = latest.filter((_, i) => page[i]!.some((run) => run.part >= 0));
  expect(Math.max(...latest.flat())).toBeLessThanOrEqual(LONGEST);
  latest.forEach((times, i) => expect(times).toHaveLength(read(page)[i]!.length));
  const starts = words.map((times) => times[3]!);
  expect(starts).toEqual([...starts].sort((a, b) => a - b));
});
