import { Tag } from "../../brand";
import { useReferenceKeys } from "../effects/useReferenceKeys";
import { givesOf } from "./gives";
import { useSpellNames } from "./useSpellNames";

/** «Що дає на листі»: what the sheet takes from the entry by itself, in the editor preview's words. Nothing for an
 * entry without effects. The keys' labels are public (`/reference/keys`), so it works for a guest; without them the
 * rows show the keys as they are. */
export function Gives({ compendium }: { compendium: Record<string, unknown> }) {
  const { keys } = useReferenceKeys();
  const spellName = useSpellNames(compendium.data);
  const gives = givesOf(compendium, keys, spellName);
  if (!gives) return null;
  return (
    <section className="app-gives vo-stack" aria-labelledby="gives-title">
      <div className="vo-cluster">
        <h2 className="vo-h3" id="gives-title">
          Що дає на листі
        </h2>
        {gives.coverage === "full" ? <Tag tone="ok">Автоматично на листі</Tag> : <Tag tone="quiet">Частково автоматично</Tag>}
      </div>
      {gives.base ? <p className="app-gives-line">{gives.base}</p> : null}
      {gives.charges ? <p className="app-gives-line">{gives.charges}</p> : null}
      {gives.groups.map((group, index) => (
        <div key={group.title ?? index} className="vo-stack">
          {group.title ? <h3 className="vo-label">{group.title}</h3> : null}
          <ul className="app-gives-rows">
            {group.rows.map((row, i) => (
              <li key={i}>{row}</li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
}
