import { useEffect, useRef, useState } from "react";
import { getPriorities, type Priorities, savePriorities } from "./api";
import { move, PRIORITY_NAMES } from "./text";

const LIMITS = [0.05, 0.1, 0.2, 0.3, 0.5];

// Drag the rows, or use the arrow buttons. The buttons also work with a keyboard and a screen reader.
export function PriorityList({ onSaved }: { onSaved: () => void }) {
  const [saved, setSaved] = useState<Priorities | null>(null);
  const [now, setNow] = useState<Priorities | null>(null);
  const [message, setMessage] = useState("");
  const rows = useRef<HTMLOListElement>(null);
  const dragging = useRef<number | null>(null);

  useEffect(() => {
    getPriorities().then((p) => { setSaved(p); setNow(p); }).catch((e: Error) => setMessage(e.message));
  }, []);
  if (!now) return <p className="muted" role="status">{message || "Loading your priorities..."}</p>;

  const reorder = (from: number, to: number) => {
    if (to < 0 || to >= now.ranking.length || to === from) return;
    setNow({ ...now, ranking: move(now.ranking, from, to) });
    setMessage(`${PRIORITY_NAMES[now.ranking[from]!]} is now number ${to + 1}.`);
  };

  // Which row is the pointer over? Works the same for a mouse and a finger.
  const drag = (y: number) => {
    if (dragging.current === null) return;
    const over = [...rows.current!.children].findIndex((r) => { const box = r.getBoundingClientRect(); return y >= box.top && y <= box.bottom; });
    if (over >= 0 && over !== dragging.current) { reorder(dragging.current, over); dragging.current = over; }
  };

  const save = () => savePriorities({ ranking: now.ranking, limit: now.limit })
    .then(() => { setSaved(now); setMessage("Saved."); onSaved(); })
    .catch((e: Error) => setMessage(e.message));

  const changed = saved!.limit !== now.limit || saved!.ranking.some((p, i) => p !== now.ranking[i]);
  return (
    <section className="priorities">
      <h2>What matters most to you?</h2>
      <p className="muted">Put the most important at the top. Drag, or use the arrows.</p>
      <ol ref={rows}>
        {now.ranking.map((p, i) => (
          <li key={p}>
            <span className="grip" aria-hidden="true"
              onPointerDown={(e) => { dragging.current = i; e.currentTarget.setPointerCapture(e.pointerId); }}
              onPointerMove={(e) => drag(e.clientY)} onPointerUp={() => { dragging.current = null; }} onPointerCancel={() => { dragging.current = null; }}>
              <span className="number">{i + 1}</span>{PRIORITY_NAMES[p]}
            </span>
            <button type="button" aria-label={`Move ${PRIORITY_NAMES[p]} up`} disabled={i === 0} onClick={() => reorder(i, i - 1)}>↑</button>
            <button type="button" aria-label={`Move ${PRIORITY_NAMES[p]} down`} disabled={i === now.ranking.length - 1} onClick={() => reorder(i, i + 1)}>↓</button>
          </li>
        ))}
      </ol>
      <label className="limit">Most extra time{" "}
        <select value={now.limit} onChange={(e) => setNow({ ...now, limit: +e.target.value })}>
          {LIMITS.map((l) => <option key={l} value={l}>{Math.round(l * 100)}% longer</option>)}
        </select>
      </label>
      <button type="button" className="go" disabled={!changed} onClick={() => void save()}>Save priorities</button>
      <p role="status" className="muted">{message}</p>
    </section>
  );
}
