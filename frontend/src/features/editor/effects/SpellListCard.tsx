import { Button, Field } from "../../../brand";
import { CLASSES } from "../../card/facts";
import { RULES } from "../rules";
import { PickedSpell, sameRef, SpellSearch, type SpellRef, useReferenceSpells } from "../SubclassSpells";
import { type CardProps, errorOf } from "./controls";
import { isObject } from "../../effects/model";

/** The classes whose list an effect may grow (`effects.schema.json` → `grant_spell_list.class`). */
const CLASS_OPTIONS = [...Object.entries(CLASSES), ["artificer", "Артифіцер"]].map(([value, label]) => ({ value, label }));
const LEVELS = Array.from({ length: RULES.levels }, (_, at) => at + 1);

const isRef = (value: unknown): value is SpellRef =>
  isObject(value) && (typeof value.name_en === "string" || typeof value.homebrew === "string");

/** `by_level` as the card reads it: the levels in order, each with its spells. */
function byLevelOf(value: unknown): Record<string, SpellRef[]> {
  if (!isObject(value)) return {};
  const levels = Object.keys(value)
    .map(Number)
    .filter((level) => Number.isInteger(level))
    .sort((a, b) => a - b);
  return Object.fromEntries(
    levels.map((level) => {
      const refs = value[String(level)];
      return [String(level), Array.isArray(refs) ? refs.filter(isRef) : []];
    }),
  );
}

/** `spell_list`: spells added to a class's list from a class level on, as a patron's expanded list does. The player
 * may then pick them as the class's spells (the sheet's spell choice). */
export function SpellListCard(props: CardProps) {
  const { grant, onPatch } = props;
  const { spells, failed } = useReferenceSpells();
  const byLevel = byLevelOf(grant.by_level);
  const levels = Object.keys(byLevel).map(Number);
  const set = (next: Record<string, SpellRef[]>) => {
    const ordered = Object.keys(next)
      .map(Number)
      .sort((a, b) => a - b)
      .map((level) => [String(level), next[String(level)]]);
    onPatch({ by_level: ordered.length > 0 ? Object.fromEntries(ordered) : undefined });
  };
  const free = LEVELS.find((level) => !levels.includes(level)) ?? null;
  const whole = errorOf(props, "by_level");

  return (
    <>
      <Field
        as="select"
        label="Клас"
        required
        options={[{ value: "", label: "(не обрано)" }, ...CLASS_OPTIONS]}
        value={typeof grant.class === "string" ? grant.class : ""}
        error={errorOf(props, "class")}
        onChange={(event) => onPatch({ class: event.target.value || undefined })}
      />
      {whole ? <p className="vo-error">{whole}</p> : null}
      {levels.map((level) => {
        const key = String(level);
        const picked = byLevel[key];
        const options = LEVELS.filter((other) => other === level || !levels.includes(other)).map((other) => ({
          value: String(other),
          label: `${other}-й`,
        }));
        return (
          <fieldset key={key} className="vo-fieldset app-feature">
            <legend className="vo-label">З {level}-го рівня класу</legend>
            <Field
              as="select"
              label="Рівень класу"
              options={options}
              value={key}
              onChange={(event) => {
                const { [key]: moved, ...rest } = byLevel;
                set({ ...rest, [event.target.value]: moved });
              }}
            />
            {picked.length > 0 ? (
              <ul className="vo-tags" aria-label={`Закляття з ${level}-го рівня`}>
                {picked.map((spell) => (
                  <PickedSpell
                    key={"name_en" in spell ? `dnd:${spell.name_en}` : `hb:${spell.homebrew}`}
                    spell={spell}
                    level={level}
                    spells={spells}
                    onRemove={() => set({ ...byLevel, [key]: picked.filter((other) => !sameRef(other, spell)) })}
                  />
                ))}
              </ul>
            ) : (
              <p className="vo-hint">Додайте закляття, які стають доступні класу з цього рівня.</p>
            )}
            {errorOf(props, `by_level.${key}`) ? <p className="vo-error">{errorOf(props, `by_level.${key}`)}</p> : null}
            <SpellSearch level={level} picked={picked} spells={spells} bookFailed={failed} onPick={(ref) => set({ ...byLevel, [key]: [...picked, ref] })} />
            <div className="vo-actions">
              <Button
                type="button"
                variant="ghost"
                className="vo-btn-sm"
                aria-label={`Прибрати ${level}-й рівень`}
                onClick={() => {
                  const { [key]: _gone, ...rest } = byLevel;
                  set(rest);
                }}
              >
                Прибрати рівень
              </Button>
            </div>
          </fieldset>
        );
      })}
      {free !== null ? (
        <div className="vo-actions">
          <Button type="button" variant="secondary" className="vo-btn-sm" onClick={() => set({ ...byLevel, [String(free)]: [] })}>
            Додати рівень
          </Button>
        </div>
      ) : null}
    </>
  );
}
