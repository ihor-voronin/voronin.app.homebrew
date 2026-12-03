import { useId, useRef, useState } from "react";

import type { Draft } from "../../api/client";
import { Button, Field } from "../../brand";
import { errorAt, type Errors } from "./draft";
import { EffectsBlock } from "./effects/EffectsBlock";
import { type Effects, effectsOf, idsOf } from "../effects/model";
import { BoolField, BoundedIntField, limited } from "./fields";
import { MAX_NAME, MAX_TEXT } from "./limits";
import { RULES } from "./rules";

/** How many uses grow with the character (the server's `USES_SCALING`): the sheet counts at least 1. */
export const USES_SCALING = [
  { value: "proficiency_bonus", label: "бонус майстерності" },
  { value: "str_mod", label: "модифікатор Сили" },
  { value: "dex_mod", label: "модифікатор Спритності" },
  { value: "con_mod", label: "модифікатор Статури" },
  { value: "int_mod", label: "модифікатор Інтелекту" },
  { value: "wis_mod", label: "модифікатор Мудрості" },
  { value: "cha_mod", label: "модифікатор Харизми" },
] as const;
export type UsesScaling = (typeof USES_SCALING)[number]["value"];

/** One feature of a class, subclass or species, as the server's `Feature`: `uses` is per short or long rest, `count`
 * a number from 1 or a scaling (`USES_SCALING`); `effects`, when it grants anything the sheet applies (from its level). */
export interface Feature {
  name: string;
  level: number;
  text_uk: string;
  uses: { count: number | UsesScaling; per: "short" | "long" } | null;
  effects?: Effects;
}

const NEW_NAME = "Нове вміння";
/** «Скільки разів»: a fixed number (then the number field) or a scaling. */
const FIXED = "number";
const COUNT_OPTIONS = [{ value: FIXED, label: "стале число" }, ...USES_SCALING];
const isScaling = (value: string): value is UsesScaling => USES_SCALING.some((option) => option.value === value);
const REST_OPTIONS = [
  { value: "short", label: "Короткого відпочинку" },
  { value: "long", label: "Тривалого відпочинку" },
];

/** The draft's `features` as they are, or an empty list. */
export function featuresOf(draft: Draft): Feature[] {
  return Array.isArray(draft.features) ? (draft.features as Feature[]) : [];
}

/** The name of a feature. The server refuses a feature without one, so a blank name is never given: the field says
 * so and gets the last name back when it is left. `error`: the server's problem with the name. */
function NameInput({ value, onChange, error }: { value: string; onChange: (value: string) => void; error?: string }) {
  const [raw, setRaw] = useState(value);
  const [seen, setSeen] = useState(value);
  if (value !== seen) {
    setSeen(value);
    setRaw(value);
  }
  return (
    <Field
      label="Назва вміння"
      value={raw}
      {...limited(raw, MAX_NAME, undefined, raw.trim() ? error : "Вміння без назви не збережеться.")}
      onChange={(event) => {
        setRaw(event.target.value);
        if (event.target.value.trim()) {
          setSeen(event.target.value);
          onChange(event.target.value);
        }
      }}
      onBlur={() => setRaw(value)}
    />
  );
}

export interface FeatureListProps {
  value: Feature[];
  onChange: (value: Feature[]) => void;
  /** The level a new feature starts at (a subclass's own level); otherwise the last feature's level, or 1. */
  firstLevel?: number | null;
  hint?: string;
  /** The server's problems by path: a feature's name, text and effects show theirs (`features.<i>.name`,
   * `features.<i>.text_uk`, `features.<i>.effects…`). */
  errors?: Errors;
  /** Where the sheet says a feature's effects come from: «від підкласу «X»». */
  source?: string;
  /** The ids of the record's own block (a species' `data.effects`): an id is unique in the whole record. */
  takenIds?: string[];
}

/** The leveled features: name, level, text and, if the feature is limited, how many uses (a number, the proficiency
 * bonus or an ability modifier) per short or long rest. The sheet tracks the uses (`data.homebrew.features` of the published record). */
