import { useId, useState } from "react";

import { formatCount, itemTooLong, lengthOf, MAX_SHORT } from "../limits";
import { Counter, TOO_LONG } from "./Limit";

export interface LowerFieldProps {
  label: string;
  /** `lower` of the contract: lowercase words, sorted, without repeats; an empty list is `null`. */
  value: string[] | null;
  onChange: (value: string[] | null) => void;
  error?: string;
  hint?: string;
  /** A fixed set: the field is a row of toggles (the label is for the person, the value is what is saved). */
  options?: { value: string; label: string }[];
  /** Words that are offered while typing a free one. */
  suggestions?: string[];
  /** How long each typed word may be to publish (`limits.ts`, the one-line limit by default): the hint says it, the
   * word being typed has a counter, an item past it is marked. A list of fixed `options` has none. */
  limit?: number;
}

/** What the contract wants of a `lower` list: trimmed, lowercase, no repeats, in alphabetical order, `null` if empty. */
export function normalizeLower(words: string[]): string[] | null {
  const list = [...new Set(words.map((word) => word.trim().toLowerCase()).filter(Boolean))].sort();
  return list.length > 0 ? list : null;
}

export function LowerField({ label, value, onChange, error, hint, options, suggestions, limit = MAX_SHORT }: LowerFieldProps) {
  const id = useId();
  const [draft, setDraft] = useState("");
  const words = value ?? [];

  function add(raw: string) {
    const parts = raw.split(",");
    onChange(normalizeLower([...words, ...parts]));
    setDraft("");
  }
  function remove(word: string) {
    onChange(normalizeLower(words.filter((item) => item !== word)));
  }
  const message = error ? (
    <p className="vo-error" id={`${id}-err`}>
      {error}
    </p>
  ) : null;
  const note = hint ? (
    <p className="vo-hint" id={`${id}-hint`}>
      {hint}
    </p>
  ) : null;

  if (options) {
    return (
      <fieldset className="vo-fieldset vo-field">
        <legend className="vo-label">{label}</legend>
        <div className="vo-cluster">
          {options.map((option) => {
            const on = words.includes(option.value);
            return (
              <button
                key={option.value}
                type="button"
                className="vo-chip"
                aria-pressed={on}
                onClick={() => onChange(normalizeLower(on ? words.filter((w) => w !== option.value) : [...words, option.value]))}
              >
                {option.label}
              </button>
            );
          })}
        </div>
        {message}
        {note}
      </fieldset>
    );
  }

  // The server's problems first (named by item), else what is past the limit now: the word being typed, an item.
  const over = words.flatMap((word, index) => (lengthOf(word) > limit ? [itemTooLong(index, word, limit)] : []));
  const own = lengthOf(draft) > limit ? TOO_LONG : over.length > 0 ? over.join(" ") : undefined;
  const shown = error ?? own;
  const described = `${shown ? `${id}-err ` : ""}${id}-hint`;
  return (
    <div className="vo-field">
      <label className="vo-label" htmlFor={id}>
        {label}
      </label>
      {words.length > 0 ? (
        <ul className="vo-tags" aria-label={label}>
          {words.map((word) => (
            <li key={word} className={lengthOf(word) > limit ? "vo-tag app-chip-tag app-chip-over" : "vo-tag app-chip-tag"}>
              {word}
              {lengthOf(word) > limit ? <span className="app-chip-note">задовге</span> : null}
              <button type="button" className="app-chip-remove" aria-label={`Прибрати ${word}`} onClick={() => remove(word)}>
                ×
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <input
        id={id}
        className="vo-input"
        value={draft}
        list={suggestions ? `${id}-list` : undefined}
        aria-describedby={described}
        aria-invalid={shown ? "true" : undefined}
        placeholder="Слово й Enter"
        onChange={(event) => {
          const next = event.target.value;
          if (next.includes(",")) add(next);
          else setDraft(next);
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter") {
            event.preventDefault();
            if (draft.trim()) add(draft);
          }
        }}
        onBlur={() => {
          if (draft.trim()) add(draft);
        }}
      />
      {suggestions ? (
        <datalist id={`${id}-list`}>
          {suggestions.map((word) => (
            <option key={word} value={word} />
          ))}
        </datalist>
      ) : null}
      {shown ? (
        <p className="vo-error" id={`${id}-err`}>
          {shown}
        </p>
      ) : null}
      <p className="vo-hint" id={`${id}-hint`}>
        {hint ? <span className="app-counter-hint">{hint}</span> : null}
        <Counter length={lengthOf(draft)} limit={limit} what={`Кожен пункт до ${formatCount(limit)} символів.`} />
      </p>
    </div>
  );
}
