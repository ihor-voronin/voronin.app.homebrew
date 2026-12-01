import { Field } from "../../../brand";
import { BoolField, BoundedIntField } from "../fields";
import { PickedSpell, sameRef, SpellSearch, type SpellRef, useReferenceSpells } from "../SubclassSpells";
import { type CardProps, ChooseToggle, EMPTY_CHOICE, errorOf, UsesFields } from "./controls";
import { isObject } from "../../effects/model";

const isRef = (value: unknown): value is SpellRef =>
  isObject(value) && (typeof value.name_en === "string" || typeof value.homebrew === "string");

/** `dc` or `attack` of an effect's spell: none, the character's own, or a number of the item. */
function OwnOrNumber({
  label,
  value,
  onChange,
  min,
  max,
  start,
  error,
}: {
  label: string;
  value: unknown;
  onChange: (value: number | "own" | undefined) => void;
  min: number;
  max: number;
  /** The number the field starts with. */
  start: number;
  error?: string;
}) {
  const mode = value === "own" ? "own" : typeof value === "number" ? "number" : "none";
  return (
    <div className="app-feature-uses">
      <Field
        as="select"
        label={label}
        options={[
          { value: "none", label: "як у закляття" },
          { value: "own", label: "власний персонажа" },
          { value: "number", label: "стале число предмета" },
        ]}
        value={mode}
        error={mode === "number" ? undefined : error}
        onChange={(event) => {
          const next = event.target.value;
          onChange(next === "own" ? "own" : next === "number" ? (typeof value === "number" ? value : start) : undefined);
        }}
      />
      {mode === "number" ? (
        <BoundedIntField
          label={`${label}: число`}
          bound={label}
          min={min}
          max={max}
          nullable={false}
          value={value as number}
          error={error}
          onChange={(next) => next !== null && onChange(next)}
        />
      ) : null}
    </div>
  );
}

/** `spell`: a spell of dnd or a published public homebrew spell (the subclass's picker), or the player's pick from a
 * list; how often (uses per a rest, or a cost in the item's charges), the level it is cast at, its DC and attack. */
export function SpellCard(props: CardProps) {
  const { grant, onPatch } = props;
  const { spells, failed } = useReferenceSpells();
  const choosing = grant.choose !== undefined;
  const choose = isObject(grant.choose) ? grant.choose : {};
  const from = Array.isArray(choose.from) ? choose.from.filter(isRef) : [];
  const count = typeof choose.count === "number" ? choose.count : 1;
  const spellError = errorOf(props, "spell");
  const chooseError = [from.length === 0 ? EMPTY_CHOICE : null, errorOf(props, "choose")].filter(Boolean).join(" ") || undefined;
  return (
    <>
      <ChooseToggle
        label="Гравець обирає закляття зі списку"
        on={choosing}
        onToggle={(on) =>
          on
            ? onPatch({ spell: undefined, choose: { count: 1, from: isRef(grant.spell) ? [grant.spell] : [] } })
            : onPatch({ choose: undefined, spell: from[0] })
        }
      />
      {choosing ? (
        <>
          <BoundedIntField
            label="Скільки заклять обирає гравець"
            bound="Кількість на вибір"
            min={1}
            max={Math.max(1, Math.min(10, from.length || 10))}
            nullable={false}
            value={count}
            onChange={(next) => next !== null && onPatch({ choose: { count: next, from } })}
          />
          <span className="app-required">
            <span className="vo-label">Закляття на вибір</span>
          </span>
          {from.length > 0 ? (
            <ul className="vo-tags" aria-label="Закляття на вибір">
              {from.map((spell) => (
                <PickedSpell
                  key={"name_en" in spell ? `dnd:${spell.name_en}` : `hb:${spell.homebrew}`}
                  spell={spell}
                  spells={spells}
                  removeLabel={(name) => `Прибрати «${name}» з вибору`}
                  onRemove={() => {
                    const rest = from.filter((other) => !sameRef(other, spell));
                    onPatch({ choose: { count: Math.min(count, Math.max(1, rest.length)), from: rest } });
                  }}
                />
              ))}
            </ul>
          ) : null}
          {chooseError ? <p className="vo-error">{chooseError}</p> : null}
          <SpellSearch
            label="Додати закляття до вибору"
            resultsLabel="Знайдені закляття для вибору"
            picked={from}
            spells={spells}
            bookFailed={failed}
            onPick={(ref) => onPatch({ choose: { count, from: [...from, ref] } })}
          />
        </>
      ) : isRef(grant.spell) ? (
        <div className="vo-field">
          <span className="vo-label">Закляття</span>
          <ul className="vo-tags" aria-label="Закляття">
            <PickedSpell spell={grant.spell} spells={spells} removeLabel={(name) => `Прибрати закляття «${name}»`} onRemove={() => onPatch({ spell: undefined })} />
          </ul>
          {spellError ? <p className="vo-error">{spellError}</p> : null}
        </div>
      ) : (
        <>
          <SpellSearch label="Знайти закляття" resultsLabel="Знайдені закляття" picked={[]} spells={spells} bookFailed={failed} onPick={(spell) => onPatch({ spell })} />
          {spellError ? <p className="vo-error">{spellError}</p> : null}
        </>
      )}
      <UsesFields {...props} allowCharges freeLabel="як звичайне закляття (комірками)" />
      <BoundedIntField
        label="Рівень накладання"
        note="необов'язково"
        hint="Порожньо — рівень самого закляття; 0 — замовляння."
        bound="Рівень накладання"
        min={0}
        max={9}
        value={typeof grant.cast_level === "number" ? grant.cast_level : null}
        error={errorOf(props, "cast_level")}
        onChange={(castLevel) => onPatch({ cast_level: castLevel ?? undefined })}
      />
      <OwnOrNumber label="КС рятівного кидка" min={1} max={30} start={13} value={grant.dc} error={errorOf(props, "dc")} onChange={(dc) => onPatch({ dc })} />
      <OwnOrNumber label="Бонус атаки закляттям" min={-5} max={20} start={5} value={grant.attack} error={errorOf(props, "attack")} onChange={(attack) => onPatch({ attack })} />
      <div className="vo-cluster app-flags">
        <BoolField
          label="Завжди підготовлене"
          value={grant.always_prepared === true}
          error={errorOf(props, "always_prepared")}
          onChange={(on) => onPatch({ always_prepared: on ? true : undefined })}
        />
        <BoolField
          label="Витрачає комірку"
          value={grant.consumes_slot === true}
          error={errorOf(props, "consumes_slot")}
          onChange={(on) => onPatch({ consumes_slot: on ? true : undefined })}
        />
      </div>
    </>
  );
}
