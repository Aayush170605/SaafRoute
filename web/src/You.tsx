// What this person told us, to change at any time. And what the numbers in this app are worth.
import { useState } from "react";
import type { Profile } from "./api";
import { signOut } from "./auth";
import { LimitCards, NameBox, OrderCards } from "./Questions";
import { complete } from "./text";
import { More } from "./ui/DecodeButton";
import { HoldButton } from "./ui/HoldButton";

export function You({ profile, email, onSave }: { profile: Profile; email: string | null; onSave: (p: Profile) => Promise<void> }) {
  const [name, setName] = useState(profile.name);
  const [order, setOrder] = useState(profile.ranking);
  const [limit, setLimit] = useState(profile.limit);
  const now: Profile = { ...profile, name: name.trim(), ranking: complete(order, profile.ranking), limit };
  const changed = now.name !== profile.name || now.limit !== profile.limit || now.ranking.some((t, i) => t !== profile.ranking[i]);
  return (
    <section>
      <h1>What matters to you</h1>
      <p className="soft">Tap the cards in order, the most important first. That route always comes first.</p>
      <OrderCards order={order} onChange={setOrder} />
      <h2>The most extra time for it</h2>
      <LimitCards limit={limit} onChange={setLimit} />
      <NameBox name={name} onChange={setName} />
      <HoldButton disabled={!changed} onHold={async () => { setOrder(now.ranking); await onSave(now); return "Saved."; }}>Hold to save</HoldButton>
      <More show="What is real, what is estimated" hide="Hide this">
        <ul className="about">
          <li><b>Real:</b> the roads (<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a>), the air reading at Hebbal (OpenAQ, from the state pollution board), and injury crashes in police reports from 2016 to 2023. Weather for the forecast by <a href="https://open-meteo.com" target="_blank" rel="noopener">Open-Meteo.com</a>.</li>
          <li><b>Estimated:</b> travel times, which are not live traffic. And PM2.5, fumes and noise on each road, which come from the type of road and not from a sensor on it.</li>
          <li>Crash numbers compare roads. They are not your personal risk, and they never decide which route comes first.</li>
          <li>We keep your email address, your answers on this page and the road problems you report. We never keep your trips.</li>
          <li>A program reads traffic notices, but it can only propose. A closed road counts only after a person says yes, and every problem ends by itself.</li>
        </ul>
      </More>
      {email ? <div className="account"><p className="soft">Signed in as {email}</p><HoldButton onHold={() => signOut()}>Hold to sign out</HoldButton></div>
        : <p className="soft">Sign-in is off on this computer, so your answers stay in this browser tab only.</p>}
    </section>
  );
}
