import { useState } from "react";

import type { Category, Draft } from "../api/client";
import { emptyDraft } from "../features/editor/draft";
import { FORMS } from "../features/editor/forms";
import { renderAt } from "./render";

/** A form with its own state, the way the editor drives it; `last()` is the latest draft it gave. */
export function renderForm(category: Category, initial: Draft = emptyDraft(category)) {
  let latest: Draft = initial;
  function Harness() {
    const [draft, setDraft] = useState<Draft>(initial);
    const Form = FORMS[category]!;
    return (
      <Form
        draft={draft}
        errors={{}}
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
