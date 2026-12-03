import type { Draft, FieldProblem } from "../../api/client";
import { TOO_LONG_CODE } from "./limits";

/** The value at a problem's path in the draft (`name_uk`, `data.classes.1`, `features.0.name`), or `undefined`. */
export function valueAt(draft: Draft, path: string): unknown {
  let at: unknown = draft;
  for (const key of path.split(".")) {
    if (at === null || typeof at !== "object") return undefined;
    at = (at as Record<string, unknown>)[key];
  }
  return at;
}

/**
 * The publish's problems that still hold for the draft as it is now. A length problem (`too_long`) holds only while
 * its value is as it was refused: once the author edits it, the field's live counter says how long it is (and the
 * field's own error, while it is still too long), so the two never disagree. Any other problem stays until the next
 * publish, as before.
 */
export function standing(problems: FieldProblem[], refused: Draft, now: Draft): FieldProblem[] {
  return problems.filter(
    (problem) => problem.code !== TOO_LONG_CODE || JSON.stringify(valueAt(refused, problem.path)) === JSON.stringify(valueAt(now, problem.path)),
  );
}
