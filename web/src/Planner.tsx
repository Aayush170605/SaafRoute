// The planner: a map, and one panel on it that shows one thing at a time.
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import {
  type Answer, type BestTime, findRoutes, getBestTime, getIncidents, type Incident, type Position, type Profile, type Route, type Said, sendRoute, type Spot, type Wishes,
} from "./api";
import { inOurArea } from "./area";
import { Ask } from "./Ask";
import type { SignIn } from "./auth";
import { useFreshRoutes } from "./fresh";
import { Review } from "./Review";
import { Roads } from "./Roads";
import { RouteMap } from "./RouteMap";
import { Routes } from "./Routes";
import { airText, bestTimeText, greeting } from "./text";
import { DecodeButton } from "./ui/DecodeButton";
import { AskIcon, Logo, ReviewIcon, RoadsIcon, RouteIcon, YouIcon } from "./ui/icons";
import { SearchExpand } from "./ui/SearchExpand";
import { You } from "./You";

type View = "plan" | "ask" | "roads" | "you" | "review";
type End = "start" | "end";
const POINT_AT = { start: "Tap the map for your start", end: "Tap the map for your drop", problem: "Tap the road with the problem" };
type Pointing = { at: keyof typeof POINT_AT; missed?: boolean }; // missed: they tapped outside our area
const NONE: Route[] = []; // the same empty list every time, so the map doesn't redraw for nothing

type Props = { account: SignIn; profile: Profile; trouble: string; onSave: (p: Profile) => Promise<void> };

