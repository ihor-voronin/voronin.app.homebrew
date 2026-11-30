import { useState } from "react";

import { track } from "../../analytics";
import { ApiError, type Category, type FieldProblem, publish, setSharing, type Visibility } from "../../api/client";
import { Button, Checkbox, Dialog, Notice, Radio } from "../../brand";
import { FORM_ACTION } from "./formAction";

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
  /** Saves what is still waiting in the editor; `false` stops the publishing. */
  prepare?: () => Promise<boolean>;
  onClose: () => void;
  onPublished: (n: number) => void;
  /** The server found the entry not ready (422): the problems by field. */
  onProblems: (problems: FieldProblem[]) => void;
}

/** «Опублікувати»: what others will see, who may open it, whether the name is shown; then sharing and publish. */
export function PublishDialog({ open, id, kind, name, initial, prepare, onClose, onPublished, onProblems }: PublishDialogProps) {
  const [visibility, setVisibility] = useState<Visibility>(initial.visibility);
  const [showAuthor, setShowAuthor] = useState(initial.showAuthor);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      if (prepare && !(await prepare())) {
        setError("Не вдалося зберегти чернетку. Зміни лишилися в цьому браузері; спробуйте ще раз за хвилину.");
        return;
      }
      await setSharing(id, visibility, showAuthor);
      const { n } = await publish(id);
      track("entry_publish", { kind });
      onPublished(n);
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 422) {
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
        <fieldset className="vo-fieldset">
          <legend className="vo-label">Хто бачить</legend>
          <Radio
            name="visibility"
            label="За посиланням"
            hint="Картку відкриє й збереже кожен, у кого є посилання."
            checked={visibility === "link"}
            onChange={() => setVisibility("link")}
          />
          <Radio
            name="visibility"
            label="Приватний"
            hint="Бачите лише ви; інші не зможуть його зберегти."
            checked={visibility === "private"}
            onChange={() => setVisibility("private")}
          />
        </fieldset>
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
