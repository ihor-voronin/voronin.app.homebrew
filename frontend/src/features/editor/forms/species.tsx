import { useState } from "react";

import { ApiError, getVersion } from "../../../api/client";
import { Button, Tag } from "../../../brand";
import { AbilityChips } from "../AbilityChips";
import { dataOf, errorAt, type FormProps, mechanicsOf } from "../draft";
import { featuresOf, FeatureList } from "../FeatureList";
import { AbilityIncreasesField, BoolField, BoundedIntField } from "../fields";
import { TOOL_HINT } from "../Multiclass";
import { compendiumId, useOwnPublished } from "../ownEntries";
import { RefField } from "../RefField";
import { RULES, SHORT_ABILITY, SIZE_OPTIONS } from "../rules";
import { SKILLS } from "../skills";
import { inheritFromParent, parentEntryId } from "../subspecies";
import { IntField, LowerField, mechanicsBinding, NameFields, TextBody, TextField } from "./common";

const SKILL_OPTIONS = SKILLS.map(({ key, label }) => ({ value: key, label }));
const DAMAGE_TYPES = [
  "acid",
  "bludgeoning",
  "cold",
  "fire",
  "force",
  "lightning",
  "necrotic",
  "piercing",
  "poison",
  "psychic",
  "radiant",
  "slashing",
  "thunder",
];

interface Choice {
  count: number;
  amount: number;
  from: string[];
}

/**
 * A species or a subspecies. Size, speed and the fixed ability increases live twice in the records (the compendium
 * `data` and the mechanics) and are written from one field each, so the two never disagree (P3.3). A subspecies of the
 * author's own species can take the parent's fields (P3.2): dnd-sheet reads a subspecies record alone.
 */
