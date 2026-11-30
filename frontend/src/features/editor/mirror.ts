import type { Draft } from "../../api/client";

// The draft is mirrored in localStorage on every change and dropped when the server has confirmed it, so a failed
// save, a closed tab or a reload never loses what was typed. Storage can be missing or refuse (a private window,
// a full quota): then there is just no mirror, and the editor works as before.

export interface Mirror {
  draft: Draft;
  /** The `draft_rev` the draft was edited from. */
  rev: number;
}

export const mirrorKey = (id: string): string => `homebrew:draft:${id}`;

export function readMirror(id: string): Mirror | null {
  try {
    const raw = localStorage.getItem(mirrorKey(id));
    if (!raw) return null;
    const value = JSON.parse(raw) as Partial<Mirror> | null;
    if (!value || typeof value.draft !== "object" || value.draft === null || Array.isArray(value.draft)) return null;
    return { draft: value.draft, rev: typeof value.rev === "number" ? value.rev : 0 };
  } catch {
    return null;
  }
}

export function writeMirror(id: string, draft: Draft, rev: number): void {
  try {
    localStorage.setItem(mirrorKey(id), JSON.stringify({ draft, rev }));
  } catch {
    // no storage: nothing is mirrored
  }
}

export function clearMirror(id: string): void {
  try {
    localStorage.removeItem(mirrorKey(id));
  } catch {
    // no storage
  }
}

export function sameDraft(a: Draft, b: Draft): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}
