import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, type Draft, saveDraft } from "../../api/client";
import { clearMirror, writeMirror } from "./mirror";

/** idle: nothing changed yet; dirty: changed, waiting for the pause; saving; saved; error: the server did not take it
 * (the mirror in localStorage has it); stale: another tab changed the entry (409), saving stops until a reload. */
export type SaveStatus = "idle" | "dirty" | "saving" | "saved" | "error" | "stale";

export const AUTOSAVE_MS = 1000;

/**
 * Saves the draft `AUTOSAVE_MS` after the last change, with `draft_rev`. Every change is first mirrored in
 * localStorage; the mirror goes only when the server has confirmed the latest text. Saves run one at a time, and a
 * change made during a save is saved right after it.
 */
export function useAutosave(id: string, initialRev: number) {
  const [status, setStatus] = useState<SaveStatus>("idle");
  // Why the last save failed, when the server said (`too_large`: the draft weighs more than it takes).
  const [failure, setFailure] = useState<ApiError | null>(null);
  const rev = useRef(initialRev);
  const pending = useRef<Draft | null>(null);
  const version = useRef(0);
  const timer = useRef<number | undefined>(undefined);
  const chain = useRef<Promise<boolean>>(Promise.resolve(true));
  const stale = useRef(false);

  const run = useCallback(async (): Promise<boolean> => {
    while (pending.current !== null) {
      if (stale.current) return false;
      const sent = version.current;
      const draft = pending.current;
      setStatus("saving");
      try {
        rev.current = (await saveDraft(id, draft, rev.current)).draft_rev;
      } catch (error) {
        if (error instanceof ApiError && error.code === "stale_draft") {
          stale.current = true;
          setStatus("stale");
        } else {
          setFailure(error instanceof ApiError ? error : null);
          setStatus("error");
        }
        return false;
      }
      if (version.current === sent) {
        pending.current = null;
        clearMirror(id);
      }
    }
    setFailure(null);
    setStatus("saved");
    return true;
  }, [id]);

  /** Saves now what is waiting; resolves `true` when the server has everything (or there was nothing to save). */
  const flush = useCallback((): Promise<boolean> => {
    window.clearTimeout(timer.current);
    chain.current = chain.current.then(run);
    return chain.current;
  }, [run]);

  const edit = useCallback(
    (draft: Draft) => {
      pending.current = draft;
      version.current += 1;
      writeMirror(id, draft, rev.current);
      if (!stale.current) setStatus("dirty");
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => void flush(), AUTOSAVE_MS);
    },
    [id, flush],
  );

  // Leaving the page within the pause still sends the change (and the mirror stays until the server confirms).
  useEffect(
    () => () => {
      if (pending.current !== null) void flush();
    },
    [flush],
  );

  return { status, failure, edit, flush };
}
