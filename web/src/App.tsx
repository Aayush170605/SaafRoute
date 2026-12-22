import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  type Answer, type BestTime, type Change, findRoutes, getBestTime, getIncidents, type Incident, type Position, sendRoute, type Traffic,
} from "./api";
import { onSignInChange, type SignIn, signIn, signOut, startSignIn } from "./auth";
import { colorOf } from "./colors";
import { type End, locate, PlaceInput } from "./PlaceInput";
import { PriorityList } from "./PriorityList";
import { ProblemList, ReportForm, Review } from "./Problems";
import { RouteMap } from "./RouteMap";
import { Share } from "./Share";
import { airText, bestTimeText, percent } from "./text";

const TRAFFIC: [Traffic, string][] = [["", "For now"], ["quiet", "Quiet"], ["usual", "Usual"], ["jammed", "Jammed"]];
const ROWS: [keyof Change, string][] = [["time", "Time"], ["fumes", "Exhaust fumes"], ["pm25", "PM2.5"], ["crashes", "Recorded crashes"], ["noise", "Time on noisy roads"]];
const SAMPLE: [End, End] = [{ text: "Yelahanka (area)", at: { lat: 13.1007, lon: 77.5963 } }, { text: "Manyata Tech Park (business area)", at: { lat: 13.0484, lon: 77.6207 } }];
const NONE: Answer["routes"] = []; // the same empty list every time, so the map doesn't redraw for nothing
const onMap = (at: Position): End => ({ text: `Point on map ${at.lat.toFixed(4)}, ${at.lon.toFixed(4)}`, at });

// The trip survives going to the sign-in page and back. It stays in this tab only.
const lastTrip = (): [End, End] => {
  try { return JSON.parse(sessionStorage.getItem("trip")!) ?? SAMPLE; } catch { return SAMPLE; }
};

