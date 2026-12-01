import { Field } from "../../../brand";
import { BoundedIntField } from "../fields";
import { type CardProps, errorOf, KeySelect } from "./controls";
import { optionsOf } from "../../effects/useReferenceKeys";

const MOVEMENTS = [
  { value: "walk", label: "ходьба" },
  { value: "fly", label: "політ" },
  { value: "swim", label: "плавання" },
  { value: "climb", label: "лазіння" },
  { value: "burrow", label: "риття" },
];
const SENSES = [
  { value: "darkvision", label: "темний зір" },
  { value: "blindsight", label: "сліпе чуття" },
  { value: "tremorsense", label: "відчуття вібрацій" },
  { value: "truesight", label: "істинний зір" },
];
const SPEED_MODES = [
  { value: "bonus", label: "додати (+10 фт)" },
  { value: "set", label: "встановити (щонайменше стільки)" },
  { value: "equal_walk", label: "дорівнює швидкості ходьби" },
];
const SENSE_MODES = [
  { value: "set", label: "щонайменше стільки (береться більше)" },
  { value: "bonus", label: "додати до чуття, яке вже є" },
];

/** `speed` (a movement: +N ft, set to N, equal to walking) or `sense` (darkvision and the like, a range in feet). */
export function MovementCard(props: CardProps) {
  const { grant, onPatch, keys } = props;
  if (grant.type === "sense") {
    const range = typeof grant.range === "number" ? grant.range : null;
    return (
      <>
        <KeySelect
          label="Чуття"
          options={keys ? optionsOf(keys.senses) : SENSES}
          value={grant.sense}
          required
          error={errorOf(props, "sense")}
          onChange={(sense) => onPatch({ sense })}
        />
        <div className="app-feature-uses">
          <BoundedIntField
            label="Дальність, фт"
            bound="Дальність чуття"
            hint="У футах, як у книзі: 60. Кратне 5."
            min={5}
            max={300}
            nullable={false}
            required
            value={range}
            error={(range !== null && range % 5 !== 0 ? "Дальність має бути кратною 5" : undefined) ?? errorOf(props, "range")}
            onChange={(next) => next !== null && onPatch({ range: next })}
          />
          <Field
            as="select"
            label="Як діє"
            options={SENSE_MODES}
            value={grant.mode === "bonus" ? "bonus" : "set"}
            error={errorOf(props, "mode")}
            onChange={(event) => onPatch({ mode: event.target.value === "bonus" ? "bonus" : undefined })}
          />
        </div>
      </>
    );
  }
  const mode = typeof grant.mode === "string" ? grant.mode : "bonus";
  return (
    <>
      <KeySelect
        label="Рух"
        options={keys ? optionsOf(keys.movements) : MOVEMENTS}
        value={grant.movement}
        required
        error={errorOf(props, "movement")}
        onChange={(movement) => onPatch({ movement })}
      />
      <div className="app-feature-uses">
        <Field
          as="select"
          label="Що робить"
          options={SPEED_MODES}
          value={mode}
          error={errorOf(props, "mode")}
          onChange={(event) => {
            const next = event.target.value;
            if (next === "equal_walk") onPatch({ mode: next, value: undefined });
            else onPatch({ mode: next, value: typeof grant.value === "number" ? Math.max(next === "set" ? 0 : -120, grant.value) : next === "set" ? 30 : 10 });
          }}
        />
        {mode !== "equal_walk" ? (
          <BoundedIntField
            label="Фути"
            bound="Швидкість"
            hint="У футах, як у книзі."
            min={mode === "set" ? 0 : -120}
            max={120}
            nullable={false}
            required
            value={typeof grant.value === "number" ? grant.value : null}
            error={errorOf(props, "value")}
            onChange={(value) => value !== null && onPatch({ value })}
          />
        ) : null}
      </div>
    </>
  );
}
