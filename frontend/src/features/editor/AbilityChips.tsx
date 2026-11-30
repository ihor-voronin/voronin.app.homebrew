import { useId } from "react";

import { ABILITY_OPTIONS, type Ability, RULES } from "./rules";

export interface AbilityChipsProps {
  label: string;
  /** Short keys of the contract (`con`, `wis`). */
  value: string[];
  onChange: (value: Ability[]) => void;
  /** At most this many: the others are disabled once they are chosen. */
  max?: number;
  required?: boolean;
  hint?: string;
  error?: string;
}

/** A set of abilities as toggles, kept in the contract's order (`str` … `cha`), as dnd-sheet writes them. */
export function AbilityChips({ label, value, onChange, max, required, hint, error }: AbilityChipsProps) {
  const id = useId();
  const full = max !== undefined && value.length >= max;
  const toggle = (ability: Ability) => {
    const next = value.includes(ability) ? value.filter((a) => a !== ability) : [...value, ability];
    onChange(RULES.abilities.filter((a) => next.includes(a)));
  };
  return (
    <fieldset
      className={required ? "vo-fieldset vo-field app-required" : "vo-fieldset vo-field"}
      aria-describedby={[error ? `${id}-err` : null, hint ? `${id}-hint` : null].filter(Boolean).join(" ") || undefined}
    >
      <legend className="vo-label">{label}</legend>
      <div className="vo-cluster">
        {ABILITY_OPTIONS.map((option) => {
          const on = value.includes(option.value);
          return (
            <button
              key={option.value}
              type="button"
              className="vo-chip"
              aria-pressed={on}
              disabled={!on && full}
              onClick={() => toggle(option.value)}
            >
              {option.label}
            </button>
          );
        })}
      </div>
      {error ? (
        <p className="vo-error" id={`${id}-err`}>
          {error}
        </p>
      ) : null}
      {hint ? (
        <p className="vo-hint" id={`${id}-hint`}>
          {hint}
        </p>
      ) : null}
    </fieldset>
  );
}
