import { useId } from "react";

import { limited, requiredProps } from "./fields";

export interface RefOption {
  /** What is saved: a book key (`fighter`) or the compendium id of the author's own entry (`homebrew/class/hb-…`). */
  value: string;
  label: string;
}

export interface RefFieldProps {
  label: string;
  value: string | null;
  onChange: (value: string | null) => void;
  options: RefOption[];
  /** What the chosen value is, said under the field («Книжковий клас «Воїн».»); `null` says nothing. */
  describe: (value: string) => string | null;
  hint?: string;
  error?: string;
  required?: boolean;
  /** How long the value may be to publish (`limits.ts`): a counter under the field. */
  limit?: number;
}

/**
 * A reference to another entry: free text (a book key, in lowercase as dnd-sheet keys them) with a list to pick
 * from (`<datalist>`: the input is a combobox). What the value names is said under the field.
 */
export function RefField({ label, value, onChange, options, describe, required, limit, ...given }: RefFieldProps) {
  const id = useId();
  const said = value ? describe(value) : null;
  const { hint, error } = limited(value ?? "", limit, given.hint, given.error);
  const notes = [error ? `${id}-err` : null, said ? `${id}-said` : null, hint ? `${id}-hint` : null].filter(Boolean);
  return (
    <div className={["vo-field", requiredProps(required).className].filter(Boolean).join(" ")}>
      <label className="vo-label" htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        className="vo-input"
        list={`${id}-list`}
        autoComplete="off"
        value={value ?? ""}
        aria-required={required || undefined}
        aria-invalid={error ? "true" : undefined}
        aria-describedby={notes.join(" ") || undefined}
        onChange={(event) => {
          const next = event.target.value.toLowerCase();
          onChange(next.trim() === "" ? null : next);
        }}
      />
      <datalist id={`${id}-list`}>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </datalist>
      {error ? (
        <p className="vo-error" id={`${id}-err`}>
          {error}
        </p>
      ) : null}
      {said ? (
        <p className="vo-hint" id={`${id}-said`}>
          {said}
        </p>
      ) : null}
      {hint ? (
        <p className="vo-hint" id={`${id}-hint`}>
          {hint}
        </p>
      ) : null}
    </div>
  );
}
