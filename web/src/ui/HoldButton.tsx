// Button style 2 of 3, for what must not happen by mistake: sending, saving, approving, signing out. It counts only after it was
// held for a moment. Letting go, or moving away, takes it back.
import { type ReactNode, useEffect, useRef, useState } from "react";
import { CheckIcon } from "./icons";

export const HOLD = 900; // milliseconds. style.css fills the button in the same time

type Props = {
  children: string;
  onHold: () => Promise<ReactNode | void>; // may give words to show when it worked. An error is shown too
  disabled?: boolean;
};

export function HoldButton({ children, onHold, disabled }: Props) {
  const [state, setState] = useState<"ready" | "holding" | "working" | "done">("ready");
  const [note, setNote] = useState<ReactNode>("");
  const [hint, setHint] = useState(""); // for a moment, instead of the button's own words
  const timer = useRef(0);
  const asked = useRef(0); // when a screen reader pressed for the first time
  const here = useRef(true);
  useEffect(() => { here.current = true; return () => { here.current = false; clearTimeout(timer.current); }; }, []);

  const start = () => {
    if (disabled || state !== "ready") return;
    clearTimeout(timer.current);
    setState("holding"); setNote(""); setHint("");
    timer.current = window.setTimeout(finish, HOLD);
  };
  const tell = (words: string, long: number) => {
    setHint(words);
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setHint(""), long);
  };
  const letGo = () => { if (state === "holding") { setState("ready"); tell("Keep holding", 1600); } };
  async function finish() {
    setState("working"); setNote(""); setHint("");
    try {
      const words = await onHold();
      if (!here.current) return; // what we did took this button away
      setState("done"); setNote(words ?? "");
      timer.current = window.setTimeout(() => setState("ready"), 2500);
    } catch (problem) {
      if (here.current) { setState("ready"); setNote((problem as Error).message); }
    }
  }
  // Screen readers and voice control press without holding. For them it takes two presses.
  const pressed = () => {
    if (disabled || state !== "ready") return;
    if (Date.now() - asked.current < 6000) { asked.current = 0; void finish(); return; }
    asked.current = Date.now(); tell("Press again", 6000);
  };
  const isKey = (e: React.KeyboardEvent) => e.key === " " || e.key === "Enter";

  return (
    <span className="hold">
      <button type="button" aria-label={children} data-state={state} aria-disabled={disabled || state === "working" || undefined}
        onPointerDown={(e) => {
          // A finger stays tied to the button it touched first. Untie it, so sliding away counts as moving away
          if (e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId);
          if (e.button === 0) start();
        }}
        onPointerUp={letGo} onPointerLeave={letGo} onPointerCancel={letGo} onBlur={letGo}
        onKeyDown={(e) => { if (isKey(e)) { e.preventDefault(); if (!e.repeat) start(); } }}
        onKeyUp={(e) => { if (isKey(e)) { e.preventDefault(); letGo(); } }}
        onClick={(e) => { if (e.detail === 0) pressed(); }}
        onContextMenu={(e) => e.preventDefault()}>
        <i aria-hidden="true" />{state === "done" ? <CheckIcon /> : <span className="ring" aria-hidden="true" />}
        <span className="words" data-hint={hint ? "" : undefined} aria-hidden="true"><span>{children}</span><span>{hint}</span></span>
      </button>
      <span role="status" className={hint ? "sr" : undefined}>{hint || note}</span>
    </span>
  );
}
