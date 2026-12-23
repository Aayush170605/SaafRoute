// The only page that people see before they sign in. Random letters fill the screen and turn into one paragraph. It has four
// parts, and each has its own colour: what we do, why, our goal, and what is different here.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { signIn, signUp } from "./auth";
import { anyLetter, calm, fillPage, LONGEST, type Run, settleTimes, wrap } from "./scramble";
import { DecodeButton } from "./ui/DecodeButton";
import { Logo } from "./ui/icons";

const PARTS = [
  { name: "What we do", text: "SaafRoute finds up to four ways to drive across North Bengaluru: the fastest, the shortest, the quietest and the cleanest." },
  { name: "Why", text: "Most maps put speed first and leave out the air you breathe and the noise you sit in. We built this because both matter." },
  { name: "Our goal", text: "Our goal: nobody takes the loudest, dirtiest road just because it was the default." },
  { name: "What is different", text: "So we ask what matters to you, put that route on top, show what it costs you in minutes, and say so when there is no real difference." },
];
const TEXTS = PARTS.map((p) => p.text);
const LINE = 1.62; // the height of a line. style.css has the same number
const WIDEST = 62; // letters in a line. Longer lines are hard to read

type Look = { size: number; shift: number; page: Run[][] };

// The biggest letters with which the whole paragraph still fits. `shape` is how wide a letter of 1 pixel is.
function layOut(width: number, height: number, shape: number): Look {
  const edge = width > 760 ? 40 : 18;
  for (let size = 34; ; size--) {
    const letter = size * shape, rows = Math.floor(height / (size * LINE));
    const lines = wrap(TEXTS, Math.min(Math.floor((width - 2 * edge) / letter), WIDEST));
    if (lines.length > rows && size > 12) continue;
    // Random letters go past both sides of the window. The shift puts the paragraph exactly under the logo
    const left = Math.ceil(edge / letter), shift = edge - left * letter;
    return { size, shift, page: fillPage(lines, Math.ceil((width - shift) / letter), rows, left) };
  }
}

function letterShape(): number {
  const pen = document.createElement("canvas").getContext("2d")!;
  pen.font = "500 100px 'DM Mono'";
  return pen.measureText("0").width / 100;
}

export function Welcome() {
  const space = useRef<HTMLDivElement>(null);
  const pieces = useRef<(HTMLSpanElement | null)[]>([]);
  const began = useRef(0);
  const [look, setLook] = useState<Look | null>(null);
  const [settled, setSettled] = useState(calm);
  const [trouble, setTrouble] = useState("");
  const go = (page: () => Promise<void>) => { setTrouble(""); page().catch(() => setTrouble("Sign-in doesn't answer. Try again in a moment.")); };

  // Fit the paragraph to the window, now and whenever the window changes. The font must be there first, or the sums are wrong.
  useEffect(() => {
    const watch = new ResizeObserver(() => setLook(layOut(space.current!.clientWidth, space.current!.clientHeight, letterShape())));
    let gone = false;
    void document.fonts.load("500 20px 'DM Mono'").catch(() => {}).then(() => { if (!gone) watch.observe(space.current!); });
    return () => { gone = true; watch.disconnect(); };
  }, []);

  // The show. It changes the letters on the page directly, because React has no need to know about each of them.
  useLayoutEffect(() => {
    if (!look || settled) return;
    const times = settleTimes(look.page);
    began.current ||= performance.now();
    const draw = () => {
      const now = performance.now() - began.current;
      if (now > LONGEST) { setSettled(true); return; }
      let n = 0;
      look.page.forEach((runs, row) => {
        let at = 0;
        for (const { text } of runs) {
          const piece = pieces.current[n++]!, when = times[row]!.slice(at, (at += text.length));
          piece.textContent = [...text].map((c, i) => (now >= when[i]! ? c : anyLetter())).join("");
          if (now >= Math.min(...when)) piece.dataset.on = ""; // the colour comes in as soon as the first letter is right
        }
      });
    };
    draw();
    const timer = setInterval(draw, 50);
    const skip = () => setSettled(true); // nobody has to wait for it
    addEventListener("pointerdown", skip); addEventListener("keydown", skip);
    return () => { clearInterval(timer); removeEventListener("pointerdown", skip); removeEventListener("keydown", skip); };
  }, [look, settled]);

  let n = 0;
  return (
    <main className="welcome">
      <h1><Logo /></h1>
      <p className="sr">{TEXTS.join(" ")}</p>
      <div className="letters" ref={space} aria-hidden="true" style={{ fontSize: look?.size, textIndent: look?.shift }}>
        {/* A new key makes React write the real words again after the show */}
        {look && <div key={settled ? "words" : "letters"}>{look.page.map((runs, row) => (
          <div key={row}>{runs.map((run, i) => {
            const me = n++;
            return <span key={i} ref={(piece) => { pieces.current[me] = piece; }} className={run.part < 0 ? undefined : `tone${run.part}`} data-on={settled ? "" : undefined}>{run.text}</span>;
          })}</div>
        ))}</div>}
      </div>
      <ul className="legend" aria-hidden="true">{PARTS.map((p, i) => <li key={p.name}><i className={`tone${i}`} />{p.name}</li>)}</ul>
      <div className="enter">
        <p role="status">{trouble}</p>
        <DecodeButton kind="main" onClick={() => go(signUp)}>Sign up</DecodeButton>
        <DecodeButton onClick={() => go(signIn)}>Sign in</DecodeButton>
      </div>
    </main>
  );
}
