import { type FormEvent, useEffect, useRef, useState } from "react";
import { type Answer, type Change, findRoutes, getPlaces, type Place, type Position, type Traffic } from "./api";
import { colorOf } from "./colors";
import { RouteMap } from "./RouteMap";
import { airText, findPlace, percent, placeText } from "./text";

type End = { text: string; at: Position | null };
const TRAFFIC: [Traffic, string][] = [["", "For now"], ["quiet", "Quiet"], ["usual", "Usual"], ["jammed", "Jammed"]];
const ROWS: [keyof Change, string][] = [["time", "Time"], ["fumes", "Exhaust fumes"], ["pm25", "PM2.5"], ["crashes", "Recorded crashes"], ["noise", "Time on noisy roads"]];
const onMap = (at: Position): End => ({ text: `Point on map ${at.lat.toFixed(4)}, ${at.lon.toFixed(4)}`, at });

export function App() {
  const [places, setPlaces] = useState<Place[]>([]);
  const [start, setStart] = useState<End>({ text: "", at: null });
  const [end, setEnd] = useState<End>({ text: "", at: null });
  const [traffic, setTraffic] = useState<Traffic>("");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [chosen, setChosen] = useState(0);
  const [message, setMessage] = useState("");
  const nextClick = useRef<"start" | "end">("start");
  const running = useRef<AbortController | null>(null);

  // Typed text wins. A point from the map keeps its own position.
  const locate = (e: End): End => {
    const p = findPlace(places, e.text);
    return p ? { text: e.text, at: { lat: p.lat, lon: p.lon } } : e.text.startsWith("Point on map") ? e : { ...e, at: null };
  };

  async function find(a: End, b: End, t: Traffic) {
    setStart(a); setEnd(b);
    if (!a.at || !b.at) { setMessage("Pick a place from the list, or click the map."); return; }
    running.current?.abort(); // only the newest search counts
    const mine = (running.current = new AbortController());
    setMessage("Finding routes...");
    try {
      const got = await findRoutes(a.at, b.at, t, mine.signal);
      if (mine.signal.aborted) return;
      setAnswer(got); setChosen(got.suggested);
      const far = Math.max(...got.metres_to_road);
      setMessage([
        got.routes.length === 1 ? "No other route here is clearly better on anything." : "",
        got.routes.length > 1 && !got.suggested ? "Nothing beats the fastest route overall. Choose another only if one thing matters most to you." : "",
        far > 300 ? `The nearest road we know is ${far} m from your point.` : "",
      ].filter(Boolean).join(" "));
    } catch (problem) {
      if (mine.signal.aborted) return;
      setAnswer(null);
      setMessage(problem instanceof TypeError ? "Can't reach SaafRoute. Is it still running?" : (problem as Error).message);
    }
  }

  useEffect(() => {
    let gone = false;
    getPlaces().then((list) => {
      if (gone) return;
      setPlaces(list);
      const [a, b] = ["Yelahanka (area)", "Manyata Tech Park (business area)"].map((t) => findPlace(list, t));
      if (a && b) void find({ text: placeText(a), at: a }, { text: placeText(b), at: b }, ""); // a sample trip
    }).catch(() => { if (!gone) setMessage("Place search isn't available. Click the map instead."); });
    return () => { gone = true; };
  }, []);

  function pick(at: Position) {
    if (nextClick.current === "start") {
      nextClick.current = "end";
      setStart(onMap(at)); setMessage("Now click where the trip ends.");
    } else {
      nextClick.current = "start";
      void find(locate(start), onMap(at), traffic);
    }
  }

  const submit = (e: FormEvent) => { e.preventDefault(); void find(locate(start), locate(end), traffic); };
  const routes = answer?.routes ?? NONE;
  const route = routes[chosen];

  return (
    <>
      <main>
        <h1>SaafRoute</h1>
        <p className="muted">Different ways to drive, Hebbal to Yelahanka.</p>
        {answer && <p className="air" role="status">{airText(answer.data, new Date())}{answer.data.old && <strong> This is older data.</strong>}</p>}

        <form onSubmit={submit}>
          <label>From<input list="places" autoComplete="off" required value={start.text} onChange={(e) => setStart({ text: e.target.value, at: null })} /></label>
          <label>To<input list="places" autoComplete="off" required value={end.text} onChange={(e) => setEnd({ text: e.target.value, at: null })} /></label>
          <datalist id="places">{places.map((p) => <option key={placeText(p)} value={placeText(p)} />)}</datalist>
          <button type="button" className="plain" onClick={() => void find(locate(end), locate(start), traffic)}>Swap start and end</button>
          <fieldset>
            <legend>Traffic</legend>
            {TRAFFIC.map(([value, name]) => (
              <label key={value}><input type="radio" name="traffic" checked={traffic === value}
                onChange={() => { setTraffic(value); if (answer) void find(locate(start), locate(end), value); }} /> {name}</label>
            ))}
          </fieldset>
          <button className="go">Find routes</button>
        </form>
        <p className="muted">Or click the map: first the start, then the end.</p>
        <p role="status" className="message">{message}</p>

        {routes.map((r, i) => (
          <button key={r.label} type="button" className="route" aria-pressed={i === chosen} onClick={() => setChosen(i)}>
            <span className="top">
              <span><i className="dot" style={{ background: colorOf(i, chosen) }} />{r.label}{i > 0 && i === answer?.suggested && <em>Suggested</em>}</span>
              <span className="size">{Math.round(r.minutes)} min, {r.km} km</span>
            </span>
            {r.reason && <span className="why">{r.reason}</span>}
            {r.different === false && <span className="why muted">Runs mostly along or right beside the fastest route.</span>}
          </button>
        ))}

        {routes.length > 1 && (
          <div className="scroll"><table>
            <caption>Compared with the fastest route</caption>
            <thead><tr><td />{routes.slice(1).map((r) => <th key={r.label} scope="col">{r.label}</th>)}</tr></thead>
            <tbody>{ROWS.map(([key, name]) => (
              <tr key={key}><th scope="row">{name}</th>{routes.slice(1).map((r) => <td key={r.label}>{r.change ? percent(r.change[key]) : ""}</td>)}</tr>
            ))}</tbody>
          </table></div>
        )}

        {route && (
          <p className="links">
            <a href={route.google} target="_blank" rel="noopener">Open "{route.label}" in Google Maps</a>
            <span className="muted">For live guidance, open the link on your phone. Google may choose other roads between the stops we send.</span>
          </p>
        )}

        <details>
          <summary>What is real and what is estimated</summary>
          <ul>
            <li><b>Real:</b> roads (OpenStreetMap), the Hebbal air reading (OpenAQ, from the state pollution board) and injury crashes in police reports, 2016 to 2023.</li>
            <li><b>Estimated:</b> travel times, which are not live traffic, and PM2.5, fumes and noise on each road, which come from its type and not from a sensor on it.</li>
            <li>Crash numbers compare roads. They are not your personal risk.</li>
          </ul>
        </details>
      </main>
      <RouteMap routes={routes} chosen={chosen} start={start.at} end={end.at} onPick={pick} />
    </>
  );
}

const NONE: Answer["routes"] = []; // the same empty list every time, so the map doesn't redraw for nothing
