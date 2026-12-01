import { type ComponentType, useEffect, useRef, useState } from "react";

import { Button, Field } from "../../../brand";
import { errorAt } from "../draft";
import { BoundedIntField } from "../fields";
import { AbilityCard } from "./AbilityCard";
import { ActionCard } from "./ActionCard";
import { AdvantageCard } from "./AdvantageCard";
import { ArmorClassCard } from "./ArmorClassCard";
import { BonusCard } from "./BonusCard";
import { type CardProps, errorOf } from "./controls";
import { DefenseCard } from "./DefenseCard";
import { grantText } from "../../effects/effectsPreview";
import { FeatureCard } from "./FeatureCard";
import {
  type Active,
  ACTIVE_OPTIONS,
  ACTIVE_ORDER,
  type Grant,
  grantKeys,
  type GrantType,
  GROUPS,
  newGrant,
  notePlaceOf,
  patchGrant,
  TYPE_LABELS,
} from "../../effects/model";
import { MovementCard } from "./MovementCard";
import { NoteCard } from "./NoteCard";
import { ProficiencyCard } from "./ProficiencyCard";
import { SpellCard } from "./SpellCard";
import { SpellListCard } from "./SpellListCard";

const CARDS: Partial<Record<GrantType, ComponentType<CardProps>>> = {
  ability: AbilityCard,
  armor_class: ArmorClassCard,
  speed: MovementCard,
  sense: MovementCard,
  proficiency: ProficiencyCard,
  defense: DefenseCard,
  bonus: BonusCard,
  advantage: AdvantageCard,
  spell: SpellCard,
  spell_list: SpellListCard,
  action: ActionCard,
  feature: FeatureCard,
  note: NoteCard,
};

/** «Діє, коли налаштовано» without «Потрібне налаштування»: attunement is strict (decision 8). */
export const NO_ATTUNEMENT = "Діє, коли налаштовано, але предмет не потребує налаштування: увімкніть «Потрібне налаштування» або оберіть іншу умову.";
/** A weaker condition on an item that needs attunement: its effects apply only while attuned (decision 8). */
export const ONLY_ATTUNED = "Предмет потребує налаштування: його ефекти діють лише налаштованим.";

export interface GrantCardProps extends Omit<CardProps, "onPatch"> {
  index: number;
  onChange: (grant: Grant) => void;
  onRemove: () => void;
  /** A new id for a grant of `type`, unique in the record: a grant that changes its kind gets one (a player's stored
   * choice must not land on another kind of effect). */
  newId: (type: GrantType) => string;
  /** The lowest level a grant may start at (a feature's own level). */
  minLevel?: number;
  /** Just added: the focus goes to its first field. */
  autoFocus?: boolean;
}

/** The problems of the grant that no field of its card shows: of the grant as a whole, its id, a key the card does not
 * know. */
function looseErrors(grant: Grant, path: string, errors: CardProps["errors"]): string | undefined {
  const known = new Set(grantKeys(grant.type).filter((key) => key !== "id"));
  const found = Object.keys(errors).filter((key) => {
    if (key === path) return true;
    if (!key.startsWith(`${path}.`)) return false;
    return !known.has(key.slice(path.length + 1).split(".")[0]);
  });
  return found.length > 0 ? found.map((key) => errors[key]).join(" ") : undefined;
}

/** One effect: its card by type, the level and condition it applies from, a way to make a conditional effect a note,
 * and «Прибрати». */