export function App() {
  const [[start, end], setTrip] = useState(lastTrip);
  const [traffic, setTraffic] = useState<Traffic>("");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [asked, setAsked] = useState<[Position, Position] | null>(null); // the trip that `answer` belongs to
  const [chosen, setChosen] = useState(0);
  const [message, setMessage] = useState("");
  const [account, setAccount] = useState<SignIn>({ possible: false, person: null, testInbox: "" });
  const [bestTime, setBestTime] = useState<BestTime | null>(null);
  const [problems, setProblems] = useState<Incident[]>([]);
  const [reporting, setReporting] = useState(false);
  const [problemAt, setProblemAt] = useState<Position | null>(null);
  const nextClick = useRef<"start" | "end">("start");
  const running = useRef<AbortController | null>(null);

  const find = useCallback(async (from: End, to: End, t: Traffic) => {
    running.current?.abort(); // only the newest search counts
    const mine = (running.current = new AbortController());
    setMessage("Finding routes...");
    try {
      const [a, b] = await Promise.all([locate(from), locate(to)]);
      if (mine.signal.aborted) return;
      setTrip([a, b]);
      if (!a.at || !b.at) { setMessage(`We don't know "${a.at ? b.text : a.text}". Try another name, or click the map.`); return; }
      const got = await findRoutes(a.at, b.at, t, mine.signal);
      if (mine.signal.aborted) return;
      sessionStorage.setItem("trip", JSON.stringify([a, b]));
      setAnswer(got); setAsked([a.at, b.at]); setChosen(got.recommended);
      const far = Math.max(...got.metres_to_road);
      setMessage([far > 300 ? `The nearest road we know is ${far} m from your point.` : "",
        got.priorities.source === "unavailable" ? "Your priorities couldn't be loaded, so these are the usual ones." : ""].filter(Boolean).join(" "));
    } catch (problem) {
      if (mine.signal.aborted) return;
      setAnswer(null);
      setMessage(problem instanceof TypeError ? "Can't reach SaafRoute. Is it still running?" : (problem as Error).message);
    }
  }, []);

  const loadProblems = useCallback(() => void getIncidents().then(setProblems).catch(() => {}), []); // nice to have, so stay quiet

  useEffect(() => {
    onSignInChange(setAccount);
    void startSignIn().then((s) => { setAccount(s); void find(...lastTrip(), ""); });
    getBestTime().then(setBestTime).catch(() => {});
    loadProblems();
  }, [find, loadProblems]);

  function pick(at: Position) {
    if (reporting) { setProblemAt(at); return; }
    if (nextClick.current === "start") {
      nextClick.current = "end";
      setTrip([onMap(at), end]); setMessage("Now click where the trip ends.");
    } else {
      nextClick.current = "start";
      void find(start, onMap(at), traffic);
    }
  }

  const person = account.person;
  const submit = (e: FormEvent) => { e.preventDefault(); void find(start, end, traffic); };
  const routes = answer?.routes ?? NONE;
  const route = routes[chosen];

  return (
    <>
      <main>
        <header>
          <h1>SaafRoute</h1>
          {person ? <span className="who">{person.email} <button type="button" className="plain" onClick={() => void signOut()}>Sign out</button></span>
            : account.possible && <button type="button" className="second" onClick={() => void signIn()}>Sign in or sign up</button>}
        </header>
        <p className="muted">Different ways to drive, Hebbal to Yelahanka.</p>
        {answer && <p className="air" role="status">{airText(answer.data, new Date())}{answer.data.old && <strong> This is older data.</strong>}</p>}

        <form onSubmit={submit}>
          <PlaceInput label="From" value={start} onChange={(e) => setTrip([e, end])} />
          <PlaceInput label="To" value={end} onChange={(e) => setTrip([start, e])} />
          <button type="button" className="plain" onClick={() => void find(end, start, traffic)}>Swap start and end</button>
          <fieldset>
            <legend>Traffic</legend>
            {TRAFFIC.map(([value, name]) => (
              <label key={value}><input type="radio" name="traffic" checked={traffic === value}
                onChange={() => { setTraffic(value); if (answer) void find(start, end, value); }} /> {name}</label>
            ))}
          </fieldset>
          <button className="go">Find routes</button>
        </form>
        <p className="muted">Or click the map: first the start, then the end.</p>

        {person ? <PriorityList key={person.email} onSaved={() => void find(start, end, traffic)} />
          : <p className="muted">{account.possible ? "Sign in to say what matters most to you. Until then, a short time comes first." : "Sign-in is off, so a short time comes first."}</p>}

        <p role="status" className="message">{message}</p>
        {answer && <p className="summary"><b>{answer.clear ? `Recommended: ${routes[answer.recommended]!.label}.` : "No clear winner."}</b> {answer.summary}</p>}

        {routes.map((r, i) => (
          <button key={r.label} type="button" className="route" aria-pressed={i === chosen} onClick={() => setChosen(i)}>
            <span className="top">
              <span><i className="dot" style={{ background: colorOf(i, chosen) }} />{r.label}{answer!.clear && i === answer!.recommended && <em>Recommended</em>}</span>
              <span className="size">{Math.round(r.minutes)} min, {r.km} km</span>
            </span>
            {r.reason && <span className="why">{r.reason}</span>}
            {r.different === false && <span className="why muted">Runs mostly along or right beside the fastest route.</span>}
          </button>
        ))}

        {route && answer && asked && <Share key={route.google} route={route} email={person?.email ?? null} testInbox={account.testInbox} onSend={() => sendRoute(...asked, route, answer.traffic)} />}

        {routes.length > 1 && (
          <div className="scroll"><table>
            <caption>Compared with the fastest route</caption>
            <thead><tr><td />{routes.slice(1).map((r) => <th key={r.label} scope="col">{r.label}</th>)}</tr></thead>
            <tbody>{ROWS.map(([key, name]) => (
              <tr key={key}><th scope="row">{name}</th>{routes.slice(1).map((r) => <td key={r.label}>{r.change ? percent(r.change[key]) : ""}</td>)}</tr>
            ))}</tbody>
          </table></div>
        )}

        {bestTime && <section><h2>Best time to leave</h2><p>{bestTimeText(bestTime)}</p><p className="muted">{bestTime.based_on}</p></section>}

        <ProblemList list={problems} />
        {person && (reporting
          ? <ReportForm at={problemAt} tripStart={start.at} onPlace={setProblemAt} onClose={() => { setReporting(false); setProblemAt(null); }} />
          : <p><button type="button" className="second" onClick={() => setReporting(true)}>Report a problem</button></p>)}
        {person?.reviewer && <Review onDecided={loadProblems} />}

        <details>
          <summary>What is real and what is estimated</summary>
          <ul>
            <li><b>Real:</b> roads (OpenStreetMap), the Hebbal air reading (OpenAQ, from the state pollution board) and injury crashes in police reports, 2016 to 2023.</li>
            <li><b>Estimated:</b> travel times, which are not live traffic, and PM2.5, fumes and noise on each road, which come from its type and not from a sensor on it.</li>
            <li>Crash numbers compare roads. They are not your personal risk.</li>
            <li>With an account we keep your email address, your priorities and the problems you report. We don't keep your trips.</li>
          </ul>
        </details>
      </main>
      <RouteMap routes={routes} chosen={chosen} start={start.at} end={end.at} problems={problems} problemAt={problemAt} onPick={pick} />
    </>
  );
}
