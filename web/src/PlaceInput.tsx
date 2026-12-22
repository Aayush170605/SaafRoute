import { useEffect, useId, useRef, useState } from "react";
import { type Place, type Position, searchPlaces } from "./api";
import { placeText } from "./text";

export type End = { text: string; at: Position | null };

// Every place the server has told us about, by its full text. So choosing one from the list needs no second question.
const known = new Map<string, Place>();

const remember = (found: Place[]) => { for (const p of found) known.set(placeText(p), p); };

// What the typed text means. A point from the map keeps its own position. Otherwise the best match counts.
export async function locate(e: End): Promise<End> {
  if (e.at || !e.text.trim()) return e;
  const same = known.get(e.text);
  if (same) return { text: e.text, at: same };
  const found = await searchPlaces(e.text);
  remember(found);
  return found[0] ? { text: placeText(found[0]), at: found[0] } : e;
}

export function PlaceInput({ label, value, onChange }: { label: string; value: End; onChange: (e: End) => void }) {
  const list = useId();
  const [found, setFound] = useState<Place[]>([]);
  const typed = useRef(false); // text that we filled in ourselves needs no search

  useEffect(() => {
    if (!typed.current || value.text.trim().length < 2 || known.has(value.text)) return;
    const stop = new AbortController();
    const wait = setTimeout(() => { // wait until the person stops typing
      searchPlaces(value.text, stop.signal).then((p) => { remember(p); setFound(p); }).catch(() => {});
    }, 200);
    return () => { clearTimeout(wait); stop.abort(); };
  }, [value.text]);

  return (
    <label>{label}
      <input list={list} autoComplete="off" required maxLength={60} value={value.text}
        onChange={(e) => { typed.current = true; onChange({ text: e.target.value, at: null }); }} />
      <datalist id={list}>{found.map((p) => <option key={placeText(p)} value={placeText(p)} />)}</datalist>
    </label>
  );
}
