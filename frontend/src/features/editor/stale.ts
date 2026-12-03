import type { Draft, FieldProblem } from "../../api/client";
import { TOO_LONG_CODE } from "./limits";

/** Two values of a draft alike: the same object first (the editor's updates keep an unchanged part's identity), else
 * the same content. Nothing is serialised. */
function alike(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (typeof a !== "object" || typeof b !== "object" || a === null || b === null) return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  if (Array.isArray(a)) {
    const other = b as unknown[];
    return a.length === other.length && a.every((item, at) => alike(item, other[at]));
  }
  const left = a as Record<string, unknown>;
  const right = b as Record<string, unknown>;
  const keys = Object.keys(left);
  return keys.length === Object.keys(right).length && keys.every((key) => key in right && alike(left[key], right[key]));
}

/** How a list changed from one draft to the next: in place (same length), one item taken out or put in at `at`, or
 * anything else. */
type Change = { kind: "kept" } | { kind: "removed"; at: number } | { kind: "inserted"; at: number } | { kind: "other" };

/** Whether `longer` is `shorter` with one item put in, and where (the first place they differ). */
function oneMore(longer: unknown[], shorter: unknown[]): number | null {
  let at = 0;
  while (at < shorter.length && alike(longer[at], shorter[at])) at += 1;
  for (let rest = at; rest < shorter.length; rest += 1) if (!alike(longer[rest + 1], shorter[rest])) return null;
  return at;
}

function changeOf(before: unknown[], after: unknown[]): Change {
  if (before.length === after.length) return { kind: "kept" };
  if (before.length === after.length + 1) {
    const at = oneMore(before, after);
    return at === null ? { kind: "other" } : { kind: "removed", at };
  }
  if (after.length === before.length + 1) {
    const at = oneMore(after, before);
    return at === null ? { kind: "other" } : { kind: "inserted", at };
  }
  return { kind: "other" };
}

const INDEX = /^(0|[1-9]\d*)$/;

/**
 * A problem's path in the next draft, or `null` once it no longer holds. Each list on the way, the outer one first:
 * kept its length: the item was edited in place, the index stays; one item taken out: its problems go, a later
 * item's move down by one; one put in: the problems from there on move up by one; anything else (several at once,
 * the list gone): that list's problems go. A length problem (`too_long`) goes once its value is edited: the field's
 * live counter says how long it is then (and its own error, while still too long), so the two never disagree.
 */
function followed(problem: FieldProblem, before: Draft, after: Draft, changes: Map<unknown[], Map<unknown[], Change>>): string | null {
  const keys = problem.path.split(".");
  let was: unknown = before;
  let now: unknown = after;
  let moved = false;
  const path = [...keys];
  for (let depth = 0; depth < keys.length; depth += 1) {
    const key = keys[depth];
    if (Array.isArray(was) && INDEX.test(key)) {
      if (!Array.isArray(now)) return null;
      let byAfter = changes.get(was);
      if (!byAfter) changes.set(was, (byAfter = new Map()));
      let change = byAfter.get(now);
      if (!change) byAfter.set(now, (change = changeOf(was, now)));
      let index = Number(key);
      if (change.kind === "other") return null;
      if (change.kind === "removed") {
        if (index === change.at) return null;
        if (index > change.at) index -= 1;
      }
      if (change.kind === "inserted" && index >= change.at) index += 1;
      if (index !== Number(key)) {
        path[depth] = String(index);
        moved = true;
      }
      was = was[Number(key)];
      now = now[index];
      continue;
    }
    was = was !== null && typeof was === "object" ? (was as Record<string, unknown>)[key] : undefined;
    now = now !== null && typeof now === "object" ? (now as Record<string, unknown>)[key] : undefined;
  }
  if (problem.code === TOO_LONG_CODE && !alike(was, now)) return null;
  return moved ? path.join(".") : problem.path;
}

/**
 * The problems of a publish attempt carried from one state of the draft to the next (every edit), so each stays
 * with its item as items are taken out or put in (`followed`). Unchanged, the same array comes back.
 */
export function follow(problems: FieldProblem[], before: Draft, after: Draft): FieldProblem[] {
  if (problems.length === 0 || before === after) return problems;
  const changes = new Map<unknown[], Map<unknown[], Change>>();
  let changed = false;
  const next: FieldProblem[] = [];
  for (const problem of problems) {
    const path = followed(problem, before, after, changes);
    if (path === null) changed = true;
    else if (path !== problem.path) {
      changed = true;
      next.push({ ...problem, path });
    } else next.push(problem);
  }
  return changed ? next : problems;
}
