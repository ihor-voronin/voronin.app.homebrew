import type { FormProps } from "../draft";
import { withData, withMechanics } from "../draft";
import { SKILLS } from "../skills";
import { dataBinding, IntField, LowerField, mechanicsBinding, NameFields, TextBody, TextField } from "./common";
import { EquipmentList } from "./EquipmentList";

const SKILL_OPTIONS = SKILLS.map(({ key, label }) => ({ value: key, label }));

export function BackgroundForm(props: FormProps) {
  const { draft, onChange } = props;
  const data = dataBinding(props);
  const mech = mechanicsBinding(props);
  // The same name lives in the compendium record (`data.feature`) and in the mechanics (`feature`).
  function setFeature(value: string | null) {
    onChange(withMechanics(withData(draft, "feature", value), "feature", value));
  }
  // The sheet wants lists, never `null`, in the mechanics.
  const list = (key: string) => ({
    value: (mech.list(key) as string[]).length > 0 ? (mech.list(key) as string[]) : null,
    onChange: (value: string[] | null) => mech.set(key)(value ?? []),
    error: mech.err(key),
  });
  return (
    <>
      <NameFields {...props} />
      <TextField label="Особливість" required hint="Назва вміння передісторії, його опис пишіть у тексті нижче." {...data.text("feature")} onChange={setFeature} />
      <TextBody {...props} hint="Опис передісторії та її особливості." />
      <LowerField label="Навички" hint="Володіння навичками, які дає передісторія." options={SKILL_OPTIONS} {...list("skill_proficiencies")} />
      <IntField label="Навичок на вибір" min={0} max={4} {...mech.int("skill_any")} />
      <LowerField label="Інструменти" hint="Англійською, як у довіднику: thieves' tools, vehicles (water). Кілька через кому." {...list("tool_proficiencies")} />
      <IntField label="Інструментів на вибір" min={0} max={4} {...mech.int("tools_any")} />
      <LowerField label="Мови" hint="Англійською: elvish, dwarvish. Кілька через кому." {...list("languages")} />
      <IntField label="Мов на вибір" min={0} max={4} {...mech.int("languages_any_standard")} />
      <EquipmentList
        value={mech.list("starting_equipment")}
        onChange={mech.set("starting_equipment")}
        error={mech.err("starting_equipment")}
      />
    </>
  );
}
