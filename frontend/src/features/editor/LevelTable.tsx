import { useState } from "react";

import type { SlotTables } from "../../api/client";
import { levelName, RULES } from "./rules";

const LEVELS = Array.from({ length: RULES.levels }, (_, i) => i + 1);
const DASH = "–";

export interface LevelTableProps {
  /** `none`, `full`, `1/2`, `1/3` or `pact`: which slot table the builder puts into the record. */
  progression: string;
  /** From `GET /meta/slot-tables`; `null` while it loads. */
  tables: SlotTables | null;
  features: { name: string; level: number }[];
  /** Cantrips known per level (`[]` is none at any level); `null` hides the column. */
  cantrips: number[] | null;
  spellsKnown: number[] | null;
  onCantrips: (value: number[]) => void;
  onSpellsKnown: (value: number[]) => void;
}

/** Twenty numbers, one per level, from what the record holds (`[]` or a short list reads as zeros). */
function perLevel(value: number[]): number[] {
  return LEVELS.map((_, i) => (typeof value[i] === "number" ? value[i] : 0));
}

/**
 * A number set at a level carries on to the later levels, as in the books' tables (cantrips and spells known only
 * grow): raising lifts the later levels that had fewer; lowering lowers the later levels that had the old number and
 * leaves the larger ones. All zeros is `[]`, as dnd-sheet writes a class that has none.
 */
export function setAtLevel(value: number[], level: number, count: number): number[] {
  const current = perLevel(value);
  const old = current[level - 1];
  const next = current.map((n, i) => {
    if (i === level - 1) return count;
    if (i < level) return n;
    if (n < count) return count;
    return count < old && n === old ? count : n;
  });
  return next.every((n) => n === 0) ? [] : next;
}

interface SlotColumn {
  label: string;
  at: (level: number) => string;
}

/** The read-only slot columns of a caster type: spell levels that have a slot at some class level, or pact magic. */
function slotColumns(progression: string, tables: SlotTables | null): SlotColumn[] {
  if (!tables) return [];
  if (progression === "pact") {
    const rows = tables.pact_slots.pact ?? [];
    return [
      { label: "Комірки", at: (level) => String(rows[level - 1]?.[0] ?? DASH) },
      { label: "Рівень комірок", at: (level) => (rows[level - 1] ? levelName(rows[level - 1][1]) : DASH) },
    ];
  }
  const rows = tables.spell_slots[progression];
  if (!rows) return [];
  const highest = Math.max(0, ...rows.map((row) => row.reduce((top, slots, i) => (slots > 0 ? i + 1 : top), 0)));
  return Array.from({ length: highest }, (_, i) => ({
    label: levelName(i + 1),
    at: (level: number) => (rows[level - 1]?.[i] ? String(rows[level - 1][i]) : DASH),
  }));
}

/** A count at one level. A cleared field stays empty while the author types and becomes 0 only on leaving it. */
function CountInput({ label, value, onChange }: { label: string; value: number; onChange: (value: number) => void }) {
  const [raw, setRaw] = useState(String(value));
  const [seen, setSeen] = useState(value);
  if (value !== seen) {
    // Changed by another level's edit (carried on) or from outside.
    setSeen(value);
    setRaw(String(value));
  }
  const commit = (count: number) => {
    setSeen(count);
    onChange(count);
  };
  return (
    <input
      className="vo-input app-level-input"
      type="number"
      inputMode="numeric"
      min={0}
      step={1}
      aria-label={label}
      value={raw}
      onChange={(event) => {
        const next = event.target.value;
        setRaw(next);
        if (next.trim() === "") return;
        const number = Math.trunc(Number(next));
        commit(Number.isFinite(number) && number > 0 ? number : 0);
      }}
      onBlur={() => {
        if (raw.trim() === "") {
          setRaw("0");
          commit(0);
        }
      }}
    />
  );
}

/** The class by level, 1 to 20: its features, the cantrips and spells known the author sets, and the slots of the
 * chosen caster type as the builder will write them (read-only, from the same `slot_tables.json`). */
export function LevelTable({ progression, tables, features, cantrips, spellsKnown, onCantrips, onSpellsKnown }: LevelTableProps) {
  const slots = slotColumns(progression, tables);
  const cantripRow = cantrips === null ? null : perLevel(cantrips);
  const knownRow = spellsKnown === null ? null : perLevel(spellsKnown);
  const loading = progression !== "none" && tables === null;

  return (
    <>
      <div className="vo-table-wrap app-level-table" tabIndex={0} role="region" aria-label="Таблиця класу за рівнями">
        <table className="vo-table">
          <caption className="app-level-caption">
            Клас за рівнями{loading ? ": завантажуємо таблицю комірок…" : null}
          </caption>
          <thead>
            <tr>
              <th scope="col" className="vo-num">
                Рівень
              </th>
              <th scope="col">Вміння</th>
              {cantripRow ? (
                <th scope="col" className="vo-num">
                  Замовляння
                </th>
              ) : null}
              {knownRow ? (
                <th scope="col" className="vo-num">
                  Відомі закляття
                </th>
              ) : null}
              {slots.map((column) => (
                <th key={column.label} scope="col" className="vo-num">
                  {column.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {LEVELS.map((level) => (
              <tr key={level}>
                <th scope="row" className="vo-num">
                  {level}
                </th>
                <td>
                  {features
                    .filter((feature) => feature.level === level)
                    .map((feature) => feature.name)
                    .join(", ")}
                </td>
                {cantripRow ? (
                  <td className="vo-num">
                    <CountInput
                      label={`Замовляння на ${level}-му рівні`}
                      value={cantripRow[level - 1]}
                      onChange={(count) => onCantrips(setAtLevel(cantrips ?? [], level, count))}
                    />
                  </td>
                ) : null}
                {knownRow ? (
                  <td className="vo-num">
                    <CountInput
                      label={`Відомі закляття на ${level}-му рівні`}
                      value={knownRow[level - 1]}
                      onChange={(count) => onSpellsKnown(setAtLevel(spellsKnown ?? [], level, count))}
                    />
                  </td>
                ) : null}
                {slots.map((column) => (
                  <td key={column.label} className="vo-num">
                    {column.at(level)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {slots.length > 0 ? <p className="vo-hint app-scroll-hint">Гортайте вбік, щоб побачити комірки.</p> : null}
    </>
  );
}
