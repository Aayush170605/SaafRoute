// Where the words on the map go. A dot is a point on the screen, in pixels.
import { expect, test } from "vitest";
import { type Box, flagSide, nameSpots } from "./labels";

const FREE: Box = { left: 0, top: 0, right: 800, bottom: 600 };
const LONG = { width: 160, height: 32 }, SHORT = { width: 60, height: 32 };
const down = { x: 400, y: 300 }, line = (...points: [number, number][]) => points.map(([x, y]) => ({ x, y }));

test("a flag stands above its dot, unless a route is there", () => {
  expect(flagSide(down, LONG, SHORT, [line([400, 300], [400, 600])], FREE, [])).toMatchObject({ side: "top", short: false });
  expect(flagSide(down, LONG, SHORT, [line([400, 300], [400, 0])], FREE, [])).toMatchObject({ side: "bottom", short: false });
});

test("a flag leaves out the name of the place if that would cover a route", () => {
  const routes = [line([400, 300], [400, 0]), line([400, 300], [400, 600]), line([400, 300], [330, 300], [330, 0]), line([400, 300], [500, 300], [500, 600])];
  expect(flagSide(down, LONG, SHORT, [routes[0]!, routes[1]!], FREE, [])).toMatchObject({ side: "right", short: false });
  expect(flagSide({ x: 400, y: 300 }, LONG, SHORT, [line([400, 300], [400, 0]), line([500, 0], [500, 600]), line([300, 0], [300, 600]), line([400, 300], [400, 600])], FREE, []))
    .toMatchObject({ side: "right", short: true });
});

test("a flag stays on the free part of the map, and off the other flag", () => {
  expect(flagSide({ x: 400, y: 20 }, LONG, SHORT, [], FREE, []).side).toBe("bottom");
  const first = flagSide(down, LONG, SHORT, [], FREE, []);
  const second = flagSide({ x: 410, y: 300 }, LONG, SHORT, [], FREE, [first.box]);
  expect([first.side, second.side]).toEqual(["top", "bottom"]);
});

test("each name sits on its own route, away from the others", () => {
  const routes = [line([100, 300], [100, 100], [700, 100], [700, 300]), line([100, 300], [100, 500], [700, 500], [700, 300])];
  const [one, two] = nameSpots(routes, [LONG, LONG], 0, FREE, []);
  expect([one!.y, two!.y]).toEqual([100, 500]);
  expect(Math.abs(one!.x - 400)).toBeLessThan(20); // in the middle
});

test("where routes share a road, only the chosen one has its name there. Without it, each has one", () => {
  const same = line([100, 300], [700, 300]), other = line([100, 300], [100, 500], [700, 500]);
  expect(nameSpots([same, same], [LONG, LONG], 1, FREE, [])).toMatchObject([null, { y: 300 }]);
  const [one, two] = nameSpots([same, same, other], [LONG, LONG, LONG], 2, FREE, []);
  expect([one!.y, two!.y]).toEqual([300, 300]);
  expect(Math.abs(one!.x - two!.x)).toBeGreaterThan(LONG.width);
});

test("a name moves only when it has to, and is left out if there is no room", () => {
  const route = line([100, 300], [700, 300]), before = { x: 250, y: 300 };
  expect(nameSpots([route], [LONG], 0, FREE, [], [before])).toEqual([before]);
  expect(nameSpots([route], [LONG], 0, { ...FREE, left: 300 }, [], [before])[0]!.x).toBeGreaterThan(300);
  expect(nameSpots([route], [LONG], 0, { ...FREE, bottom: 250 }, [])).toEqual([null]);
});