export function Planner({ account, profile, trouble, onSave }: Props) {
  const [view, setView] = useState<View>("plan");
  const [start, setStart] = useState<Spot | null>(null); // both are empty at first. Where to go is theirs to say
  const [end, setEnd] = useState<Spot | null>(null);
  const [open, setOpen] = useState<End | null>(null); // which search box is open
  const [pointing, setPointing] = useState<Pointing | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [chosen, setChosen] = useState(0);
  const [message, setMessage] = useState(trouble);
  const [bestTime, setBestTime] = useState<BestTime | null>(null);
  const [problems, setProblems] = useState<Incident[]>([]);
  const [reporting, setReporting] = useState(false);
  const [problemAt, setProblemAt] = useState<Position | null>(null);
  const [looking, setLooking] = useState<Incident | null>(null); // what the reviewer wants to see on the map
  const [said, setSaid] = useState<Said | null>(null); // the assistant's last answer
  const running = useRef<AbortController | null>(null);
  const panel = useRef<HTMLElement>(null);
  const person = account.person;

  const loadProblems = useCallback(() => void getIncidents().then(setProblems).catch(() => {}), []); // nice to have, so stay quiet
  useEffect(() => {
    getBestTime().then(setBestTime).catch(() => {});
    loadProblems();
    const timer = setInterval(loadProblems, 60_000); // problems end by themselves, so what we show must not get old
    return () => clearInterval(timer);
  }, [loadProblems]);

  async function find(from: Spot, to: Spot, wishes: Wishes) {
    running.current?.abort(); // only the newest search counts
    const mine = (running.current = new AbortController());
    setMessage("Finding your routes...");
    try {
      const got = await findRoutes(from, to, wishes, mine.signal);
      if (mine.signal.aborted) return;
      const far = Math.max(...got.metres_to_road);
      setAnswer(got); setChosen(0); setMessage(far > 300 ? `The nearest road we know is ${far} m from your point.` : "");
    } catch (problem) {
      if (mine.signal.aborted) return;
      setAnswer(null);
      setMessage((problem as Error).message);
    }
  }

  const lines = (a: Answer) => a.routes.map((r) => r.line.join()).join("|");
  useFreshRoutes(problems, start, end, answer, (got) => {
    setAnswer(got);
    if (lines(got) !== lines(answer!)) { setChosen(0); setMessage("A road was closed or opened, so these routes are new."); }
  });

  // They said where the trip starts or ends. When both are known, the routes come at once. Nobody drives from a place to itself,
  // so picking the other end's place turns the trip around. That is also the quick way to plan the way back.
  function place(which: End, spot: Spot, fromList: boolean) {
    const other = which === "start" ? end : start;
    const turn = other?.lat === spot.lat && other.lon === spot.lon;
    const from = which === "start" ? spot : turn ? end : start, to = which === "end" ? spot : turn ? start : end;
    setStart(from); setEnd(to); setPointing(null);
    setOpen(!fromList || (from && to) ? null : from ? "end" : "start"); // go on with the one that is missing
    if (from && to) void find(from, to, profile);
    else setMessage(from ? "Now choose your drop." : "Now choose your start.");
  }

  function tapMap(at: Position) {
    const what = pointing?.at ?? (view === "roads" && reporting ? "problem" : start ? (end ? null : "end") : "start");
    if (!what) return; // both places are known, so this was a tap by mistake
    if (!inOurArea(at)) { setPointing({ at: what, missed: true }); return; }
    if (what === "problem") { setProblemAt(at); setPointing(null); }
    else place(what, { ...at, name: "Map point" }, false);
  }

  function hear(got: Said) {
    setSaid(got);
    if (!got.trip) return;
    running.current?.abort();
    setStart(got.trip.start); setEnd(got.trip.end); setAnswer(got.trip.answer); setChosen(0); setMessage("");
  }

  async function save(p: Profile) {
    await onSave(p);
    if (start && end) void find(start, end, p);
  }

  const search = (which: End, mark: "Start" | "Drop", label: string, value: Spot | null) => (
    <SearchExpand mark={mark} label={label} value={value} open={open === which} onOpen={(on) => setOpen((now) => (on ? which : now === which ? null : now))}
      onPick={(spot) => place(which, spot, true)} onPoint={() => { setOpen(null); setPointing({ at: which }); }} />
  );

  const views: Record<View, { name: string; icon: () => ReactNode; show: () => ReactNode } | false> = {
    plan: { name: "Plan", icon: RouteIcon, show: () => (
      <section>
        <h1 className={answer ? "sr" : undefined}>{answer ? "Your routes" : greeting(profile.name, new Date())}</h1>
        <div className="ends">
          {search("start", "Start", "Where from?", start)}
          {search("end", "Drop", "Where to?", end)}
        </div>
        <p role="status">{message}</p>
        {answer && start && end && <Routes key={lines(answer)} answer={answer} chosen={chosen} onChoose={setChosen}
          email={person?.email ?? null} testInbox={account.testInbox} onSend={(route) => sendRoute(start, end, route, answer)} />}
        <div className="air">
          {answer && <p>{airText(answer.data, new Date())}{answer.data.old && <b> This is older data.</b>}</p>}
          {bestTime && <p>{bestTimeText(bestTime)}</p>}
        </div>
      </section>
    ) },
    ask: person !== null && { name: "Ask", icon: AskIcon, show: () => <Ask usual={profile} said={said} onSaid={hear} onShow={() => setView("plan")} onSave={(w) => save({ ...profile, ...w })} /> },
    roads: { name: "Roads", icon: RoadsIcon, show: () => (
      <Roads list={problems} signedIn={person !== null} reviewer={person?.reviewer ?? false} onEnded={loadProblems} reporting={reporting}
        onReporting={(on) => { setReporting(on); setProblemAt(null); }} at={problemAt} onPoint={() => setPointing({ at: "problem" })} onSent={() => { setProblemAt(null); loadProblems(); }} />
    ) },
    you: { name: "You", icon: YouIcon, show: () => <You profile={profile} email={person?.email ?? null} onSave={save} /> },
    review: person?.reviewer === true && { name: "Review", icon: ReviewIcon, show: () => <Review onDecided={loadProblems} onLook={setLooking} /> },
  };
  const now = views[view] || views.plan;

  return (
    <div className="planner" data-pointing={pointing ? "" : undefined}>
      <main className="panel" ref={panel}>
        <header><Logo /></header>
        <div className="view arrive" key={view}>{now && now.show()}</div>
        <nav aria-label="Parts of the app">
          {(Object.keys(views) as View[]).map((v) => { const it = views[v]; return it && <DecodeButton key={v} kind="plain" icon={<it.icon />} current={v === view} onClick={() => setView(v)}>{it.name}</DecodeButton>; })}
        </nav>
      </main>
      <RouteMap routes={answer?.routes ?? NONE} chosen={chosen} onChoose={(i) => { setChosen(i); setView("plan"); }} start={start} end={end}
        onTap={tapMap} pointing={pointing !== null} problems={problems} looking={looking} problemAt={problemAt} panel={panel} />
      {pointing && <div className="pointing arrive"><p role="status">{pointing.missed ? "Please tap inside the line" : POINT_AT[pointing.at]}</p><DecodeButton onClick={() => setPointing(null)}>Cancel</DecodeButton></div>}
    </div>
  );
}
