// Button style 1 of 3, for every ordinary click. Its words appear as random letters and then become readable. They do it again
// when a mouse or the keyboard reaches the button.
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { calm, decode } from "../scramble";

const LONG = 420; // milliseconds

export function useDecode(text: string) {
  const [shown, setShown] = useState(() => (calm() ? text : decode(text, 0)));
  const timer = useRef(0);
  const play = useCallback(() => {
    clearInterval(timer.current);
    if (calm()) { setShown(text); return; }
    const began = performance.now();
    timer.current = window.setInterval(() => {
      const done = Math.min(1, (performance.now() - began) / LONG);
      setShown(decode(text, done));
      if (done === 1) clearInterval(timer.current);
    }, 40);
  }, [text]);
  useEffect(() => { play(); return () => clearInterval(timer.current); }, [play]); // when it appears, and when the words change
  return [shown, play] as const;
}

type Props = {
  children: string; kind?: "main" | "line" | "plain"; icon?: ReactNode; disabled?: boolean; onClick?: () => void;
  href?: string; // makes it a link that opens in a new tab
  submit?: boolean; expanded?: boolean; current?: boolean;
};

export function DecodeButton({ children, kind = "line", icon, disabled, onClick, href, submit, expanded, current }: Props) {
  const [shown, play] = useDecode(children);
  // A screen reader always gets the real words, never the random letters
  const same = { className: `decode ${kind}`, "aria-label": children, onPointerEnter: play, onFocus: play };
  const inside = <>{icon}<span aria-hidden="true">{shown}</span></>;
  if (href) return <a {...same} href={href} target="_blank" rel="noopener" onClick={onClick}>{inside}</a>;
  return (
    <button {...same} type={submit ? "submit" : "button"} disabled={disabled} onClick={onClick} aria-expanded={expanded} aria-current={current ? "page" : undefined}>
      {inside}
    </button>
  );
}

// Something extra that stays hidden until it is asked for
export function More({ show, hide, children }: { show: string; hide: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="more">
      <DecodeButton kind="plain" expanded={open} onClick={() => setOpen(!open)}>{open ? hide : show}</DecodeButton>
      {open && <div className="arrive">{children}</div>}
    </div>
  );
}