export function SpeciesForm(props: FormProps) {
  const { draft, onChange } = props;
  const mech = mechanicsBinding(props);
  const data = dataOf(draft);
  const mechanics = mechanicsOf(draft);
  const own = useOwnPublished("species");
  const [copied, setCopied] = useState<string | null>(null);
  const [copying, setCopying] = useState(false);

  /** One value to `data.<key>` and its mirror in the mechanics. */
  const both = (key: string, dataValue: unknown, mechanicsValue: unknown) =>
    onChange({ ...draft, data: { ...data, [key]: dataValue }, mechanics: { ...mechanics, [key]: mechanicsValue } });

  const subraceOf = typeof data.subrace_of === "string" ? data.subrace_of : null;
  const parentId = parentEntryId(subraceOf);
  const parent = own.find((entry) => entry.id === parentId) ?? null;

  async function takeParent() {
    if (!parent) return;
    setCopying(true);
    setCopied(null);
    try {
      const version = await getVersion(parent.id, parent.latest_version);
      onChange(inheritFromParent(draft, version));
      setCopied(`Поля взято з «${parent.name_uk}». Змініть те, чим підвид відрізняється.`);
    } catch (error) {
      setCopied(error instanceof ApiError ? `Не вдалося взяти поля: ${error.title}.` : "Не вдалося взяти поля.");
    } finally {
      setCopying(false);
    }
  }

  const increases = (data.ability_increases ?? null) as Record<string, number | null> | null;
  function setIncreases(value: Record<string, number | null>) {
    const fixed = Object.fromEntries(
      Object.entries(value)
        .filter(([, score]) => typeof score === "number" && score !== 0)
        .map(([key, score]) => [SHORT_ABILITY[key], score]),
    );
    onChange({
      ...draft,
      data: { ...data, ability_increases: value },
      mechanics: { ...mechanics, ability_fixed: fixed },
    });
  }

  const rawChoice = mechanics.ability_choice as Partial<Choice> | null | undefined;
  const choice: Choice | null = rawChoice
    ? { count: rawChoice.count ?? 1, amount: rawChoice.amount ?? 1, from: rawChoice.from ?? [] }
    : null;
  const setChoice = (patch: Partial<Choice>) => mech.set("ability_choice")({ ...choice!, ...patch });

  const size = typeof data.size === "string" ? data.size : null;
  const speed = typeof data.speed === "number" ? data.speed : null;

  return (
    <>
      <NameFields {...props} />
      <TextBody {...props} label="Опис виду" hint="Який вигляд мають, де живуть. Риси додайте нижче: вони стануть розділами картки." />

      <RefField
        label="Основний вид"
        hint="Лише для підвиду: англійська назва виду з книги (dwarf) або ваш опублікований вид зі списку."
        options={own.map((entry) => ({ value: compendiumId(entry), label: entry.name_uk }))}
        describe={(value) => {
          const mine = own.find((entry) => compendiumId(entry) === value);
          return mine ? `Ваш вид «${mine.name_uk}».` : null;
        }}
        value={subraceOf}
        onChange={(value) => {
          setCopied(null);
          both("subrace_of", value, value);
        }}
        error={mech.err("subrace_of")}
      />
      {subraceOf ? (
        <div className="vo-stack app-parent">
          <p className="vo-hint">
            Лист персонажа читає підвид сам по собі, тож у ньому мають бути всі поля основного виду, не лише відмінності.
          </p>
          {parent ? (
            <div className="vo-actions">
              <Button type="button" variant="secondary" className="vo-btn-sm" onClick={() => void takeParent()} aria-busy={copying || undefined}>
                Взяти поля з основного виду
              </Button>
            </div>
          ) : null}
          {copied ? (
            <p className="vo-hint" role="status">
              {copied}
            </p>
          ) : null}
        </div>
      ) : null}

      <h2 className="vo-h3 app-form-section">Основа</h2>
      <TextField
        label="Розмір"
        required
        options={SIZE_OPTIONS}
        value={size}
        onChange={(value) => both("size", value, value === null ? [] : [value])}
        error={mech.err("size") ?? errorOf(props, "data.size")}
      />
      <BoundedIntField
        label="Швидкість"
        hint="У футах, як у книзі: 30."
        required
        min={RULES.speed.min}
        max={RULES.speed.max}
        value={speed}
        onChange={(value) => both("speed", value, value)}
        error={errorOf(props, "data.speed") ?? mech.err("speed")}
      />
      <AbilityIncreasesField
        label="Бонуси характеристик"
        hint="Сталі бонуси виду. Порожнє — без бонусу."
        value={increases}
        onChange={setIncreases}
        error={errorOf(props, "data.ability_increases") ?? mech.err("ability_fixed")}
      />
      <BoolField
        label="Ще бонус на вибір"
        hint="Як у напівельфа: +1 до двох характеристик на вибір гравця."
        value={choice !== null}
        onChange={(on) => mech.set("ability_choice")(on ? { count: 1, amount: 1, from: [] } : null)}
        error={mech.err("ability_choice")}
      />
      {choice ? (
        <fieldset className="vo-fieldset vo-stack app-subform">
          <legend className="vo-label">Бонус на вибір</legend>
          <BoundedIntField
            label="Скільки характеристик"
            min={1}
            max={RULES.abilities.length}
            nullable={false}
            value={choice.count}
            onChange={(count) => count !== null && setChoice({ count })}
          />
          <BoundedIntField
            label="На скільки кожна"
            min={1}
            max={2}
            nullable={false}
            value={choice.amount}
            onChange={(amount) => amount !== null && setChoice({ amount })}
          />
          <AbilityChips label="З яких характеристик" value={choice.from} onChange={(from) => setChoice({ from })} />
        </fieldset>
      ) : null}
      <BoundedIntField
        label="Темнозір"
        hint="У футах; 0 — без темнозору."
        min={RULES.darkvision.min}
        max={RULES.darkvision.max}
        nullable={false}
        value={typeof mechanics.darkvision === "number" ? mechanics.darkvision : 0}
        onChange={(value) => value !== null && mech.set("darkvision")(value)}
        error={mech.err("darkvision")}
      />
      <LowerField label="Опори" hint="Типи шкоди англійською: fire, poison." suggestions={DAMAGE_TYPES} {...mech.lower("resistances")} />

      <h2 className="vo-h3 app-form-section">Володіння й мови</h2>
      <LowerField label="Мови" hint="Англійською: common, elvish. Кілька через кому." {...mech.lower("languages")} />
      <IntField label="Мов на вибір" min={0} max={4} {...mech.int("languages_any_standard")} />
      <LowerField label="Навички" hint="Володіння навичками, які дає вид." options={SKILL_OPTIONS} {...mech.lower("skill_proficiencies")} />
      <IntField label="Навичок на вибір" min={0} max={4} {...mech.int("skill_any")} />
      <LowerField label="Зброя" hint="Англійською, як у довіднику: longsword, light hammer." {...mech.lower("weapon_proficiencies")} />
      <LowerField label="Інструменти" hint={TOOL_HINT} {...mech.lower("tool_proficiencies")} />

      <FeatureList
        value={featuresOf(draft)}
        onChange={(next) => onChange({ ...draft, features: next })}
        hint="Риси виду: подих, вроджена магія, витривалість. Обмежені лист рахуватиме за відпочинками."
      />

      <section className="app-later" aria-label="Пізніше">
        <p className="vo-hint">
          <Tag tone="quiet">Пізніше</Tag> Вроджені замовляння й закляття виду з&apos;являться в наступних версіях редактора.
          Поки що опишіть їх у тексті риси.
        </p>
      </section>
    </>
  );
}

const errorOf = ({ errors }: FormProps, path: string) => errorAt(errors, path);
