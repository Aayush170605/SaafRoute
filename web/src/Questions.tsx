// What we ask a person about themselves. The wizard asks it step by step, and the page "You" shows it again.
import type { Tag } from "./api";
import { ALL_TAGS, TAGS, tap } from "./text";
import { TAG_ICONS } from "./ui/icons";

export function NameBox({ name, onChange }: { name: string; onChange: (name: string) => void }) {
  return (
    <label className="field">Your first name
      <input value={name} maxLength={40} autoComplete="given-name" onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

// Four cards. They get a number in the order in which they are tapped.
export function OrderCards({ order, onChange }: { order: Tag[]; onChange: (order: Tag[]) => void }) {
  return (
    <fieldset className="cards">
      <legend className="sr">What matters to you, the most important first</legend>
      {ALL_TAGS.map((tag) => {
        const place = order.indexOf(tag) + 1, Icon = TAG_ICONS[tag];
        return (
          <label key={tag} className="card" data-on={place || undefined}>
            <input className="sr" type="checkbox" checked={place > 0} onChange={() => onChange(tap(order, tag))} />
            <Icon />
            <span><b>{TAGS[tag].name}</b><small>{TAGS[tag].means}</small></span>
            <span className="place">{place > 0 && <><span className="sr">number </span><span key={place} className="pop">{place}</span></>}</span>
          </label>
        );
      })}
    </fieldset>
  );
}

const LIMITS = [0.1, 0.2, 0.3];

export function LimitCards({ limit, onChange }: { limit: number; onChange: (limit: number) => void }) {
  const choices = [...new Set(limit ? [...LIMITS, limit] : LIMITS)].sort((a, b) => a - b); // the assistant can save another one
  return (
    <fieldset className="cards">
      <legend className="sr">The most extra time</legend>
      {choices.map((l) => (
        <label key={l} className="card" data-on={l === limit ? 1 : undefined}>
          <input className="sr" type="radio" name="limit" checked={l === limit} onChange={() => onChange(l)} />
          <span><b>{Math.round(l * 100)}% longer</b><small>A 30 min drive may take {Math.round(30 * (1 + l))} min</small></span>
        </label>
      ))}
    </fieldset>
  );
}
