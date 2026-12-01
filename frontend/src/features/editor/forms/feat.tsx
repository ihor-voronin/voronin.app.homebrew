import type { FormProps } from "../draft";
import { RecordEffects } from "../effects/RecordEffects";
import { dataBinding, NameFields, TextBody, TextField } from "./common";

export function FeatForm(props: FormProps) {
  const data = dataBinding(props);
  return (
    <>
      <NameFields {...props} />
      <TextField label="Передумова" note="необов'язково" hint="Наприклад: Сила 13 або вміння накладати закляття." {...data.text("prerequisite")} />
      <TextBody {...props} hint="Що риса дає персонажу." />
      <RecordEffects {...props} category="feat" />
    </>
  );
}
