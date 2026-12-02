import type { FormProps } from "../draft";
import { withData, withMechanics } from "../draft";
import { RecordEffects } from "../effects/RecordEffects";
import { SKILLS } from "../skills";
import { dataBinding, IntField, LANGUAGES_HINT, LowerField, mechanicsBinding, NameFields, TextBody, TextField } from "./common";
import { EquipmentList } from "./EquipmentList";
import { HintedLanguagePicks, OwnLanguages } from "./OwnLanguages";

const SKILL_OPTIONS = SKILLS.map(({ key, label }) => ({ value: key, label }));

export function BackgroundForm(props: FormProps) {
  const { draft, onChange } = props;
  const data = dataBinding(props);
  const mech = mechanicsBinding(props);
  // The same name lives in the compendium record (`data.feature`) and in the mechanics (`feature`).
  function setFeature(value: string | null) {
    onChange(withMechanics(withData(draft, "feature", value), "feature", value));
  }
  const list = mech.lower;
  return (
    <>
      <NameFields {...props} />
      <TextField label="Особливість" hint="Назва вміння передісторії, його опис пишіть у тексті нижче." {...data.text("feature")} onChange={setFeature} />
      <TextBody {...props} hint="Опис передісторії та її особливості." />
      <LowerField label="Навички" hint="Володіння навичками, які дає передісторія." options={SKILL_OPTIONS} {...list("skill_proficiencies")} />
      <IntField label="Навичок на вибір" min={0} max={4} {...mech.int("skill_any")} />
      <LowerField label="Інструменти" hint="Англійською, як у довіднику: thieves' tools, vehicles (water). Кілька через кому." {...list("tool_proficiencies")} />
      <IntField label="Інструментів на вибір" min={0} max={4} {...mech.int("tools_any")} />
      <LowerField label="Мови" hint={LANGUAGES_HINT} {...list("languages")} />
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
      <EquipmentList
        value={mech.list("starting_equipment")}
        onChange={mech.set("starting_equipment")}
        errors={props.errors}
      />
      <RecordEffects {...props} category="background" />
    </>
  );
}
