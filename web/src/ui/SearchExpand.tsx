// Button style 3 of 3: a small search button that opens into a search box with a list. Nothing is filled in beforehand. The list
// starts with places that people here know, so one tap is enough. Or the person points at the map.
import { useEffect, useId, useRef, useState } from "react";
import { type Place, searchPlaces, type Spot } from "../api";
import { bringIntoView } from "./opening";
import { PointIcon, SearchIcon } from "./icons";

type Props = {
  mark: "Start" | "Drop"; // the same word in the same colour is on the map
  label: string; value: Spot | null;
  open: boolean; onOpen: (open: boolean) => void;
  onPick: (spot: Spot) => void;
  onPoint: () => void; // they want to point at the map
};

export function SearchExpand({ mark, label, value, open, onOpen, onPick, onPoint }: Props) {
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const [text, setText] = useState("");
  const [found, setFound] = useState<Place[]>([]);
  const [active, setActive] = useState(-1); // which row the arrow keys are on. 0 is "Point at the map"
  const [message, setMessage] = useState("");
  const typed = text.trim();

  useEffect(() => {
    if (!open) return;
    const stop = new AbortController();
    const wait = setTimeout(() => { // until they stop typing
      searchPlaces(typed, stop.signal).then((places) => {
        setFound(places); setActive(typed && places.length ? 1 : -1);
        setMessage(places.length ? "" : `We don't know \u201c${typed}\u201d. Try an area or a landmark between Hebbal and Yelahanka.`);
      }).catch((problem: Error) => { if (!stop.signal.aborted) { setFound([]); setMessage(problem.message); } });
    }, typed ? 180 : 0);
    return () => { clearTimeout(wait); stop.abort(); };
  }, [open, typed]);

  useEffect(() => {
    if (!open) { setText(""); return; }
    // On a phone the keyboard would cover the list, so there they tap the box if they want to type
    if (matchMedia("(pointer: fine)").matches) input.current!.focus(); else list.current!.focus({ preventScroll: true });
    const outside = (e: PointerEvent) => { if (!box.current!.contains(e.target as Node)) onOpen(false); };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]); // onOpen is a new function every time, but it always does the same

  // Closing takes the box away, so give the keyboard its place back, unless something else has it already
  const refocus = () => void setTimeout(() => { if (document.activeElement === document.body) button.current?.focus(); });
  const choose = (row: number) => {
    const place = found[row - 1];
    if (row === 0) onPoint(); else if (place) onPick({ name: place.name, lat: place.lat, lon: place.lon });
    refocus();
  };
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") { onOpen(false); refocus(); }
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const rows = found.length + 1;
      setActive((now) => (now < 0 ? (e.key === "ArrowDown" ? 0 : rows - 1) : (now + (e.key === "ArrowDown" ? 1 : rows - 1)) % rows));
    } else if (e.key === "Enter" && active >= 0) { e.preventDefault(); choose(active); }
  };
  const row = (i: number) => ({ id: `${id}-${i}`, role: "option", "aria-selected": i === active, onClick: () => choose(i), style: { "--n": i } as React.CSSProperties });

  return (
    <div ref={box} className="search" data-open={open || undefined} data-set={value ? "" : undefined}
      onBlur={(e) => { if (e.relatedTarget && !box.current!.contains(e.relatedTarget)) onOpen(false); }}>
      <div className="bar">
        <b className="mark" data-end={mark === "Drop" ? "" : undefined} aria-hidden="true">{mark}</b>
        {open ? (
          <input ref={input} role="combobox" aria-label={label} aria-expanded="true" aria-controls={`${id}-list`} aria-autocomplete="list"
            aria-activedescendant={active >= 0 ? `${id}-${active}` : undefined} autoComplete="off" maxLength={60}
            placeholder={value?.name ?? "Type a place, or pick one"} value={text} onChange={(e) => setText(e.target.value)} onKeyDown={keys} />
        ) : (
          <button ref={button} type="button" aria-expanded="false" onClick={() => onOpen(true)}>
            {value ? <><span className="sr">{label}: </span>{value.name}<span className="sr">. Change it</span></> : label}
          </button>
        )}
        <SearchIcon />
      </div>
      <div className="drop" onTransitionEnd={bringIntoView(open)}><div>
        {open && <ul ref={list} tabIndex={-1} id={`${id}-list`} role="listbox" aria-label="Places" onMouseDown={(e) => e.preventDefault()}>
          <li {...row(0)}><PointIcon />Point at the map</li>
          {found.map((p, i) => <li key={`${p.name} ${p.lat}`} {...row(i + 1)}><span>{p.name}</span><small>{p.kind}</small></li>)}
        </ul>}
        {open && <p role="status">{message}</p>}
      </div></div>
    </div>
  );
}
