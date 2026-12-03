import { Tag } from "../../../brand";
import { AbilityChips } from "../AbilityChips";
import { type FormProps, mechanicsOf } from "../draft";
import { sourceLabel } from "../../effects/effectsPreview";
import { featuresOf, FeatureList } from "../FeatureList";
import { BoundedIntField } from "../fields";
import { ARMOR_OPTIONS, Multiclass, TOOL_HINT, WEAPON_HINT, WEAPON_WORDS } from "../Multiclass";
import { MAX_SHORT } from "../limits";
import { RULES } from "../rules";
import { SkillChoices } from "../SkillChoices";
import { SKILLS } from "../skills";
import { Spellcasting } from "../Spellcasting";
import { LowerField, mechanicsBinding, NameFields, TextBody, TextField } from "./common";
import { EquipmentList } from "./EquipmentList";

const HIT_DICE = [6, 8, 10, 12].map((size) => ({ value: String(size), label: `к${size}` }));

/**
 * A class: one field per required field of the class mechanics (dnd-sheet `files.class.required`), so a published class
 * is read by the character wizard like a book class. The builder adds the slot tables (by caster type) and the feature
 * list; `optional_features` and `subclass_spells` stay `{}` in stage 1.
 */
export function ClassForm(props: FormProps) {
  const { draft, onChange } = props;
  const mech = mechanicsBinding(props);
  const mechanics = mechanicsOf(draft);
  const features = featuresOf(draft);
  const hitDie = typeof mechanics.hit_die === "number" ? String(mechanics.hit_die) : null;

  return (
    <>
      <NameFields {...props} />
      <TextBody {...props} label="Опис класу" hint="Хто вони й чим живуть. Вміння додайте нижче: вони стануть розділами картки." />

      <h2 className="vo-h3 app-form-section">Основа</h2>
      <TextField
        label="Кістка хітів"
        required
        options={HIT_DICE}
        value={hitDie}
        onChange={(value) => mech.set("hit_die")(value === null ? null : Number(value))}
        error={mech.err("hit_die")}
      />
      <AbilityChips
        label="Рятівні кидки"
        required
        max={2}
        hint="Рівно дві характеристики."
        value={mech.list("saving_throws") as string[]}
        onChange={mech.set("saving_throws")}
        error={mech.err("saving_throws")}
      />
      <SkillChoices value={mech.list("skill_choices")} onChange={mech.set("skill_choices")} error={mech.err("skill_choices")} />
      <BoundedIntField
        label="Навичок на вибір з усіх"
        hint="Як у барда: будь-які навички, не зі списку."
        min={0}
        max={SKILLS.length}
        value={typeof mechanics.skill_any === "number" ? mechanics.skill_any : 0}
        onChange={(value) => mech.set("skill_any")(value ?? 0)}
        error={mech.err("skill_any")}
      />
      <fieldset className="vo-fieldset vo-stack app-subform">
        <legend className="vo-h3 app-form-section">Володіння</legend>
        <LowerField label="Обладунки" options={ARMOR_OPTIONS} {...mech.lower("armor_training")} />
        <LowerField label="Зброя" hint={WEAPON_HINT} suggestions={WEAPON_WORDS} {...mech.lower("weapon_training")} />
        <LowerField label="Інструменти" hint={TOOL_HINT} {...mech.lower("tool_training")} />
      </fieldset>

      <Spellcasting mechanics={mechanics} onPatch={mech.patch} features={features} err={mech.err} />

      <h2 className="vo-h3 app-form-section">Підкласи</h2>
      <TextField
        label="Назва підкласів"
        hint="Як «Священна клятва» у паладина: так лист назве вибір підкласу."
        value={typeof mechanics.subclass_title === "string" ? mechanics.subclass_title : null}
        limit={MAX_SHORT}
        onChange={mech.set("subclass_title")}
        error={mech.err("subclass_title")}
      />
      <BoundedIntField
        label="Рівень підкласу"
        hint="На якому рівні гравець обирає підклас."
        min={1}
        max={RULES.levels}
        {...mech.int("subclass_level")}
      />

      <Multiclass
        requirements={mech.list("multiclass_requirements")}
        gained={mechanics.multiclass_gained}
        onRequirements={mech.set("multiclass_requirements")}
        onGained={mech.set("multiclass_gained")}
        error={mech.err("multiclass_requirements") ?? mech.err("multiclass_gained")}
      />

      <EquipmentList value={mech.list("starting_equipment")} onChange={mech.set("starting_equipment")} errors={props.errors} />

      <FeatureList
        value={features}
        onChange={(next) => onChange({ ...draft, features: next })}
        errors={props.errors}
        source={sourceLabel("class", draft.name_uk)}
        hint="Що клас дає на кожному рівні. Обмежені вміння лист рахуватиме за відпочинками."
      />

      <section className="app-later" aria-label="Пізніше">
        <p className="vo-hint">
          <Tag tone="quiet">Пізніше</Tag> Вибір із додаткових рис (як прийоми воїна чи виклики чаклуна) і списки заклять
          підкласів з&apos;являться в наступних версіях редактора. Поки що опишіть їх у тексті вмінь.
        </p>
      </section>
    </>
  );
}
