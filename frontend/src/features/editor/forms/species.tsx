import { useQuery } from "@tanstack/react-query";
import { useId } from "react";

import { getEntry, getReferenceSpecies, getVersion } from "../../../api/client";
import { Tag } from "../../../brand";
import { AbilityChips } from "../AbilityChips";
import { dataOf, errorAt, type FormProps, mechanicsOf } from "../draft";
import { sourceLabel } from "../../effects/effectsPreview";
import { effectsOf, idsOf } from "../../effects/model";
import { RecordEffects } from "../effects/RecordEffects";
import { featuresOf, FeatureList } from "../FeatureList";
import { AbilityIncreasesField, BoolField, BoundedIntField } from "../fields";
import { TOOL_HINT } from "../Multiclass";
import { compendiumId, useOwnPublished } from "../ownEntries";
import { MAX_SHORT } from "../limits";
import { RefField } from "../RefField";
import { RULES, SHORT_ABILITY, SIZE_OPTIONS } from "../rules";
import { SKILLS } from "../skills";
import { parentEntryId, parentLines } from "../subspecies";
import { IntField, LANGUAGES_HINT, LowerField, mechanicsBinding, NameFields, TextBody, TextField } from "./common";
import { HintedLanguagePicks, OwnLanguages } from "./OwnLanguages";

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

/** The parent a subspecies names: dnd's species by its key (`GET /reference/species`) or a homebrew species (its latest
 * published version, the author's own or a public one), with the numbers the builder merges. */
function useParent(subraceOf: string | null) {
  const reference = useQuery({ queryKey: ["reference-species"], queryFn: getReferenceSpecies, staleTime: Infinity, retry: 1 });
  const parentId = parentEntryId(subraceOf);
  const homebrew = useQuery({
    queryKey: ["parent-species", parentId],
    queryFn: async () => {
      const entry = await getEntry(parentId!);
      const version = await getVersion(parentId!, entry.latest_version);
      const name = typeof version.compendium.name_uk === "string" ? version.compendium.name_uk : null;
      return { name, mechanics: version.mechanics ?? {} };
    },
    enabled: parentId !== null,
    staleTime: 60_000,
    retry: false,
  });
  const dnd = subraceOf && parentId === null ? (reference.data?.find((species) => species.key === subraceOf) ?? null) : null;
  const found = parentId
    ? (homebrew.data ?? null)
    : dnd
      ? { name: dnd.name_uk ?? dnd.name_en, mechanics: dnd as Record<string, unknown> }
      : null;
  const loading = parentId ? homebrew.isPending : subraceOf !== null && reference.isPending;
  return { reference: reference.data ?? [], parentId, found, loading, failed: parentId !== null && homebrew.isError };
}

/**
 * A species or a subspecies. Size, speed and the fixed ability increases live twice in the records (the compendium
 * `data` and the mechanics) and are written from one field each, so the two never disagree (P3.3). A subspecies says
 * only its own numbers: the builder merges the parent's at publishing (dnd's species, or a homebrew base species), and
 * the form shows the parent's beside them, read-only («від батьківського виду»).
 */
