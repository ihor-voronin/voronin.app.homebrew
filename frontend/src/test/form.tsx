import { useState } from "react";

import type { Category, Draft } from "../api/client";
import { emptyDraft, type Errors } from "../features/editor/draft";
import { FORMS } from "../features/editor/forms";
import { renderAt } from "./render";

/** A form with its own state, the way the editor drives it; `last()` is the latest draft it gave. `errors`: the
 * server's problems by path, as the editor hands them to the form. */
export function renderForm(category: Category, initial: Draft = emptyDraft(category), errors: Errors = {}) {
  let latest: Draft = initial;
  function Harness() {
    const [draft, setDraft] = useState<Draft>(initial);
    const Form = FORMS[category]!;
    return (
      <Form
        draft={draft}
        errors={errors}
        onChange={(next) => {
          latest = next;
          setDraft(next);
        }}
      />
    );
  }
  const view = renderAt(<Harness />);
  return { ...view, last: () => latest };
}
