// Text decode: random letters that turn into words. Only sums here, no drawing, so it can be tested.
const LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789#%&*+=<>/?";
export const anyLetter = () => LETTERS[Math.floor(Math.random() * LETTERS.length)]!;

// Some people get dizzy from moving things and say so in their system settings. Then everything stands still.
export const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

// The text when a share `done` of it (0 to 1) is readable, from the start. Spaces stay, so the words keep their places.
export function decode(text: string, done: number, letter = anyLetter): string {
  const readable = Math.floor(done * text.length);
  return [...text].map((c, i) => (i < readable || c === " " ? c : letter())).join("");
}

// A piece of a line. `part` says which part of the paragraph it belongs to, or -1 for a piece that ends up empty.
export type Run = { part: number; text: string };

// Breaks the parts into lines of at most `width` letters. They run on without a break, as one paragraph.
export function wrap(parts: string[], width: number): Run[][] {
  const lines: Run[][] = [];
  let line: Run[] = [], used = width; // full, so the first word starts a line
  parts.forEach((text, part) => {
    for (const word of text.split(" ")) {
      if (used + 1 + word.length > width) { lines.push(line = [{ part, text: word }]); used = word.length; continue; }
      const last = line.at(-1)!;
      if (last.part === part) last.text += ` ${word}`;
      else line.push({ part: -1, text: " " }, { part, text: word });
      used += 1 + word.length;
    }
  });
  return lines;
}

// Puts the lines in the middle of a page of `columns` x `rows` letters and fills the rest with empty pieces.
export function fillPage(lines: Run[][], columns: number, rows: number, left: number): Run[][] {
  const empty = (n: number): Run[] => (n > 0 ? [{ part: -1, text: " ".repeat(n) }] : []);
  const above = Math.max(0, Math.floor((rows - lines.length) / 2));
  const page = lines.map((line) => {
    const used = line.reduce((n, run) => n + run.text.length, 0);
    return [...empty(left), ...line, ...empty(columns - left - used)];
  });
  const below = Math.max(0, rows - above - lines.length);
  return [...Array.from({ length: above }, () => empty(columns)), ...page, ...Array.from({ length: below }, () => empty(columns))];
}

// When each letter stops changing, in milliseconds. The paragraph becomes readable from top to bottom, and the letters around
// it disappear at random moments.
export function settleTimes(page: Run[][], random = Math.random): number[][] {
  const words = page.filter((line) => line.some((run) => run.part >= 0)).length || 1;
  let line = 0;
  return page.map((runs) => {
    const inParagraph = runs.some((run) => run.part >= 0);
    const place = line / words;
    if (inParagraph) line++;
    return runs.flatMap((run) => [...run.text].map(() => (run.part >= 0 ? 500 + 1500 * place : 250) + (run.part >= 0 ? 600 : 1900) * random()));
  });
}
export const LONGEST = 2600; // after this, every letter has settled
