import type { FormProps } from "../draft";
import { RecordEffects } from "../effects/RecordEffects";
import { dataBinding, LowerField, NameFields, TextBody, TextField } from "./common";

/** Kinds of optional class features, as the compendium names them. */
const TYPES = [
  "eldritch invocation",
  "fighting style",
  "maneuver",
  "metamagic",
  "infusion",
  "rune",
  "pact boon",
  "elemental discipline",
];

export function OptionalFeatureForm(props: FormProps) {
  const data = dataBinding(props);
  return (
    <>
      <NameFields {...props} />
      <LowerField
        label="Різновид"
        hint="Слова англійською, як у довіднику: eldritch invocation, maneuver, fighting style… Кілька через кому."
        suggestions={TYPES}
        {...data.list("feature_type")}
      />
      <TextField label="Передумова" note="необов'язково" hint="Наприклад: рівень чаклуна 5." {...data.text("prerequisite")} />
      <TextBody {...props} hint="Що дає ця додаткова риса." />
      <RecordEffects {...props} category="optionalfeature" />
    </>
  );
}
