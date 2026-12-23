// The routes as cards, in the person's own order. Only the chosen one shows more, so there is never much to read.
import type { Answer, Change, Route } from "./api";
import { QR, Share } from "./Share";
import { percent, TAGS } from "./text";
import { More } from "./ui/DecodeButton";
import { TAG_ICONS } from "./ui/icons";
import { bringIntoView } from "./ui/opening";

const ROWS: [keyof Change, string][] = [["time", "Time"], ["noise", "Time on noisy roads"], ["pm25", "PM2.5"], ["fumes", "Exhaust fumes"], ["crashes", "Recorded crashes"]];

type Props = { answer: Answer; chosen: number; onChoose: (route: number) => void; email: string | null; testInbox: string; onSend: (route: Route) => Promise<unknown> };

export function Routes({ answer, chosen, onChoose, email, testInbox, onSend }: Props) {
  return (
    <fieldset className="routes">
      <legend className="sr">Your routes, the recommended one first</legend>
      {answer.routes.map((r, i) => (
        <article key={r.tags.join()} className="route" data-on={i === chosen ? "" : undefined} style={{ "--n": i } as React.CSSProperties}>
          <label>
            <input className="sr" type="radio" name="route" checked={i === chosen} onChange={() => onChoose(i)} />
            <span className="tags">
              {i === 0 && <span className="tag best">Recommended</span>}
              {r.tags.map((t) => { const Icon = TAG_ICONS[t]; return <span key={t} className="tag"><Icon />{TAGS[t].name}</span>; })}
              {r.via && <small>via {r.via}</small>}
            </span>
            <span className="size"><span><b>{Math.round(r.minutes)}</b> min</span><span>{r.km} km</span></span>
          </label>
          {/* Closed cards stay on the page so that they can open smoothly. "inert" keeps the keyboard out of them */}
          <div className="open" inert={i !== chosen} onTransitionEnd={bringIntoView(i === chosen)}><div>
            <p>{r.reason ?? (i === 0 ? answer.summary : "The least time on the road.")}</p>
            <Share route={r} email={email} testInbox={testInbox} onSend={() => onSend(r)} />
            <div className="extras">
              <More show="Open on a phone" hide="Hide the code"><QR text={r.google} /><p className="soft">{r.expect}</p></More>
              {r.change && <More show="All the numbers" hide="Hide the numbers">
                <Numbers change={r.change} />
                {r.different === false && <p className="soft">It runs mostly along the fastest route, or right beside it.</p>}
              </More>}
            </div>
          </div></div>
        </article>
      ))}
    </fieldset>
  );
}

function Numbers({ change }: { change: Change }) {
  return (
    <table>
      <caption>Compared with the fastest route</caption>
      <tbody>{ROWS.map(([key, name]) => <tr key={key}><th scope="row">{name}</th><td>{percent(change[key])}</td></tr>)}</tbody>
    </table>
  );
}
