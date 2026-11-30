import { SCHOOLS } from "../../card/facts";
import type { FormProps } from "../draft";
import { BoolField, dataBinding, IntField, LowerField, NameFields, TextBody, TextField } from "./common";

const SCHOOL_OPTIONS = Object.entries(SCHOOLS).map(([value, label]) => ({ value, label }));

/** The class lists of the 2014 handbook: the keys are the sheet's, the labels the card's. */
const CASTERS = [
  { value: "bard", label: "Бард" },
  { value: "cleric", label: "Жрець" },
  { value: "druid", label: "Друїд" },
  { value: "paladin", label: "Паладин" },
  { value: "ranger", label: "Рейнджер" },
  { value: "sorcerer", label: "Чародій" },
  { value: "warlock", label: "Чаклун" },
  { value: "wizard", label: "Маг" },
];

export function SpellForm(props: FormProps) {
  const data = dataBinding(props);
  return (
    <>
      <NameFields {...props} />
      <IntField label="Рівень" hint="0 — замовляння." min={0} max={9} required {...data.int("level")} />
      <TextField label="Школа" required options={SCHOOL_OPTIONS} {...data.text("school")} />
      <TextField label="Час накладання" hint="Наприклад: 1 дія, 1 бонусна дія, 1 хвилина." {...data.text("casting_time")} />
      <TextField label="Дистанція" hint="Наприклад: 18 метрів, на дотик, на себе." {...data.text("range")} />
      <TextField label="Компоненти" hint="Наприклад: V, S, M (мідний дріт)." {...data.text("components")} />
      <TextField label="Тривалість" hint="Наприклад: миттєва, до 1 хвилини." {...data.text("duration")} />
      <div className="vo-cluster app-flags">
        <BoolField label="Ритуал" {...data.bool("ritual")} />
        <BoolField label="Концентрація" {...data.bool("concentration")} />
      </div>
      <LowerField label="Класи" hint="Кому закляття у списку." options={CASTERS} {...data.list("classes")} />
      <TextBody {...props} hint="Що закляття робить: так, як у книзі." />
      <TextField label="На вищих рівнях" note="необов'язково" multiline {...data.text("at_higher_levels")} />
    </>
  );
}
