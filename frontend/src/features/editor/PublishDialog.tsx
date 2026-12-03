import { useState } from "react";

import { track } from "../../analytics";
import { ApiError, type Category, type FieldProblem, publish, setSharing, type Visibility } from "../../api/client";
import { Button, Checkbox, Dialog, Notice } from "../../brand";
import { FORM_ACTION } from "./formAction";
import { SharingChoice } from "./SharingChoice";

export interface Sharing {
  visibility: Visibility;
  showAuthor: boolean;
}

export interface PublishDialogProps {
  open: boolean;
  id: string;
  kind: Category;
  /** The entry's name, for the question in the title. */
  name?: string;
  initial: Sharing;
  /** The entry's published versions so far: 0 is a first publish, which offers «Публічний» first; a republish keeps the
   * current visibility. */
  latestVersion: number;
  /** Saves what is still waiting in the editor; `false` stops the publishing. */
  prepare?: () => Promise<boolean>;
  onClose: () => void;
  /** Version `n` is published. `stay`: it is, but making it «Публічний» failed (the dialog stays open and says why;
   * a field's problems also go to `onProblems`), so the editor refreshes without leaving. */
  onPublished: (n: number, stay?: boolean) => void;
  /** The server found the entry not ready (a publish's 422 `invalid`, whose problems may carry the code
   * `parent_not_public`, `effect_invalid`, `effect_spell_unavailable` or `too_long`), or not fit to be public as it
   * is (409 `name_taken`: the name a player already sees; a sharing's 409 `parent_not_public`): the problems by field,
   * as the server names them (the editor moves a record feature's path, `data.homebrew.features.<k>…`, to the draft's). */
  onProblems: (problems: FieldProblem[]) => void;
}

/** The 409s that are about a field (the sharing's or the publish's): shown on the field, like a 422. */
const FIELD_CONFLICTS = new Set(["name_taken", "parent_not_public"]);

/** «Опублікувати»: what others will see, who may open it, whether the name is shown; then sharing and publish. */
export function PublishDialog({ open, id, kind, name, initial, prepare, latestVersion, onClose, onPublished, onProblems }: PublishDialogProps) {
  const [visibility, setVisibility] = useState<Visibility>(latestVersion === 0 ? "public" : initial.visibility);
  const [showAuthor, setShowAuthor] = useState(initial.showAuthor);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  /** Version `n` is published, but making it public failed: the editor refreshes and stays, the dialog says why (a
   * field's problems go to the fields too). */
  function notPublic(n: number, failure: unknown) {
    onPublished(n, true);
    if (failure instanceof ApiError && failure.status === 401) return; // the client has already sent the browser to sign-in
    let reason = "спробуйте ще раз за хвилину.";
    if (failure instanceof ApiError) {
      const fields = failure.status === 409 && FIELD_CONFLICTS.has(failure.code) ? failure.problems : [];
      if (fields.length > 0) onProblems(fields);
      reason = fields.length > 0 ? fields.map((problem) => problem.message).join("; ") : `${failure.title}. ${failure.detail}`.trim();
    }
    setError(`Версію ${n} опубліковано, але публічною вона не стала: ${reason}`);
  }

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      if (prepare && !(await prepare())) {
        setError("Не вдалося зберегти чернетку. Зміни лишилися в цьому браузері; спробуйте ще раз за хвилину.");
        return;
      }
      // Going public: publish first, so making it public checks the version just published (a name or parent the
      // draft has fixed), not the one before it; a public republish is checked by the publish itself. Otherwise the
      // sharing first, so a version published while leaving «Публічний» is not checked as a public one.
      let n: number;
      if (visibility === "public") {
        ({ n } = await publish(id));
        track("entry_publish", { kind });
        try {
          await setSharing(id, visibility, showAuthor);
        } catch (failure) {
          notPublic(n, failure);
          return;
        }
      } else {
        await setSharing(id, visibility, showAuthor);
        ({ n } = await publish(id));
        track("entry_publish", { kind });
      }
      onPublished(n);
    } catch (failure) {
      if (failure instanceof ApiError && (failure.status === 422 || (failure.status === 409 && FIELD_CONFLICTS.has(failure.code)))) {
        onProblems(failure.problems);
        onClose();
      } else if (failure instanceof ApiError && failure.status === 401) {
        // the client has already sent the browser to sign-in
      } else {
        setError(failure instanceof ApiError ? `${failure.title}. ${failure.detail}`.trim() : "Не вдалося опублікувати.");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={name ? `Опублікувати «${name}»?` : "Опублікувати запис?"}
      lead="Інші побачать картку: назву, текст, дані та номер версії. Чернетка лишається вашою, її можна правити далі й публікувати нову версію."
      actions={
        <>
          <Button variant="ghost" type="button" onClick={onClose}>
            Скасувати
          </Button>
          <Button variant="primary" type="submit" form="entry-publish" aria-busy={busy || undefined} disabled={busy}>
            Опублікувати
          </Button>
        </>
      }
    >
      <form
        id="entry-publish"
        name="entry-publish"
        action={FORM_ACTION}
        className="vo-stack"
        onSubmit={(event) => {
          event.preventDefault();
          void confirm();
        }}
      >
        {error ? <Notice tone="error" title={error} /> : null}
        <SharingChoice value={visibility} onChange={setVisibility} />
        <Checkbox
          label="Показувати ім'я автора"
          hint="Ім'я з вашого акаунта буде на картці. Це налаштування запису, його можна змінити пізніше."
          checked={showAuthor}
          onChange={(event) => setShowAuthor(event.target.checked)}
        />
      </form>
    </Dialog>
  );
}
