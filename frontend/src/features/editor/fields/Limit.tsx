import type { ReactNode } from "react";

import { formatCount, fullness, lengthOf } from "../limits";

/** The field's own error past its limit (the counter says how much to cut): it marks the field `aria-invalid`. */
export const TOO_LONG = "Задовго: скоротіть, щоб опублікувати.";

/** What a screen reader hears when the field gets near its limit or past it: said once per change of state, not on
 * every keystroke (the count itself is read with the field's description). */
const ANNOUNCED = { ok: "", near: "Поле майже заповнене.", over: "Поле задовге." } as const;

/** What the count says besides the numbers: the colour is never the only cue. */
const SAID = { ok: "", near: " — майже ліміт", over: "" } as const;

/**
 * How full a limited field is, always under it: «До 120 символів.» (or `what`, «Кожен пункт до 300 символів.») and
 * «45 / 120»; from 90 % in the warning colour and «— майже ліміт», past the limit in the error colour with how many to
 * cut («135 / 120 — скоротіть на 15»).
 */
export function Counter({ length, limit, what }: { length: number; limit: number; what?: string }) {
  const state = fullness(length, limit);
  const count = `${formatCount(length)} / ${formatCount(limit)}`;
  return (
    <span className="app-counter" data-state={state}>
      <span>{what ?? `До ${formatCount(limit)} символів.`}</span>
      <span className="app-counter-count">
        {state === "over" ? `${count} — скоротіть на ${formatCount(length - limit)}` : `${count}${SAID[state]}`}
      </span>
      <span className="vo-sr" aria-live="polite">
        {ANNOUNCED[state]}
      </span>
    </span>
  );
}

/**
 * The `hint` and `error` of a brand `Field` whose value has a limit: the counter goes under the hint (so the field is
 * described by it), and past the limit the field has an error (the server's, else `TOO_LONG`), so it is
 * `aria-invalid`. Without a limit, both as given. `count` measures the value as the server does (code points; an own
 * language's text without the spaces at its ends, `trimmedLength`).
 */
export function limited(
  value: string,
  limit: number | undefined,
  hint?: ReactNode,
  error?: string,
  count: (text: string) => number = lengthOf,
): { hint?: ReactNode; error?: string } {
  if (limit === undefined) return { hint, error };
  const length = count(value);
  return {
    hint: (
      <>
        {hint ? <span className="app-counter-hint">{hint}</span> : null}
        <Counter length={length} limit={limit} />
      </>
    ),
    error: error ?? (length > limit ? TOO_LONG : undefined),
  };
}
