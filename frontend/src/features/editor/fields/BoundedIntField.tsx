import { useState } from "react";

import { Field } from "../../../brand";
import { boundMessage } from "../rules";
import { requiredProps } from "./required";

export interface BoundedIntFieldProps {
  label: string;
  /** A whole number within `min`–`max`, or `null` when the field is empty. */
  value: number | null;
  onChange: (value: number | null) => void;
  min: number;
  max: number;
  /** The name in the contract's message («Швидкість має бути від 0 до 120»); the label by default. */
  bound?: string;
  error?: string;
  hint?: string;
  note?: string;
  required?: boolean;
  /** `false`: the value is never empty (a feature's level); a cleared field gives nothing and comes back on leaving. */
  nullable?: boolean;
}

const shown = (value: number | null): string => (value === null ? "" : String(value));

/**
 * An `int` the contract bounds (speed, darkvision, a level). What the contract would refuse is refused here, with
 * its words: the field keeps what was typed and says why, and the draft keeps the last good number.
 */
export function BoundedIntField({
  label,
  value,
  onChange,
  min,
  max,
  bound,
  error,
  required,
  nullable = true,
  ...rest
}: BoundedIntFieldProps) {
  const [raw, setRaw] = useState(shown(value));
  const [seen, setSeen] = useState(value);
  if (value !== seen) {
    // Changed from outside (a copy from the parent species, a restored draft): show the new number.
    setSeen(value);
    setRaw(shown(value));
  }
  const text = raw.trim();
  const number = Number(text);
  const refused =
    text === ""
      ? null
      : !Number.isInteger(number)
        ? "Має бути цілим числом"
        : number < min || number > max
          ? boundMessage(bound ?? label, min, max)
          : null;

  return (
    <Field
      type="number"
      inputMode="numeric"
      step={1}
      min={min}
      max={max}
      label={label}
      value={raw}
      error={refused ?? error}
      onChange={(event) => {
        const next = event.target.value;
        setRaw(next);
        const typed = next.trim();
        const parsed = Number(typed);
        if (typed === "") {
          if (nullable) {
            setSeen(null);
            onChange(null);
          }
        } else if (Number.isInteger(parsed) && parsed >= min && parsed <= max) {
          setSeen(parsed);
          onChange(parsed);
        }
      }}
      onBlur={() => {
        if (!nullable && raw.trim() === "") setRaw(shown(value));
      }}
      {...requiredProps(required)}
      {...rest}
    />
  );
}