export function GrantCard({ grant, index, onChange, onRemove, newId, path, errors, keys, item, minLevel, autoFocus }: GrantCardProps) {
  const ref = useRef<HTMLFieldSetElement>(null);
  // The level and condition are folded away until the grant has one (or a problem in them).
  const [open, setOpen] = useState(grant.level !== undefined || grant.level_max !== undefined || grant.active !== undefined);
  useEffect(() => {
    if (autoFocus) ref.current?.querySelector<HTMLElement>("input, select, textarea")?.focus();
  }, [autoFocus]);
  const onPatch = (patch: Record<string, unknown>) => onChange(patchGrant(grant, patch));
  const Card = CARDS[grant.type];
  const group = GROUPS.find((item) => item.types.includes(grant.type));
  const title = TYPE_LABELS[grant.type] ?? grant.type;
  const place = notePlaceOf(grant);
  const common = { level: grant.level, level_max: grant.level_max, active: grant.active };
  const loose = looseErrors(grant, path, errors);
  const conditionErrors = ["level", "level_max", "active"].some((key) => errorAt(errors, `${path}.${key}`));
  const narrowed = item ? ACTIVE_OPTIONS.filter((option) => ACTIVE_ORDER[option.value] > ACTIVE_ORDER[item.active]) : [];
  const attunedWithout = item !== null && grant.active === "attuned" && !item.attunement;
  const weakerThanAttuned = item !== null && item.attunement && typeof grant.active === "string" && grant.active !== "attuned";

  return (
    <fieldset ref={ref} className="vo-fieldset app-feature app-grant" data-grant={grant.id}>
      <legend className="vo-label" tabIndex={-1}>
        Ефект {index + 1}: {title}
      </legend>
      {group && group.types.length > 1 ? (
        <Field
          as="select"
          label="Вид"
          options={group.types.map((type) => ({ value: type, label: TYPE_LABELS[type] }))}
          value={grant.type}
          onChange={(event) => {
            const type = event.target.value as GrantType;
            onChange(patchGrant(newGrant(type, newId(type)), common));
          }}
        />
      ) : null}
      {Card ? (
        <Card grant={grant} onPatch={onPatch} path={path} errors={errors} keys={keys} item={item} />
      ) : (
        <p className="vo-hint">
          {grantText(grant, { keys })}. Цей вид ефекту редактор поки лише показує: його можна прибрати.
        </p>
      )}
      <details className="app-more" open={open || conditionErrors || weakerThanAttuned} onToggle={(event) => setOpen(event.currentTarget.open)}>
        <summary>З якого рівня{item ? " і коли діє" : ""}</summary>
        <div className="vo-stack">
          <div className="app-feature-uses">
            <BoundedIntField
              label="З рівня"
              note="необов'язково"
              hint={minLevel ? `Порожньо — з рівня вміння (${minLevel}).` : "Порожньо — одразу."}
              bound="Рівень"
              min={minLevel ?? 1}
              max={20}
              value={typeof grant.level === "number" ? grant.level : null}
              error={errorOf({ errors, path }, "level")}
              onChange={(level) => onPatch({ level: level ?? undefined })}
            />
            <BoundedIntField
              label="До рівня"
              note="необов'язково"
              hint="Щоб інший ефект заступив з вищого рівня."
              bound="Рівень"
              min={1}
              max={20}
              value={typeof grant.level_max === "number" ? grant.level_max : null}
              error={errorOf({ errors, path }, "level_max")}
              onChange={(levelMax) => onPatch({ level_max: levelMax ?? undefined })}
            />
          </div>
          {item?.attunement ? (
            <div className="vo-field">
              <p className="vo-hint">Діє, коли налаштовано: предмет потребує налаштування.</p>
              {weakerThanAttuned || errorOf({ errors, path }, "active") ? (
                <p className="vo-error">
                  {[weakerThanAttuned ? ONLY_ATTUNED : null, errorOf({ errors, path }, "active")].filter(Boolean).join(" ")}{" "}
                  {weakerThanAttuned ? (
                    <Button type="button" variant="link" className="vo-btn-sm" onClick={() => onPatch({ active: undefined })}>
                      Прибрати умову
                    </Button>
                  ) : null}
                </p>
              ) : null}
            </div>
          ) : item ? (
            <Field
              as="select"
              label="Діє, коли"
              hint="Ефект може лише звузити умову предмета."
              options={[
                { value: "", label: `як предмет (${ACTIVE_OPTIONS.find((option) => option.value === item.active)?.label})` },
                ...narrowed,
              ]}
              value={typeof grant.active === "string" ? grant.active : ""}
              error={[attunedWithout ? NO_ATTUNEMENT : null, errorOf({ errors, path }, "active")].filter(Boolean).join(" ") || undefined}
              onChange={(event) => onPatch({ active: (event.target.value as Active) || undefined })}
            />
          ) : null}
        </div>
      </details>
      {loose ? <p className="vo-error">{loose}</p> : null}
      <div className="vo-actions">
        {place ? (
          <Button
            type="button"
            variant="ghost"
            className="vo-btn-sm"
            title="Лист не рахує умовні ефекти («у люті», «проти нежиті»): їх записують приміткою біля числа."
            onClick={() =>
              onChange(patchGrant({ id: newId("note"), type: "note" }, { ...common, place, text: `${grantText(grant, { keys })}, коли ` }))
            }
          >
            Діє лише за умови — у примітку
          </Button>
        ) : null}
        <Button type="button" variant="ghost" className="vo-btn-sm" aria-label={`Прибрати ефект ${index + 1}: ${title}`} onClick={onRemove}>
          Прибрати
        </Button>
      </div>
    </fieldset>
  );
}
