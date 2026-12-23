// When a road is closed or opened while routes are on the screen, those routes may be wrong now. The routing service hears about it
// a few seconds after us, so ask again until the answer was made with newer road costs.
import { useEffect, useRef, useState } from "react";
import { type Answer, findRoutes, type Incident, type Position } from "./api";

const EVERY = 3000, TRIES = 6; // milliseconds, and then we give up. The next search is right anyway

export function useFreshRoutes(problems: Incident[], start: Position | null, end: Position | null, answer: Answer | null, onNew: (answer: Answer) => void) {
  const roads = problems.map((p) => p.id + p.severity).sort().join();
  const before = useRef(roads);
  const [old, setOld] = useState<number | null>(null); // answers made with this version of the road costs are too old
  useEffect(() => {
    if (before.current === roads) return;
    before.current = roads;
    setOld(answer?.data.costs_version ?? null);
  }, [roads]);

  useEffect(() => {
    if (!answer || !start || !end || answer.data.costs_version !== old) return;
    const stop = new AbortController();
    let tries = 0;
    const timer = setInterval(() => {
      if (++tries >= TRIES) clearInterval(timer);
      findRoutes(start, end, answer.priorities, stop.signal).then((got) => {
        if (!stop.signal.aborted && got.data.costs_version !== old) onNew(got);
      }).catch(() => {}); // nobody asked for this, so stay quiet
    }, EVERY);
    return () => { clearInterval(timer); stop.abort(); };
  }, [old, answer]); // a new search brings a new answer, which stops the asking for the old one
}
