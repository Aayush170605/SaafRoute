// Small line drawings, so we need no icon library. They are decoration: the words beside them say the same.
import type { ReactNode } from "react";
import type { Tag } from "../api";

const icon = (lines: ReactNode) => function Icon() {
  return <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">{lines}</svg>;
};

export const SearchIcon = icon(<><circle cx="10.5" cy="10.5" r="6.5" /><path d="m15.5 15.5 5 5" /></>);
export const PointIcon = icon(<><path d="M12 21s7-6.1 7-11.5a7 7 0 0 0-14 0C5 14.9 12 21 12 21z" /><circle cx="12" cy="9.5" r="2.3" /></>);
export const RouteIcon = icon(<><circle cx="6" cy="18.5" r="2.5" /><circle cx="18" cy="5.5" r="2.5" /><path d="M8.5 18.5H15a3.5 3.5 0 0 0 0-7H9a3.5 3.5 0 0 1 0-6h6.5" /></>);
export const AskIcon = icon(<path d="M4 5.5h16v11h-8.5L7 20.5v-4H4z" />);
export const RoadsIcon = icon(<><path d="M12 4 21 20H3z" /><path d="M12 10v4.5M12 17.2v.1" /></>);
export const YouIcon = icon(<><circle cx="12" cy="8.5" r="4" /><path d="M4.5 20.5c1-4 4-5.5 7.5-5.5s6.5 1.5 7.5 5.5" /></>);
export const ReviewIcon = icon(<><path d="M12 3.5 19.5 6v6c0 4.5-3 7.5-7.5 9-4.5-1.5-7.5-4.5-7.5-9V6z" /><path d="m8.7 12 2.4 2.4 4.3-4.6" /></>);
export const CheckIcon = icon(<path d="m5 12.5 4.5 4.5L19 7.5" />);

export const TAG_ICONS: Record<Tag, () => ReactNode> = {
  fastest: icon(<path d="M13 3 5 14h6l-1 7 8-11h-6z" />),
  shortest: icon(<><circle cx="5" cy="19" r="2" /><circle cx="19" cy="5" r="2" /><path d="M6.5 17.5 17.5 6.5" /></>),
  quietest: icon(<><path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z" /><path d="m16 9.5 5 5M21 9.5l-5 5" /></>),
  cleanest: icon(<path d="M5 19C4 10 10 5 20 5c0 10-5 15-14 13M5 19c2.5-5 5.5-7.5 9-9" />),
};

export function Logo() {
  return (
    <span className="logo">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 19.5h7a3.75 3.75 0 0 0 0-7.5 3.75 3.75 0 0 1 0-7.5h7" /></svg>SaafRoute
    </span>
  );
}