export function SpeciesForm(props: FormProps) {
  const { draft, onChange } = props;
  const mech = mechanicsBinding(props);
  const data = dataOf(draft);
  const mechanics = mechanicsOf(draft);
  const own = useOwnPublished("species");
  const parentTitle = useId();

  /** One value to `data.<key>` and its mirror in the mechanics. */
  const both = (key: string, dataValue: unknown, mechanicsValue: unknown) =>
    onChange({ ...draft, data: { ...data, [key]: dataValue }, mechanics: { ...mechanics, [key]: mechanicsValue } });

  const subraceOf = typeof data.subrace_of === "string" ? data.subrace_of : null;
  const parent = useParent(subraceOf);
  const sub = subraceOf !== null;
  const lines = parent.found ? parentLines(parent.found.mechanics) : [];
  const parentSays = (label: string) => lines.find((line) => line.label === label)?.value;
  const asParent = (label: string) => {
    const said = parentSays(label);
    return said ? `Порожнє — як у батьківського виду (${said}).` : "Порожнє — як у батьківського виду.";
  };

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
        hint="Лише для підвиду: ключ виду з книги (halfling), ваш опублікований вид зі списку або публічний вид іншого автора: впишіть його ідентифікатор homebrew/species/hb-…"
        options={[
          ...own.map((entry) => ({ value: compendiumId(entry), label: `${entry.name_uk} (ваш вид)` })),
          ...parent.reference.map((species) => ({ value: species.key, label: species.name_uk ?? species.name_en })),
        ]}
        describe={(value) => {
          const mine = own.find((entry) => compendiumId(entry) === value);
          if (mine) return `Ваш вид «${mine.name_uk}».`;
          const book = parent.reference.find((species) => species.key === value);
          if (book) return `Книжковий вид «${book.name_uk ?? book.name_en}».`;
          if (parentEntryId(value)) return parent.found?.name ? `Вид homebrew «${parent.found.name}».` : null;
          return parent.reference.length > 0 ? "Такого виду немає в книзі гравця: перевірте англійський ключ." : null;
        }}
        value={subraceOf}
        limit={MAX_SHORT}
        onChange={(value) => both("subrace_of", value, value)}
        error={mech.err("subrace_of") ?? errorOf(props, "data.subrace_of")}
      />
      {sub ? (
        <section className="vo-stack app-parent" aria-labelledby={parentTitle}>
          <h3 className="vo-label" id={parentTitle}>
            <Tag tone="quiet">від батьківського виду</Tag> {parent.found?.name ?? ""}
          </h3>
          {parent.found ? (
            <dl className="app-parent-numbers">
              {lines.map((line) => (
                <div key={line.label}>
                  <dt>{line.label}</dt>
                  <dd>{line.value}</dd>
                </div>
              ))}
            </dl>
          ) : parent.loading ? (
            <p className="vo-hint" role="status">
              Завантажуємо числа батьківського виду…
            </p>
          ) : parent.failed ? (
            <p className="vo-hint">Батьківський вид недоступний: він не опублікований або закритий для інших.</p>
          ) : null}
          <p className="vo-hint">
            Підвид успадковує ці числа. Нижче вкажіть лише те, що підвид додає чи змінює: бонуси характеристик і списки
            додаються до батьківських, темнозір діє більший, а розмір і швидкість — батьківські, якщо порожні.
          </p>
        </section>
      ) : null}

      <h2 className="vo-h3 app-form-section">Основа</h2>
      <TextField
        label="Розмір"
        required={!sub}
        hint={sub ? asParent("Розмір") : undefined}
        options={SIZE_OPTIONS}
        value={size}
        onChange={(value) => both("size", value, value === null ? [] : [value])}
        error={mech.err("size") ?? errorOf(props, "data.size")}
      />
      <BoundedIntField
        label="Швидкість"
        hint={sub ? `У футах, як у книзі: 30. ${asParent("Швидкість")}` : "У футах, як у книзі: 30."}
        required={!sub}
        min={RULES.speed.min}
        max={RULES.speed.max}
        value={speed}
        onChange={(value) => both("speed", value, value)}
        error={errorOf(props, "data.speed") ?? mech.err("speed")}
      />
      <AbilityIncreasesField
        label="Бонуси характеристик"
        hint={sub ? "Лише бонуси підвиду: вони додаються до батьківських. Порожнє — без бонусу." : "Сталі бонуси виду. Порожнє — без бонусу."}
        value={increases}
        onChange={setIncreases}
        error={errorOf(props, "data.ability_increases") ?? mech.err("ability_fixed")}
      />
      <BoolField
        label="Ще бонус на вибір"
        hint={
          sub
            ? "Як у напівельфа: +1 до двох характеристик на вибір гравця. Без свого діє бонус батьківського виду, якщо він є."
            : "Як у напівельфа: +1 до двох характеристик на вибір гравця."
        }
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
        hint={sub ? "У футах; 0 — свого немає. Діє більший: підвиду чи батьківського виду." : "У футах; 0 — без темнозору."}
        min={RULES.darkvision.min}
        max={RULES.darkvision.max}
        nullable={false}
        value={typeof mechanics.darkvision === "number" ? mechanics.darkvision : 0}
        onChange={(value) => value !== null && mech.set("darkvision")(value)}
        error={mech.err("darkvision")}
      />
      <LowerField label="Опори" hint="Типи шкоди англійською: fire, poison." suggestions={DAMAGE_TYPES} {...mech.lower("resistances")} />

      <h2 className="vo-h3 app-form-section">Володіння й мови</h2>
      {sub ? <p className="vo-hint">Лише свої: вони додаються до батьківських.</p> : null}
      <LowerField label="Мови" hint={LANGUAGES_HINT} {...mech.lower("languages")} />
      <IntField label="Мов на вибір" min={0} max={4} {...mech.int("languages_any_standard")} />
      <OwnLanguages
        value={mech.list("languages_custom")}
        onChange={mech.set("languages_custom")}
        errors={props.errors}
        path="mechanics.languages_custom"
      />
      <HintedLanguagePicks
        value={mech.list("languages_custom_any")}
        onChange={mech.set("languages_custom_any")}
        errors={props.errors}
        path="mechanics.languages_custom_any"
      />
      <LowerField label="Навички" hint="Володіння навичками, які дає вид." options={SKILL_OPTIONS} {...mech.lower("skill_proficiencies")} />
      <IntField label="Навичок на вибір" min={0} max={4} {...mech.int("skill_any")} />
      <LowerField label="Зброя" hint="Англійською, як у довіднику: longsword, light hammer." {...mech.lower("weapon_proficiencies")} />
      <LowerField label="Інструменти" hint={TOOL_HINT} {...mech.lower("tool_proficiencies")} />

      <RecordEffects
        {...props}
        category="species"
        takenIds={featuresOf(draft).flatMap((feature) => idsOf(effectsOf(feature.effects)))}
        header={
          <p className="vo-hint">
            Для рис, описаних в описі виду, а не окремим умінням: перевага на рятівні кидки, швидкість копання, мова на вибір.
            Швидкість, темний зір, опори, навички й мови з полів вище лист уже застосовує: не повторюйте їх тут.
          </p>
        }
      />

      <FeatureList
        value={featuresOf(draft)}
        onChange={(next) => onChange({ ...draft, features: next })}
        errors={props.errors}
        source={sourceLabel("species", draft.name_uk)}
        takenIds={idsOf(effectsOf(data.effects))}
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
