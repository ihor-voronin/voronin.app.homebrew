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

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** Whether a list on the way to `path` has lost or gained items and what is now at the path's place in it is not
 * what was there: the problem was about an item that has moved or gone (a starting-equipment group taken out). */
function moved(path: string, refused: Draft, now: Draft): boolean {
  const keys = path.split(".");
  return keys.some((key, depth) => {
    if (depth === 0) return false;
    const container = keys.slice(0, depth).join(".");
    const before = valueAt(refused, container);
    const after = valueAt(now, container);
    if (!Array.isArray(before) || !Array.isArray(after) || before.length === after.length) return false;
    return !same(before[Number(key)], after[Number(key)]);
  });
}

/**
 * The publish's problems that still hold for the draft as it is now.
 * - A length problem (`too_long`) holds only while its value is as it was refused: once the author edits it, the
 *   field's live counter says how long it is (and the field's own error, while it is still too long), so the two
 *   never disagree.
 * - A problem of any kind goes once a list on its way has lost or gained items and its place there now holds
 *   something else (its item moved or went): it would name the wrong one.
 * - Any other problem stays until the next publish, as before.
 */
export function standing(problems: FieldProblem[], refused: Draft, now: Draft): FieldProblem[] {
  return problems.filter((problem) => {
    if (moved(problem.path, refused, now)) return false;
    return problem.code !== TOO_LONG_CODE || same(valueAt(refused, problem.path), valueAt(now, problem.path));
  });
}
