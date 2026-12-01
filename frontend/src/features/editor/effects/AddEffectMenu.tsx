import { useEffect, useId, useRef, useState } from "react";

import { Button } from "../../../brand";
import { type GrantType, GROUPS, MAX_GRANTS } from "../../effects/model";

/** «+ Додати ефект»: the groups of effects. Opening moves the focus to the first group; a pick adds a card of the
 * group's first type; Escape anywhere in the menu closes it with the focus back on the button; leaving the menu (a
 * click or the focus elsewhere) closes it too. */
export function AddEffectMenu({ count, onAdd }: { count: number; onAdd: (type: GrantType) => void }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  // The brand's Button takes no ref: the menu is reached through its wrapper.
  const menu = useRef<HTMLDivElement>(null);
  const full = count >= MAX_GRANTS;
  useEffect(() => {
    if (open) menu.current?.querySelector<HTMLButtonElement>("ul button")?.focus();
  }, [open]);
  useEffect(() => {
    if (!open) return;
    const outside = (event: MouseEvent) => {
      if (!menu.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", outside);
    return () => document.removeEventListener("mousedown", outside);
  }, [open]);

  return (
    <div
      ref={menu}
      className="vo-stack app-add-effect"
      onKeyDown={(event) => {
        if (open && event.key === "Escape") {
          event.preventDefault();
          setOpen(false);
          menu.current?.querySelector<HTMLButtonElement>(".vo-actions button")?.focus();
        }
      }}
      onBlur={(event) => {
        if (open && event.relatedTarget && !event.currentTarget.contains(event.relatedTarget as Node)) setOpen(false);
      }}
    >
      <div className="vo-actions">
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
        <ul id={`${id}-groups`} className="app-spell-results" aria-label="Який ефект додати">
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
