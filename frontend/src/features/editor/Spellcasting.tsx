import { useQuery } from "@tanstack/react-query";
import { useId } from "react";

import { getSlotTables } from "../../api/client";
import { BoolField, TextField } from "./fields";
import { LevelTable } from "./LevelTable";
import { ABILITY_OPTIONS, CASTER_OPTIONS } from "./rules";

type Mechanics = Record<string, unknown>;

export interface SpellcastingProps {
  mechanics: Mechanics;
  /** Changes several mechanics fields at once (the caster type clears what a non-caster cannot have). */
  onPatch: (patch: Mechanics) => void;
  features: { name: string; level: number }[];
  err: (key: string) => string | undefined;
}

const numbers = (value: unknown): number[] => (Array.isArray(value) ? (value as number[]) : []);

/**
 * The caster type, its ability, whether it prepares, and the table by level. Spells known are asked only of a class
 * that does not prepare (or of a pact caster, whose list is always known); the slot columns are the builder's own
 * tables from `GET /meta/slot-tables`, never typed by the author.
 */
export function Spellcasting({ mechanics, onPatch, features, err }: SpellcastingProps) {
  const progression = typeof mechanics.caster_progression === "string" ? mechanics.caster_progression : "none";
  const caster = progression !== "none";
  const prepares = mechanics.prepares_spells === true;
  const knowsSpells = caster && (!prepares || progression === "pact");
  const titleId = useId();
  const tables = useQuery({ queryKey: ["slot-tables"], queryFn: getSlotTables, staleTime: Infinity, retry: 1 });

  function setProgression(value: string | null) {
    const next = value ?? "none";
    onPatch(
      next === "none"
        ? { caster_progression: "none", spellcasting_ability: null, prepares_spells: false, cantrips_known: [], spells_known: [] }
        : { caster_progression: next },
    );
  }

  return (
    <section className="vo-stack" aria-labelledby={titleId}>
      <h2 className="vo-h3 app-form-section" id={titleId}>
        Заклинання й рівні
      </h2>
      <TextField
        label="Тип заклинача"
        hint="Від нього залежать комірки заклять у таблиці нижче: їх рахує сайт, як у книзі."
        options={[...CASTER_OPTIONS]}
        value={progression}
        onChange={setProgression}
        error={err("caster_progression")}
      />
      {caster ? (
        <>
          <TextField
            label="Характеристика заклять"
            options={ABILITY_OPTIONS}
            value={typeof mechanics.spellcasting_ability === "string" ? mechanics.spellcasting_ability : null}
            onChange={(value) => onPatch({ spellcasting_ability: value })}
            error={err("spellcasting_ability")}
          />
          <BoolField
            label="Готує закляття"
            hint="Як жрець чи маг: щодня обирає зі списку. Інакше знає певну кількість заклять (як бард)."
            value={prepares}
            onChange={(value) => onPatch(value && progression !== "pact" ? { prepares_spells: true, spells_known: [] } : { prepares_spells: value })}
          />
        </>
      ) : null}
      {tables.isError && caster ? <p className="vo-error">Не вдалося завантажити таблицю комірок. Оновіть сторінку.</p> : null}
      <LevelTable
        progression={progression}
        tables={tables.data ?? null}
        features={features}
        cantrips={caster ? numbers(mechanics.cantrips_known) : null}
        spellsKnown={knowsSpells ? numbers(mechanics.spells_known) : null}
        onCantrips={(value) => onPatch({ cantrips_known: value })}
        onSpellsKnown={(value) => onPatch({ spells_known: value })}
      />
      {err("cantrips_known") || err("spells_known") ? (
        <p className="vo-error">{[err("cantrips_known"), err("spells_known")].filter(Boolean).join(" ")}</p>
      ) : null}
    </section>
  );
}
