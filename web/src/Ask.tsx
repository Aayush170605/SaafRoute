// Say a trip in your own words. The answer shows how the sentence was understood, so a mistake is easy to see.
import { type FormEvent, useState } from "react";
import { askAssistant, type Said, type Wishes } from "./api";
import { DecodeButton } from "./ui/DecodeButton";
import { HoldButton } from "./ui/HoldButton";

type Props = {
  usual: Wishes; said: Said | null; onSaid: (said: Said) => void; // the last answer, so a follow-up question works
  onShow: () => void; onSave: (w: Wishes) => Promise<void>;
};

export function Ask({ usual, said, onSaid, onShow, onSave }: Props) {
  const [text, setText] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const ask = (e: FormEvent) => {
    e.preventDefault();
    if (busy || text.trim().length < 2) return;
    setBusy(true); setMessage("Thinking...");
    askAssistant(text, said?.form ?? null, usual)
      .then((got) => { onSaid(got); setText(""); setMessage(""); })
      .catch((problem: Error) => setMessage(problem.message))
      .finally(() => setBusy(false));
  };

  return (
    <section>
      <h1>Say it in your own words</h1>
      <form onSubmit={ask}>
        <label className="field">Your question
          <input maxLength={500} value={text} onChange={(e) => setText(e.target.value)} placeholder="Jakkur to Hebbal, clean air first" />
        </label>
        <DecodeButton kind="main" submit disabled={busy || text.trim().length < 2}>Ask</DecodeButton>
      </form>
      <div role="status">
        {message && <p>{message}</p>}
        {said && !busy && <div className="reply arrive" key={said.reply}>
          {said.understood.length > 0 && <p className="soft">I understood: {said.understood.join(". ")}.</p>}
          <p>{said.reply}</p>
          <div className="buttons">
            {said.trip && <DecodeButton onClick={onShow}>See the routes</DecodeButton>}
            {said.save && <HoldButton onHold={() => onSave(said.save!).then(() => "Saved.")}>Hold to always use this</HoldButton>}
          </div>
        </div>}
      </div>
      <p className="soft">Your words go to a language model of another company (Groq). It only reads the question. We look up the answer ourselves, and we keep nothing.</p>
    </section>
  );
}
