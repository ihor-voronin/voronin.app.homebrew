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

/**
 * Whether a list on the way to `path` has lost or gained items and the path's item is no longer at its place:
 * - an item before it changed (one was taken out, put in or edited before it): moved;
 * - it is past the list's end now: gone;
 * - it is still there, unchanged: it kept its place (the list grew or shrank after it);
 * - something else is there now: if that is a later item that slid in (it was among the items after it), or the item
 *   itself now sits further on (something was put in before it), it moved or went; else it was edited in place.
 * Identical copies of an item are taken for one another: their problems are the same.
 */
function moved(path: string, refused: Draft, now: Draft): boolean {
  const keys = path.split(".");
  return keys.some((key, depth) => {
    if (depth === 0) return false;
    const container = keys.slice(0, depth).join(".");
    const before = valueAt(refused, container);
    const after = valueAt(now, container);
    if (!Array.isArray(before) || !Array.isArray(after) || before.length === after.length) return false;
    const at = Number(key);
    if (at >= after.length || !same(before.slice(0, at), after.slice(0, at))) return true;
    if (same(before[at], after[at])) return false;
    const slidIn = before.slice(at + 1).some((item) => same(item, after[at]));
    const pushedOn = after.slice(at + 1).some((item) => same(item, before[at]));
    return slidIn || pushedOn;
  });
}

/**
 * The publish's problems that still hold for the draft as it is now.
 * - A length problem (`too_long`) holds only while its value is as it was refused: once the author edits it, the
 *   field's live counter says how long it is (and the field's own error, while it is still too long), so the two
 *   never disagree.
 * - A problem of any kind goes once a list on its way has lost or gained items and its item moved or went
 *   (`moved`): it would name the wrong one.
 * - Any other problem stays until the next publish, as before.
 */
export function standing(problems: FieldProblem[], refused: Draft, now: Draft): FieldProblem[] {
  return problems.filter((problem) => {
    if (moved(problem.path, refused, now)) return false;
    return problem.code !== TOO_LONG_CODE || same(valueAt(refused, problem.path), valueAt(now, problem.path));
  });
}
