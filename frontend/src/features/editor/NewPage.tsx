import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { track } from "../../analytics";
import { ApiError, type Category, createEntry } from "../../api/client";
import { useTitle } from "../../app/useTitle";
import { Button, Field, Notice, Radio, Tag } from "../../brand";
import { isCategory, KINDS } from "../kinds";
import { emptyDraft } from "./draft";
import { limited } from "./fields";
import { MAX_NAME } from "./limits";

/** `/new`: pick a kind, give it a name, create the draft and go to the editor. */
export function NewPage() {
  useTitle("Новий запис");
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const wanted = params.get("kind");
  const [kind, setKind] = useState<Category | null>(
    isCategory(wanted) && KINDS.find((k) => k.id === wanted)?.editable ? wanted : null,
  );
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);

  async function create() {
    if (!kind) return;
    setBusy(true);
    setFailed(null);
    try {
      const { id } = await createEntry(kind, emptyDraft(kind, name.trim()));
      track("entry_create", { kind });
      navigate(`/e/${id}/edit`);
    } catch (error) {
      // A 401 has already sent the browser to sign-in.
      if (!(error instanceof ApiError && error.status === 401)) {
        setFailed(error instanceof ApiError ? `${error.title}. ${error.detail}`.trim() : "Не вдалося створити запис.");
      }
      setBusy(false);
    }
  }

  return (
    <main className="vo-page">
      <div className="vo-page-head">
        <h1 className="vo-h1">Новий запис</h1>
        <p className="vo-lead">Оберіть, що створюєте. Тип після першої публікації змінити не можна.</p>
      </div>
      <form
        id="entry-new"
        name="entry-new"
        className="vo-form app-new-form"
        onSubmit={(event) => {
          event.preventDefault();
          void create();
        }}
      >
        {failed ? <Notice tone="error" title={failed} /> : null}
        <fieldset className="vo-fieldset">
          <legend className="vo-label">Тип запису</legend>
          {KINDS.map((entry) => (
            <Radio
              key={entry.id}
              name="kind"
              label={
                <>
                  {entry.singular} {entry.editable ? null : <Tag tone="quiet">Скоро</Tag>}
                </>
              }
              hint={entry.hint}
              disabled={!entry.editable}
              checked={kind === entry.id}
              onChange={() => setKind(entry.id)}
            />
          ))}
        </fieldset>
        <Field
          label="Назва українською"
          note="можна пізніше"
          value={name}
          {...limited(name, MAX_NAME)}
          onChange={(event) => setName(event.target.value)}
        />
        <div className="vo-actions">
          <Button variant="primary" type="submit" disabled={!kind || busy} aria-busy={busy || undefined}>
            Створити
          </Button>
        </div>
      </form>
    </main>
  );
}