export function FeatureList({ value, onChange, firstLevel, hint, errors = {}, source = "від уміння", takenIds = [] }: FeatureListProps) {
  const change = (index: number, patch: Partial<Feature>) =>
    onChange(value.map((feature, at) => (at === index ? { ...feature, ...patch } : feature)));
  /** A feature's effects; `null` takes the key out (a feature without effects stays as it was stored). */
  const setEffects = (index: number, effects: Effects | null) =>
    onChange(
      value.map((feature, at) => {
        if (at !== index) return feature;
        const { effects: _old, ...rest } = feature;
        return effects ? { ...rest, effects } : rest;
      }),
    );
  /** The ids of the other features' effects and of the record's own block: an id is unique in the whole record. */
  const idsBesides = (index: number) => [
    ...takenIds,
    ...value.flatMap((feature, at) => (at === index ? [] : idsOf(effectsOf(feature.effects)))),
  ];
  const titleId = useId();
  // The features have no id: each fieldset keeps a key of its own across removals (a card's typed text and focus stay
  // with its feature). A list changed from outside (a restored draft) gets new keys.
  const counter = useRef(0);
  const fresh = (n: number) => Array.from({ length: n }, () => (counter.current += 1));
  const [keys, setKeys] = useState<number[]>(() => fresh(value.length));
  if (keys.length !== value.length) setKeys(fresh(value.length));
  const nextLevel = value.length > 0 ? value[value.length - 1].level : (firstLevel ?? 1);

  return (
    <section className="vo-stack app-features" aria-labelledby={titleId}>
      <h2 className="vo-h3 app-form-section" id={titleId}>
        Вміння
      </h2>
      {hint ? <p className="vo-hint">{hint}</p> : null}
      {value.map((feature, index) => (
        <fieldset key={keys[index] ?? `new-${index}`} className="vo-fieldset app-feature">
          <legend className="vo-label">Вміння {index + 1}</legend>
          <div className="app-feature-head">
            <NameInput
              value={feature.name}
              onChange={(name) => change(index, { name })}
              error={errorAt(errors, `features.${index}.name`)}
            />
            <BoundedIntField
              label="Рівень"
              bound="Рівень уміння"
              min={1}
              max={RULES.levels}
              nullable={false}
              value={feature.level}
              onChange={(level) => level !== null && change(index, { level })}
            />
          </div>
          <Field
            as="textarea"
            rows={4}
            label="Опис"
            value={feature.text_uk}
            {...limited(feature.text_uk, MAX_TEXT, undefined, errorAt(errors, `features.${index}.text_uk`))}
            onChange={(event) => change(index, { text_uk: event.target.value })}
          />
          <BoolField
            label="Обмежена кількість використань"
            value={feature.uses !== null}
            onChange={(on) => change(index, { uses: on ? { count: 1, per: "long" } : null })}
          />
          {feature.uses ? (
            <div className="app-feature-uses">
              <Field
                as="select"
                label="Скільки разів"
                hint="Бонус майстерності чи модифікатор росте з персонажем; лист рахує щонайменше 1."
                options={COUNT_OPTIONS}
                value={typeof feature.uses.count === "number" ? FIXED : feature.uses.count}
                onChange={(event) => {
                  const picked = event.target.value;
                  const count = isScaling(picked) ? picked : typeof feature.uses!.count === "number" ? feature.uses!.count : 1;
                  change(index, { uses: { ...feature.uses!, count } });
                }}
              />
              {typeof feature.uses.count === "number" ? (
                <BoundedIntField
                  label="Число використань"
                  bound="Кількість використань"
                  min={1}
                  max={99}
                  nullable={false}
                  value={feature.uses.count}
                  onChange={(count) => count !== null && change(index, { uses: { ...feature.uses!, count } })}
                />
              ) : null}
              <Field
                as="select"
                label="До відпочинку"
                options={REST_OPTIONS}
                value={feature.uses.per}
                onChange={(event) =>
                  change(index, { uses: { ...feature.uses!, per: event.target.value === "short" ? "short" : "long" } })
                }
              />
            </div>
          ) : null}
          <EffectsBlock
            nested
            value={effectsOf(feature.effects)}
            onChange={(effects) => setEffects(index, effects)}
            path={`features.${index}.effects`}
            errors={errors}
            source={source}
            takenIds={idsBesides(index)}
            minLevel={feature.level}
          />
          <div className="vo-actions">
            <Button
              type="button"
              variant="ghost"
              className="vo-btn-sm"
              aria-label={`Прибрати вміння «${feature.name}»`}
              onClick={() => {
                setKeys(keys.filter((_, at) => at !== index));
                onChange(value.filter((_, at) => at !== index));
              }}
            >
              Прибрати
            </Button>
          </div>
        </fieldset>
      ))}
      <div className="vo-actions">
        <Button
          type="button"
          variant="secondary"
          onClick={() => {
            setKeys([...keys, ...fresh(1)]);
            onChange([...value, { name: NEW_NAME, level: nextLevel, text_uk: "", uses: null }]);
          }}
        >
          Додати вміння
        </Button>
      </div>
    </section>
  );
}
