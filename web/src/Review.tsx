// Only for reviewers: hand in a notice for the agent to read, and decide about what is waiting
import { useCallback, useEffect, useState } from "react";
import { approve, type Decision, getNotices, getWaiting, handIn, type Incident, type Notice, type Problem, reject, type Severity, type Waiting } from "./api";
import { PROBLEM_NAMES, SEVERITY_NAMES, when } from "./text";
import { DecodeButton } from "./ui/DecodeButton";
import { HoldButton } from "./ui/HoldButton";

const LENGTHS = [150, 300, 600, 1000, 1500];
const later = (p: Incident) => new Date(p.starts_at) > new Date();
const STATUS: Record<Notice["status"], string> = { new: "Waiting to be read", working: "Being read", proposed: "Proposed", ignored: "Ignored", "needs a person": "Needs a person" };

export function Review({ onDecided, onLook }: { onDecided: () => void; onLook: (p: Incident | null) => void }) {
  const [list, setList] = useState<Waiting[]>([]);
  const [notices, setNotices] = useState<Notice[]>([]);
  const [text, setText] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(() => {
    getWaiting().then(setList).catch((e: Error) => setMessage(e.message));
    getNotices().then(setNotices).catch(() => {}); // the agent may be off. Reviewing still works
  }, []);
  useEffect(load, [load]);

  // Look again while the agent is reading
  const reading = notices.some((n) => n.status === "new" || n.status === "working");
  useEffect(() => {
    if (!reading) return;
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, [reading, load]);

  const send = () => void handIn(text).then(() => { setText(""); setMessage(""); load(); }).catch((e: Error) => setMessage(e.message));
  // The card goes away when its problem is decided, so the result is shown up here
  const decide = async (what: Promise<unknown>, done: string) => { try { await what; setMessage(done); onLook(null); onDecided(); } finally { load(); } };

  return (
    <section>
      <h1>{list.length ? `${list.length} waiting for you` : "Nothing is waiting"}</h1>
      <p role="status">{message}</p>
      {list.map((p) => (
        <Card key={p.id} problem={p} onLook={() => onLook(p)}
          onApprove={(changes) => decide(approve(p.id, changes), `Approved. Routes follow ${later(p) ? `from ${when(p.starts_at, new Date())}` : "in a few seconds"}.`)}
          onReject={() => decide(reject(p.id), "Rejected.")} />
      ))}
      <label className="field">Paste a traffic notice
        <textarea rows={3} maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} placeholder="Bellary Road is closed near Hebbal till 6 pm" />
      </label>
      <DecodeButton disabled={text.trim().length < 10} onClick={send}>Let the agent read it</DecodeButton>
      <p className="soft">A language model of another company (Groq) reads the text, so leave out names and phone numbers. It can only propose. You decide.</p>
      {notices.length > 0 && <ul className="list">{notices.slice(0, 5).map((n) => (
        <li key={n.id}><p><b>{STATUS[n.status]}</b>{n.result && `: ${n.result}`}</p><p className="soft">{n.text}</p></li>
      ))}</ul>}
    </section>
  );
}

function Card({ problem: p, onApprove, onReject, onLook }: { problem: Waiting; onApprove: (changes: Decision) => Promise<void>; onReject: () => Promise<void>; onLook: () => void }) {
  const [kind, setKind] = useState<Problem>(p.kind);
  const [severity, setSeverity] = useState<Severity>(p.severity);
  const [metres, setMetres] = useState(p.metres);
  const [hours, setHours] = useState(0); // 0: as proposed
  const starts = later(p) ? `, from ${when(p.starts_at, new Date())}` : "";
  return (
    <article className="waiting">
      <h2>{p.road_name}{starts}</h2>
      {p.by_agent ? <blockquote>{p.notice}</blockquote> : <p>{p.note ? `Reported: ${p.note}` : "Reported by a user, without a note."}</p>}
      {p.remark && <p className="soft">{p.remark}</p>}
      <DecodeButton kind="plain" onClick={onLook}>Show it on the map</DecodeButton>
      <div className="choices">
        <label className="field">Problem <select value={kind} onChange={(e) => setKind(e.target.value as Problem)}>{Object.entries(PROBLEM_NAMES).map(([k, name]) => <option key={k} value={k}>{name}</option>)}</select></label>
        <label className="field">Cars <select value={severity} onChange={(e) => setSeverity(e.target.value as Severity)}>{Object.entries(SEVERITY_NAMES).map(([k, name]) => <option key={k} value={k}>{name}</option>)}</select></label>
        <label className="field">Length each way <select value={metres} onChange={(e) => setMetres(+e.target.value)}>{[...new Set([...LENGTHS, p.metres])].sort((a, b) => a - b).map((m) => <option key={m} value={m}>{m} m</option>)}</select></label>
        <label className="field">Ends <select value={hours} onChange={(e) => setHours(+e.target.value)}>
          <option value={0}>{p.ends_at ? when(p.ends_at, new Date()) : "as usual"}</option>
          {[1, 2, 4, 8, 24].map((h) => <option key={h} value={h}>after {h} h</option>)}</select></label>
      </div>
      <div className="buttons">
        <HoldButton onHold={() => onApprove({ kind, severity, metres, ...(hours ? { hours } : {}) })}>Hold to approve</HoldButton>
        <HoldButton onHold={onReject}>Hold to reject</HoldButton>
      </div>
    </article>
  );
}
