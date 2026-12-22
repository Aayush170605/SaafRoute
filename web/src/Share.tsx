import { useMemo, useState } from "react";
import { encode } from "uqr";
import type { Route } from "./api";

type Props = { route: Route; email: string | null; testInbox: string; onSend: () => Promise<unknown> };

// Navigation happens in Google Maps on a phone. So: open the link, email it to yourself, or scan it.
export function Share({ route, email, testInbox, onSend }: Props) {
  const [message, setMessage] = useState("");
  const [sent, setSent] = useState(false);
  const [sending, setSending] = useState(false);
  const send = () => {
    setSending(true); setSent(false); setMessage("Sending...");
    onSend().then(() => { setSent(true); setMessage(testInbox ? "Real email isn't set up yet, so it stayed on this computer." : `Sent to ${email}. Open it on your phone.`); }).catch((e: Error) => setMessage(e.message)).finally(() => setSending(false));
  };
  return (
    <section className="share">
      <a className="go" href={route.google} target="_blank" rel="noopener">Open in Google Maps</a>
      {email && <button type="button" className="second" disabled={sending} onClick={send}>Email it to me</button>}
      <p role="status" className="muted">{message}{sent && testInbox && <> <a href={testInbox} target="_blank" rel="noopener">Read it here</a></>}</p>
      <details className="qr"><summary>Scan it with your phone</summary><QR text={route.google} /></details>
      <p className="muted">Google may choose other roads between the stops we send.</p>
    </section>
  );
}

function QR({ text }: { text: string }) {
  const code = useMemo(() => encode(text, { border: 3 }), [text]);
  const path = code.data.flatMap((row, y) => row.flatMap((dark, x) => (dark ? [`M${x} ${y}h1v1h-1z`] : []))).join("");
  return (
    <svg viewBox={`0 0 ${code.size} ${code.size}`} role="img" aria-label="QR code that opens this route in Google Maps" shapeRendering="crispEdges">
      <rect width="100%" height="100%" fill="#fff" /><path d={path} fill="#191919" />
    </svg>
  );
}
