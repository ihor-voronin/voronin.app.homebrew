import { type ReactNode, useId, useState } from "react";

import { Field, Notice, Radio, Tag } from "../../../brand";
import { type Errors, errorAt } from "../draft";
import { dndLabel, useReferenceSpells } from "../SubclassSpells";
import { AddEffectMenu } from "./AddEffectMenu";
import { ChargesField } from "./ChargesField";
import { effectsPreview } from "./effectsPreview";
import { GrantCard, NO_ATTUNEMENT } from "./GrantCard";
import {
  type Active,
  ACTIVE_OPTIONS,
  defaultActive,
  type Effects,
  emptyEffects,
  type Grant,
  idsOf,
  isBlank,
  isObject,
  newGrant,
  nextId,
  patchEffects,
} from "./model";
import { useReferenceKeys } from "./useReferenceKeys";

const COVERAGE = [
  { value: "full", label: "усе з тексту виражено", hint: "Усе, що в тексті має число, лист застосує сам." },
  { value: "partial", label: "частково", hint: "Частина лишається текстом: каталог і лист позначать «Частково автоматично»." },
] as const;

export interface EffectsBlockProps {
  /** The block (`data.effects`, a feature's `effects`), or `null` when the entry grants nothing the sheet applies. */
  value: Effects | null;
  /** The new block; `null` when nothing is left in it (the key then leaves the draft). */
  onChange: (value: Effects | null) => void;
  /** The block's path in the draft (`data.effects`, `features.2.effects`): the server's problems under it. */
  path: string;
  errors: Errors;
  /** Where the sheet says the effects come from: «від предмета «Плащ»». */
  source: string;
  /** The ids of the record's other blocks: an id is unique in the whole record. */
  takenIds?: string[];
  /** An item's block: «Діє, коли» and «Заряди», by whether the item needs attunement. */
  item?: { attunement: boolean } | null;
  /** The lowest level a grant may start at (a feature's own level). */
  minLevel?: number;
  /** What goes above the effects (an item's base and magic bonus). */
  header?: ReactNode;
  /** A feature's block is a level deeper than a record's. */
  nested?: boolean;
}

/** «Що це дає на листі»: what the sheet applies by itself, card by card, with a preview of the sheet's rows. Optional:
 * without it the entry is «лише текст». */
export function EffectsBlock({ value, onChange, path, errors, source, takenIds = [], item = null, minLevel, header, nested }: EffectsBlockProps) {
  const titleId = useId();
  const { keys, failed } = useReferenceKeys();
  const { spells } = useReferenceSpells();
  const [focus, setFocus] = useState<number | null>(null);
  const block = value ?? emptyEffects();
  const grants = value?.grants ?? [];
  const active: Active = value?.active ?? defaultActive(item?.attunement === true);
  const context = item ? { charges: value?.charges !== undefined, attunement: item.attunement, active } : null;

  function commit(next: Effects) {
    onChange(isBlank(next) ? null : next);
  }
  const setGrants = (next: Grant[]) => commit(patchEffects(block, { grants: next }));
  const spellName = (ref: unknown) => {
    const name = isObject(ref) && typeof ref.name_en === "string" ? ref.name_en : null;
    if (name !== null) {
      const found = spells.find((spell) => spell.name_en === name);
      return found ? dndLabel(found) : name;
    }
    return isObject(ref) && typeof ref.homebrew === "string" ? `${ref.homebrew} · homebrew` : "(не обрано)";
  };
  const rows = effectsPreview(value, source, { keys, spellName });
  const whole = [errors[path], errors[`${path}.format`], errors[`${path}.grants`]].filter(Boolean).join(" ") || undefined;
  const Heading = nested ? "h3" : "h2";
  const Subheading = nested ? "h4" : "h3";
  const activeError = [item && active === "attuned" && !item.attunement ? NO_ATTUNEMENT : null, errorAt(errors, `${path}.active`)]
    .filter(Boolean)
    .join(" ");

  return (
    <section className="vo-stack app-effects" aria-labelledby={titleId}>
      <Heading className={nested ? "vo-label" : "vo-h3 app-form-section"} id={titleId}>
        Що це дає на листі
      </Heading>
      <p className="vo-hint">
        Необов&apos;язково. Що з тексту лист персонажа застосує сам, з позначкою «{source}». Умовне («у люті», «проти нежиті»)
        лист не рахує: запишіть його приміткою.
      </p>
      {failed ? (
        <Notice tone="warn" title="Списки dnd не завантажилися">
          Навички, види шкоди й зброя з&apos;являться у виборі після оновлення сторінки.
        </Notice>
      ) : null}
      {header}
      {item ? (
        <>
          <Field
            as="select"
            label="Діє, коли"
            hint={
              item.attunement
                ? "Предмет із налаштуванням діє, лише коли налаштований, у межах ліміту персонажа."
                : "Споряджено — вдягнено чи в руках; при собі — досить мати в спорядженні."
            }
            options={ACTIVE_OPTIONS}
            value={active}
            error={activeError || undefined}
            onChange={(event) => {
              const next = event.target.value as Active;
              commit(patchEffects(block, { active: next === defaultActive(item.attunement) ? undefined : next }));
            }}
          />
          <ChargesField
            value={value?.charges}
            path={`${path}.charges`}
            errors={errors}
            onChange={(charges) => commit(patchEffects(block, { charges }))}
          />
        </>
      ) : null}
      {whole ? <p className="vo-error">{whole}</p> : null}
      {grants.map((grant, index) => (
        <GrantCard
          key={`${grant.id}:${index}`}
          grant={grant}
          index={index}
          path={`${path}.grants.${index}`}
          errors={errors}
          keys={keys}
          item={context}
          minLevel={minLevel}
          autoFocus={focus === index}
          onChange={(next) => setGrants(grants.map((other, at) => (at === index ? next : other)))}
          onRemove={() => {
            setFocus(null);
            setGrants(grants.filter((_, at) => at !== index));
          }}
        />
      ))}
      <AddEffectMenu
        count={grants.length}
        onAdd={(type) => {
          const id = nextId(type, [...takenIds, ...idsOf(value)]);
          setFocus(grants.length);
          setGrants([...grants, newGrant(type, id)]);
        }}
      />
      {value && grants.length > 0 ? (
        <fieldset className="vo-fieldset">
          <legend className="vo-label">Чи все з тексту виражено ефектами</legend>
          {COVERAGE.map((option) => (
            <Radio
              key={option.value}
              name={`${titleId}-coverage`}
              label={option.label}
              hint={option.hint}
              checked={value.coverage === option.value}
              onChange={() => commit(patchEffects(block, { coverage: option.value }))}
            />
          ))}
          {errorAt(errors, `${path}.coverage`) ? <p className="vo-error">{errorAt(errors, `${path}.coverage`)}</p> : null}
        </fieldset>
      ) : null}
      {rows.length > 0 ? (
        <div className="app-effects-preview" aria-labelledby={`${titleId}-preview`}>
          <div className="vo-cluster">
            <Subheading className="vo-label" id={`${titleId}-preview`}>
              Як це буде на листі
            </Subheading>
            <Tag tone={value?.coverage === "partial" ? "warn" : "ok"}>
              {value?.coverage === "partial" ? "Частково автоматично" : "Автоматично на листі"}
            </Tag>
          </div>
          {item ? <p className="vo-hint">Діє, коли {ACTIVE_OPTIONS.find((option) => option.value === active)?.label}.</p> : null}
          <ul className="app-effects-rows">
            {rows.map((row, index) => (
              <li key={index}>{row}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
