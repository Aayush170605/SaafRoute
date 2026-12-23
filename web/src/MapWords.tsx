// The words on the map: "Start" and "Drop" with the names of the places, and the name and minutes of every route, right on its line.
// So nobody has to guess what a line or a dot means.
import { type ReactNode, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { type LngLat, type LngLatLike, type Map, Marker } from "maplibre-gl";
import type { Route, Spot } from "./api";
import { type Box, flagSide, nameSpots, type Stand } from "./labels";
import { TAGS } from "./text";
import { TAG_ICONS } from "./ui/icons";

type Props = {
  map: Map; start: Spot | null; end: Spot | null; routes: Route[]; chosen: number; onChoose: (route: number) => void;
  free: () => Box; // the part of the map that nothing covers
};
type Ends<T> = { start: T; end: T };
const LONGEST = 200; // pixels for the name of a place, as in style.css
type Names = { of: Route[]; at: (LngLat | null)[] };

export function MapWords({ map, start, end, routes, chosen, onChoose, free }: Props) {
  const flags = useRef<Ends<HTMLDivElement | null>>({ start: null, end: null });
  const names = useRef<(HTMLDivElement | null)[]>([]);
  const now = useRef<Names>({ of: [], at: [] });
  const [stands, setStands] = useState<Ends<Stand | null>>({ start: null, end: null });
  const [spots, setSpots] = useState(now.current);

  // As soon as the map stands still, every word looks for a place where it covers nothing
  useEffect(() => {
    const look = () => {
      const lines = routes.map((r) => r.line.map((p) => map.project(p))), room = free(), taken: Box[] = [];
      const size = (e: HTMLElement | null | undefined) => ({ width: e?.offsetWidth ?? 0, height: e?.offsetHeight ?? 0 });
      const stand = (at: Spot | null, flag: HTMLElement | null) => {
        if (!at || !flag) return null;
        const name = flag.querySelector("span")!, now = size(flag), short = { ...now, width: now.width - name.offsetWidth };
        const found = flagSide(map.project([at.lon, at.lat]), { ...now, width: short.width + Math.min(name.scrollWidth, LONGEST) }, short, lines, room, taken);
        taken.push(found.box);
        return found;
      };
      setStands({ start: stand(start, flags.current.start), end: stand(end, flags.current.end) });
      const before = now.current.of === routes ? now.current.at.map((p) => p && map.project(p)) : [];
      now.current = { of: routes, at: nameSpots(lines, routes.map((_, i) => size(names.current[i])), chosen, room, taken, before).map((p) => p && map.unproject([p.x, p.y])) };
      setSpots(now.current);
    };
    if (!map.isMoving()) look();
    map.on("moveend", look);
    return () => { map.off("moveend", look); };
  }, [map, start, end, routes, chosen]); // free always looks at the page as it is now

  const flag = (which: "start" | "end", word: "Start" | "Drop", spot: Spot | null) => spot && (
    <OnMap map={map} at={[spot.lon, spot.lat]}>
      <div className="pin" data-end={which === "end" ? "" : undefined} data-side={stands[which]?.side ?? "top"} data-short={stands[which]?.short ? "" : undefined}>
        <div className="flag" ref={(e) => { flags.current[which] = e; }}><b>{word}</b><span>{spot.name}</span></div>
      </div>
    </OnMap>
  );
  return (
    <>
      {routes.map((r, i) => {
        const at = spots.of === routes ? spots.at[i] : null, tag = r.tags[0]!, Icon = TAG_ICONS[tag];
        return (
          <OnMap key={r.tags.join()} map={map} at={at ?? r.line[0]!}>
            {/* A tap chooses the route. Screen readers skip this, because the cards in the panel say the same */}
            <div className="name" aria-hidden="true" ref={(e) => { names.current[i] = e; }} data-shown={at ? "" : undefined} data-on={i === chosen ? "" : undefined} onClick={() => onChoose(i)}>
              <Icon /><b>{TAGS[tag].name}</b><span>{Math.round(r.minutes)} min</span>
            </div>
          </OnMap>
        );
      })}
      {flag("start", "Start", start)}
      {flag("end", "Drop", end)}
    </>
  );
}

// Puts something from React at a place on the map
export function OnMap({ map, at, children }: { map: Map; at: LngLatLike; children: ReactNode }) {
  const [marker] = useState(() => new Marker({ element: document.createElement("div") }));
  const key = String(at);
  useEffect(() => { marker.setLngLat(at).addTo(map); }, [marker, map, key]);
  useEffect(() => () => { marker.remove(); }, [marker]);
  return createPortal(children, marker.getElement());
}
