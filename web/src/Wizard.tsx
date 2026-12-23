// Three short questions after signing up, one at a time. The answers decide which route comes first.
import { type FormEvent, useEffect, useRef, useState } from "react";
import type { Profile, Tag } from "./api";
import { LimitCards, NameBox, OrderCards } from "./Questions";
import { complete } from "./text";
import { DecodeButton } from "./ui/DecodeButton";
import { HoldButton } from "./ui/HoldButton";
import { Logo } from "./ui/icons";

const STEPS = [
  { title: "What should we call you?", hint: "Only you will see it. You can also leave it empty." },
  { title: "What matters most to you on the road?", hint: "Tap them in order, the most important first." },
  { title: "How much longer may a better route take?", hint: "We never suggest a route that takes longer than this, compared with the fastest one." },
];

export function Wizard({ guest, onSave }: { guest: boolean; onSave: (p: Profile) => Promise<void> }) {
  const [step, setStep] = useState(0);
  const [name, setName] = useState("");
  const [order, setOrder] = useState<Tag[]>([]);
  const [limit, setLimit] = useState(0);
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => { if (step) title.current!.focus(); }, [step]); // so a screen reader reads the new question

  const answered = [true, order.length > 0, limit > 0][step];
  const next = (e?: FormEvent) => { e?.preventDefault(); if (answered && step < 2) setStep(step + 1); };
  return (
    <main className="wizard">
      <header><Logo /><p>Question {step + 1} of 3</p></header>
      <div className="progress" aria-hidden="true">{STEPS.map((s, i) => <i key={s.title} data-on={i <= step ? "" : undefined} />)}</div>
      <form key={step} className="arrive" onSubmit={next}>
        <h1 ref={title} tabIndex={-1}>{STEPS[step]!.title}</h1>
        <p>{STEPS[step]!.hint}</p>
        {step === 0 && <NameBox name={name} onChange={setName} />}
        {step === 1 && <OrderCards order={order} onChange={setOrder} />}
        {step === 2 && <LimitCards limit={limit} onChange={setLimit} />}
        <div className="buttons">
          {step < 2 ? <DecodeButton kind="main" submit disabled={!answered}>{step === 0 && !name.trim() ? "Skip" : "Next"}</DecodeButton>
            : <HoldButton disabled={!answered} onHold={() => onSave({ name: name.trim(), ranking: complete(order), limit, saved: true })}>Hold to start</HoldButton>}
          {step > 0 && <DecodeButton kind="plain" onClick={() => setStep(step - 1)}>Back</DecodeButton>}
        </div>
      </form>
      <footer>{guest ? "Your answers stay in this browser tab only." : "We keep your email address, these answers and the road problems you report."} We never keep your trips.</footer>
    </main>
  );
}
