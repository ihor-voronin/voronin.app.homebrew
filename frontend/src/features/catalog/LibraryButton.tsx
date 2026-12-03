import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { track } from "../../analytics";
import { ApiError, saveToLibrary } from "../../api/client";
import { loginUrl } from "../../app/navigation";

/** Where the signed-in player's library stands for one result: `pending` while `GET /library/me` loads, `created` for
 * their own entry (it is in the library already), `saved`, or `none` (also when the library could not be loaded: a
 * save of one's own entry is a no-op the server allows). */
export type LibraryState = "pending" | "created" | "saved" | "none";

/** A short reason in the row; a 401 also sends the browser through sign-in (`saving` requests do), back here. */
function failureText(error: unknown): string {
  if (error instanceof ApiError && error.status === 0) return "Немає зв'язку. Спробуйте ще раз.";
  if (error instanceof ApiError && error.status === 401) return "Сесія завершилася: увійдіть знову.";
  if (error instanceof ApiError && error.status === 404) return "Запис більше недоступний.";
  return "Не вдалося зберегти. Спробуйте ще раз.";
}

/**
 * «+ До бібліотеки» at the end of a catalog result: it saves the entry (the card page's library API) and then says «✓ У
 * бібліотеці». The row only adds: a saved entry's button does nothing (removing is on the card page and in «Моє
 * homebrew»). A guest gets a link to sign in that comes back to `here`; the player's own entry gets nothing. It is never
 * `disabled` (that would drop the keyboard focus while it saves): `aria-disabled` and a guarded click instead. It sits
 * above the row's stretched card link (`app-result-save-wrap`), and the entry's name is its description.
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
  // Saved from this row: it stays «У бібліотеці» whatever the library's refetch is still saying.
  const [savedHere, setSavedHere] = useState(false);
  const saved = savedHere || state === "saved";
  const save = useMutation({
    mutationFn: () => saveToLibrary(id),
    onSuccess: () => {
      // The same event as the card page's: no id, no name.
      track("library_add");
      setSavedHere(true);
      void client.invalidateQueries({ queryKey: ["library"] });
    },
  });

  if (state === "created") return null;
  if (state === "guest") {
    return (
      <span className="app-result-save-wrap">
        <a className="vo-btn vo-btn-secondary vo-btn-sm app-result-save" href={loginUrl(here)} aria-describedby={describedBy}>
          <span aria-hidden="true">+ </span>До бібліотеки
        </a>
      </span>
    );
  }
  const inert = saved || state === "pending" || save.isPending;
  return (
    <span className="app-result-save-wrap">
      <button
        type="button"
        className={saved ? "vo-btn vo-btn-secondary vo-btn-sm app-result-save app-result-saved" : "vo-btn vo-btn-secondary vo-btn-sm app-result-save"}
        aria-disabled={inert || undefined}
        aria-busy={save.isPending || undefined}
        aria-describedby={describedBy}
        onClick={() => {
          if (!inert) save.mutate();
        }}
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
      {save.isError ? (
        <span className="app-result-save-error" role="status">
          {failureText(save.error)}
        </span>
      ) : null}
    </span>
  );
}
