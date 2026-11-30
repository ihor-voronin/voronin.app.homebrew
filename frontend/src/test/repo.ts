/// <reference types="node" />
// Files of the repository outside the frontend that the tests share with the backend: dnd-sheet's contract and the
// fixtures of `tests/authoring/`. Vitest runs in `frontend/`, so the repository is one folder up.
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

export const repoPath = (path: string): string => resolve(process.cwd(), "..", path);

export function readRepoJson<T = unknown>(path: string): T {
  return JSON.parse(readFileSync(repoPath(path), "utf-8")) as T;
}

/**
 * The fixture the backend's tests build and check against dnd-sheet's contract (`tests/authoring/test_editor_drafts.py`):
 * `value` must equal it. `UPDATE_EDITOR_FIXTURES=1 npx vitest run` writes it instead, after a deliberate change of a form.
 */
export function sharedFixture(path: string, value: unknown): unknown {
  if (process.env.UPDATE_EDITOR_FIXTURES) {
    writeFileSync(repoPath(path), `${JSON.stringify(value, null, 2)}\n`, "utf-8");
  }
  return readRepoJson(path);
}
