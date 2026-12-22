import { useEffect, useState } from "react";
import { approve, getWaiting, type Incident, type Position, type Problem, reject, report } from "./api";
import { clock, PROBLEM_NAMES } from "./text";

const KINDS = Object.keys(PROBLEM_NAMES) as Problem[];

export function ProblemList({ list }: { list: Incident[] }) {
  if (!list.length) return null;
  return (
    <section>
      <h2>Road problems now</h2>
      <ul className="problems">{list.map((p) => <li key={p.id}><b>{PROBLEM_NAMES[p.kind]}</b>, {p.road_name}, until {clock(p.ends_at!)}</li>)}</ul>
      <p className="muted">Shown for your information. Routes don't avoid these yet.</p>
    </section>
  );
}

type ReportProps = { at: Position | null; tripStart: Position | null; onPlace: (p: Position | null) => void; onClose: () => void };

export function ReportForm({ at, tripStart, onPlace, onClose }: ReportProps) {
  const [kind, setKind] = useState<Problem>("closed");
  const [note, setNote] = useState("");
  const [message, setMessage] = useState("");
  const send = () => {
    if (!at) { setMessage("Click the road on the map first."); return; }
    report(kind, at, note)
      .then((r) => { setMessage(`Thank you. A reviewer will look at it (${r.road_name}).`); setNote(""); onPlace(null); })
      .catch((e: Error) => setMessage(e.message));
  };
  return (
    <section className="report">
      <h2>Report a problem</h2>
      <p>{at ? `Chosen: ${at.lat.toFixed(4)}, ${at.lon.toFixed(4)}` : "Click the road on the map."}
        {tripStart && !at && <> <button type="button" className="plain" onClick={() => onPlace(tripStart)}>Or use the start of my trip</button></>}</p>
      <label>What is wrong?
        <select value={kind} onChange={(e) => setKind(e.target.value as Problem)}>{KINDS.map((k) => <option key={k} value={k}>{PROBLEM_NAMES[k]}</option>)}</select>
      </label>
      <label>Note for the reviewer (optional)
        <input maxLength={200} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <button type="button" className="go" onClick={send}>Send report</button>{" "}
      <button type="button" className="plain" onClick={onClose}>Close</button>
      <p role="status" className="muted">{message}</p>
    </section>
  );
}

// Only for reviewers. Every approval ends by itself.
export function Review({ onDecided }: { onDecided: () => void }) {
  const [list, setList] = useState<Incident[]>([]);
  const [hours, setHours] = useState(4);
  const [message, setMessage] = useState("");
  const load = () => getWaiting().then(setList).catch((e: Error) => setMessage(e.message));
  useEffect(() => { void load(); }, []);
  const decide = (what: Promise<unknown>, done: string) =>
    what.then(() => { setMessage(done); onDecided(); }).catch((e: Error) => setMessage(e.message)).finally(() => void load());
  return (
    <section>
      <h2>Waiting for you to review ({list.length})</h2>
      {list.length > 0 && <label>Approve for <select value={hours} onChange={(e) => setHours(+e.target.value)}>{[1, 2, 4, 8, 24].map((h) => <option key={h} value={h}>{h} h</option>)}</select></label>}
      <ul className="problems">{list.map((p) => (
        <li key={p.id}><b>{PROBLEM_NAMES[p.kind]}</b>, {p.road_name}{p.note && `: ${p.note}`}{" "}
          <button type="button" onClick={() => void decide(approve(p.id, hours), "Approved.")}>Approve</button>{" "}
          <button type="button" onClick={() => void decide(reject(p.id), "Rejected.")}>Reject</button></li>
      ))}</ul>
      <p role="status" className="muted">{message}</p>
    </section>
  );
}
