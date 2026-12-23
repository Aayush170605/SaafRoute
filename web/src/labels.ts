// Where the words on the map go: the flags at both ends, and the name of each route. Only sums here, no drawing, so it can be tested.
// Everything is in pixels.
type Dot = { x: number; y: number };
export type Size = { width: number; height: number };
export type Box = { left: number; top: number; right: number; bottom: number };
export type Side = "top" | "bottom" | "right" | "left";

const STEP = 12; // how far apart the places are that we try
const GAP = 6; // between two things on the map
const CLEAR = 60; // farther away from the other routes than this is no better
const LINE = 10; // from the middle of a route to its edge, and a little air
const POLE = 18; // from the middle of a flag's dot to the flag, as in style.css

const around = (x: number, y: number, { width, height }: Size): Box => ({ left: x - width / 2, right: x + width / 2, top: y - height / 2, bottom: y + height / 2 });
const touch = (a: Box, b: Box) => a.left < b.right + GAP && b.left < a.right + GAP && a.top < b.bottom + GAP && b.top < a.bottom + GAP;
const inside = (a: Box, b: Box) => a.left >= b.left && a.right <= b.right && a.top >= b.top && a.bottom <= b.bottom;
const distance = (b: Box, p: Dot) => Math.hypot(Math.max(b.left - p.x, 0, p.x - b.right), Math.max(b.top - p.y, 0, p.y - b.bottom));

// Points along a line, STEP pixels apart
function walk(line: Dot[]): Dot[] {
  const dots = line.slice(0, 1);
  let next = STEP; // how far it is to the next point
  line.slice(1).forEach((to, i) => {
    const from = line[i]!, length = Math.hypot(to.x - from.x, to.y - from.y);
    for (; next <= length; next += STEP) dots.push({ x: from.x + ((to.x - from.x) * next) / length, y: from.y + ((to.y - from.y) * next) / length });
    next -= length;
  });
  return dots;
}

// A flag stands on the side of its dot where it covers nothing, above if it can. It has two sizes: with the name of the place, and
// short, with only its word. The short one is for when the long one would cover a route.
export type Stand = { side: Side; short: boolean; box: Box };
export function flagSide(at: Dot, long: Size, short: Size, lines: Dot[][], free: Box, taken: Box[]): Stand {
  const dots = lines.flatMap(walk);
  const stands = [long, short].flatMap((size): (Stand & { cost: number })[] => {
    const x = POLE + size.width / 2, y = POLE + size.height / 2;
    const sides: [Side, Box][] = [["top", around(at.x, at.y - y, size)], ["bottom", around(at.x, at.y + y, size)], ["right", around(at.x + x, at.y, size)], ["left", around(at.x - x, at.y, size)]];
    return sides.map(([side, box]) => ({ side, box, short: size === short,
      cost: dots.filter((d) => distance(box, d) < LINE).length + (inside(box, free) ? 0 : 1000) + (taken.some((t) => touch(box, t)) ? 1000 : 0) }));
  });
  return stands.reduce((best, one) => (one.cost < best.cost ? one : best));
}

// A name sits on its own route, as far as possible from the other routes, and rather in the middle than at an end. It covers nothing
// that is there already, so if there is no room it isn't shown. The chosen route goes first, and no other name may be on its line.
// `now` is where the names are: one that is still fine stays there.
export function nameSpots(lines: Dot[][], sizes: Size[], chosen: number, free: Box, taken: Box[], now: (Dot | null)[] = []): (Dot | null)[] {
  const dots = lines.map(walk), full = [...taken], spots: (Dot | null)[] = lines.map(() => null);
  const order = dots.map((_, i) => i).sort((a, b) => Number(b === chosen) - Number(a === chosen));
  for (const i of order) {
    const own = dots[i]!, others = dots.flatMap((d, j) => (j === i ? [] : d)), size = sizes[i]!, old = now[i];
    const score = (at: Dot, fromMiddle = 0) => {
      const box = around(at.x, at.y, size);
      if (!inside(box, free) || full.some((f) => touch(box, f))) return -Infinity;
      if (i !== chosen && dots[chosen]?.some((d) => distance(box, d) < GAP)) return -Infinity;
      return Math.min(CLEAR, ...others.map((o) => distance(box, o))) - 20 * fromMiddle;
    };
    const tries = own.map((at, n) => ({ at, points: score(at, Math.abs(n / own.length - 0.5)) }));
    const spot = old && score(old) > 0 ? old : tries.reduce((best, one) => (one.points > best.points ? one : best), { at: null as Dot | null, points: -Infinity }).at;
    if (spot) full.push(around(spot.x, spot.y, size));
    spots[i] = spot;
  }
  return spots;
}
