import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { track } from "../../analytics";
import { ApiError, saveToLibrary, unsave } from "../../api/client";
import { loginUrl } from "../../app/navigation";

/** Where the signed-in player's library stands for one result: `pending` while `GET /library/me` loads, `created` for
 * their own entry (it is in the library already), `saved`, or `none` (also when the library could not be loaded: a
 * save of one's own entry is a no-op the server allows). */
export type LibraryState = "pending" | "created" | "saved" | "none";

/** A short reason in the row; a 401 also sends the browser through sign-in (`saving` requests do), back here. */
function failureText(error: unknown, removing: boolean): string {
  if (error instanceof ApiError && error.status === 0) return "Немає зв'язку. Спробуйте ще раз.";
  if (error instanceof ApiError && error.status === 401) return "Сесія завершилася: увійдіть знову.";
  if (error instanceof ApiError && error.status === 404) return "Запис більше недоступний.";
  return removing ? "Не вдалося прибрати. Спробуйте ще раз." : "Не вдалося зберегти. Спробуйте ще раз.";
}

/**
 * «+ До бібліотеки» at the end of a catalog result: it saves the entry (the card page's library API) and then says «У
 * бібліотеці», which removes it again, as the card page's button does. A guest gets a link to sign in that comes back
 * to `here`; the player's own entry gets nothing. It sits above the row's stretched card link (`app-result-save`), and
 * the entry's name is its description.
 */
export function LibraryButton({
  id,
  describedBy,
  state,
  here,
}: {
  id: string;
  /** The id of the row's card link: the entry's name describes the control, so each row's says which entry it is for. */
  describedBy: string;
  state: LibraryState | "guest";
  here: string;
}) {
  const client = useQueryClient();
  // What this row did last, while the library's answer is still the one it changed (its refetch then speaks for itself).
  const [done, setDone] = useState<{ saved: boolean; over: LibraryState | "guest" } | null>(null);
  const saved = done && done.over === state ? done.saved : state === "saved";
  const toggle = useMutation({
    mutationFn: (save: boolean) => (save ? saveToLibrary(id) : unsave(id)),
    onSuccess: (_, save) => {
      // The same event as the card page's: no id, no name.
      if (save) track("library_add");
      setDone({ saved: save, over: state });
      void client.invalidateQueries({ queryKey: ["library"] });
    },
  });

  if (state === "created") return null;
  if (state === "guest") {
    return (
      <a className="vo-btn vo-btn-secondary vo-btn-sm app-result-save" href={loginUrl(here)} aria-describedby={describedBy}>
        <span aria-hidden="true">+ </span>До бібліотеки
      </a>
    );
  }
  return (
    <span className="app-result-save-wrap">
      <button
        type="button"
        className="vo-btn vo-btn-secondary vo-btn-sm app-result-save"
        disabled={state === "pending" || toggle.isPending}
        aria-busy={toggle.isPending || undefined}
        aria-describedby={describedBy}
        title={saved ? "Прибрати з бібліотеки" : undefined}
        onClick={() => toggle.mutate(!saved)}
      >
        {saved ? (
          <>
            <span aria-hidden="true">✓ </span>У бібліотеці
          </>
        ) : (
          <>
            <span aria-hidden="true">+ </span>До бібліотеки
          </>
        )}
      </button>
      {toggle.isError ? <span className="app-result-save-error">{failureText(toggle.error, toggle.variables === false)}</span> : null}
    </span>
  );
}
