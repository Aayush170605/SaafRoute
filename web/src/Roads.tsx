// Road problems that count right now, and a form to report one
import { useState } from "react";
import { endProblem, type Incident, type Position, type Problem, report } from "./api";
import { PROBLEM_NAMES, problemText } from "./text";
import { DecodeButton } from "./ui/DecodeButton";
import { HoldButton } from "./ui/HoldButton";

type Props = {
  list: Incident[]; signedIn: boolean; reviewer: boolean; onEnded: () => void;
  reporting: boolean; onReporting: (on: boolean) => void; at: Position | null; onPoint: () => void; onSent: () => void;
};

export function Roads({ list, signedIn, reviewer, onEnded, reporting, onReporting, at, onPoint, onSent }: Props) {
  return (
    <section>
      <h1>Road problems</h1>
      {list.length ? <ul className="list">{list.map((p) => (
        <li key={p.id}><p>{problemText(p, new Date())}</p>
          {reviewer && <HoldButton onHold={() => endProblem(p.id).then(onEnded)}>Hold to end it</HoldButton>}</li>
      ))}</ul> : <p>We know of no closed or slow roads right now.</p>}
      <p className="soft">Routes never use closed roads, and count slow ones as taking twice as long.</p>
      {signedIn && (reporting ? <ReportForm at={at} onPoint={onPoint} onSent={onSent} onClose={() => onReporting(false)} />
        : <DecodeButton kind="main" onClick={() => onReporting(true)}>Report a problem</DecodeButton>)}
    </section>
  );
}

function ReportForm({ at, onPoint, onSent, onClose }: { at: Position | null; onPoint: () => void; onSent: () => void; onClose: () => void }) {
  const [kind, setKind] = useState<Problem | null>(null);
  const [note, setNote] = useState("");
  const send = async () => {
    const made = await report(kind!, at!, note);
    setNote(""); setKind(null); onSent();
    return made.status === "approved" ? `Thank you. Someone else reported ${made.road_name} too, so it counts now.` : `Thank you. A reviewer will look at it (${made.road_name}).`;
  };
  return (
    <div className="report arrive">
      <h2>Report a problem</h2>
      <fieldset className="chips">
        <legend>What is wrong?</legend>
        {(Object.keys(PROBLEM_NAMES) as Problem[]).map((k) => (
          <label key={k} data-on={k === kind ? "" : undefined}><input className="sr" type="radio" name="kind" checked={k === kind} onChange={() => setKind(k)} />{PROBLEM_NAMES[k]}</label>
        ))}
      </fieldset>
      <div className="where"><p>{at ? "The place is marked on the map." : "Where is it?"}</p><DecodeButton onClick={onPoint}>{at ? "Change the place" : "Point at the map"}</DecodeButton></div>
      <label className="field">Note for the reviewer (optional)
        <input maxLength={200} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <div className="buttons">
        <HoldButton disabled={!at || !kind} onHold={send}>Hold to send</HoldButton>
        <DecodeButton kind="plain" onClick={onClose}>Close</DecodeButton>
      </div>
    </div>
  );
}
