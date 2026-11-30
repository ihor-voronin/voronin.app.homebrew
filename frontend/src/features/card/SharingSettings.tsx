import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError, setSharing, type Visibility } from "../../api/client";
import { Button, Notice } from "../../brand";
import { FORM_ACTION } from "../editor/formAction";
import { SharingChoice } from "../editor/SharingChoice";

/** The author's «Хто бачить» on the card page: the three levels, saved on their own (no new version). */
export function SharingSettings({ id, visibility, showAuthor }: { id: string; visibility: Visibility; showAuthor: boolean }) {
  const client = useQueryClient();
  const [value, setValue] = useState<Visibility>(visibility);
  const [saved, setSaved] = useState(false);
  const save = useMutation({
    mutationFn: () => setSharing(id, value, showAuthor),
    onSuccess: () => {
      setSaved(true);
      void client.invalidateQueries({ queryKey: ["entry", id] });
      void client.invalidateQueries({ queryKey: ["mine"] });
    },
  });
  const failure = save.error instanceof ApiError ? `${save.error.title}. ${save.error.detail}`.trim() : "Не вдалося зберегти.";

  return (
    <form
      id="entry-sharing"
      name="entry-sharing"
      action={FORM_ACTION}
      className="vo-stack app-sharing"
      onSubmit={(event) => {
        event.preventDefault();
        setSaved(false);
        save.mutate();
      }}
    >
      {save.isError ? <Notice tone="error" title={failure} /> : null}
      <SharingChoice
        value={value}
        onChange={(next) => {
          setSaved(false);
          setValue(next);
        }}
      />
      <div className="vo-actions">
        <Button variant="secondary" type="submit" disabled={save.isPending || value === visibility} aria-busy={save.isPending || undefined}>
          Застосувати
        </Button>
        {saved ? <span className="vo-status vo-status-ok">Збережено</span> : null}
      </div>
    </form>
  );
}
