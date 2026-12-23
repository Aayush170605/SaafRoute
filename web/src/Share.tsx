// Navigation happens in Google Maps, mostly on a phone. So: open the link, email it to yourself, or scan it.
import { useMemo, useState } from "react";
import { encode } from "uqr";
import type { Route } from "./api";
import { CREAM, INK } from "./palette";
import { DecodeButton } from "./ui/DecodeButton";
import { HoldButton } from "./ui/HoldButton";

// testInbox: where to read the email if real email isn't set up
type Props = { route: Route; email: string | null; testInbox: string; onSend: () => Promise<unknown> };

export function Share({ route, email, testInbox, onSend }: Props) {
  const [opened, setOpened] = useState(false);
  const send = () => onSend().then(() => (testInbox
    ? <>Real email isn't set up yet, so it is in the <a href={testInbox} target="_blank" rel="noopener">test inbox</a>.</> : `Sent to ${email}.`));
  return (
    <div className="share">
      <DecodeButton kind="main" href={route.google} onClick={() => setOpened(true)}>Open in Google Maps</DecodeButton>
      {(opened || route.careful) && <p className={route.careful ? "careful" : "soft arrive"}>{route.expect}</p>}
      {email && <HoldButton onHold={send}>Hold to email it to me</HoldButton>}
    </div>
  );
}

export function QR({ text }: { text: string }) {
  const code = useMemo(() => encode(text, { border: 3 }), [text]);
  const path = code.data.flatMap((row, y) => row.flatMap((dark, x) => (dark ? [`M${x} ${y}h1v1h-1z`] : []))).join("");
  return (
    <svg className="qr" viewBox={`0 0 ${code.size} ${code.size}`} role="img" aria-label="QR code that opens this route in Google Maps" shapeRendering="crispEdges">
      <rect width="100%" height="100%" fill={CREAM} /><path d={path} fill={INK} />
    </svg>
  );
}
