import { useId, useRef, useState } from "react";

import { Button } from "../../../brand";
import { type GrantType, GROUPS, MAX_GRANTS } from "./model";

/** «+ Додати ефект»: the groups of effects; a pick adds a card of the group's first type and closes the list (Escape
 * closes it too, the focus back on the button). */
export function AddEffectMenu({ count, onAdd }: { count: number; onAdd: (type: GrantType) => void }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  // The brand's Button takes no ref: the focus goes back through its wrapper.
  const toggle = useRef<HTMLDivElement>(null);
  const full = count >= MAX_GRANTS;
  function close() {
    setOpen(false);
    toggle.current?.querySelector("button")?.focus();
  }
  return (
    <div className="vo-stack app-add-effect">
      <div className="vo-actions" ref={toggle}>
        <Button
          type="button"
          variant="secondary"
          aria-expanded={open}
          aria-controls={`${id}-groups`}
          disabled={full}
          onClick={() => setOpen(!open)}
        >
          + Додати ефект
        </Button>
      </div>
      {full ? <p className="vo-hint">У запису вже {MAX_GRANTS} ефектів — більше лист не прийме.</p> : null}
      {open ? (
        <ul
          id={`${id}-groups`}
          className="app-spell-results"
          aria-label="Який ефект додати"
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              event.preventDefault();
              close();
            }
          }}
        >
          {GROUPS.map((group) => (
            <li key={group.key}>
              <button
                type="button"
                className="vo-chip"
                onClick={() => {
                  setOpen(false);
                  onAdd(group.types[0]);
                }}
              >
                {group.label}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
