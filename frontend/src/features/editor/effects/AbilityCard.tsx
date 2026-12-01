import { Field } from "../../../brand";
import { BoundedIntField } from "../fields";
import { abilityOptions, type CardProps, ChooseFields, ChooseToggle, errorOf, KeySelect } from "./controls";
import { isObject } from "../../effects/model";

const MODES = [
  { value: "bonus", label: "додати до значення" },
  { value: "set", label: "встановити значення (як рукавиці сили велетня)" },
  { value: "max", label: "підняти максимум (стеля понад 20)" },
];

/** `ability`: +N to an ability (up to a cap), set it to N, or raise its maximum; the ability fixed or the player's. */
export function AbilityCard(props: CardProps) {
  const { grant, onPatch, keys } = props;
  const options = abilityOptions(keys);
  const choosing = grant.choose !== undefined;
  const mode = typeof grant.mode === "string" ? grant.mode : "bonus";
  return (
    <>
      <ChooseToggle
        label="Гравець обирає характеристику"
        on={choosing}
        onToggle={(on) =>
          on
            ? onPatch({ ability: undefined, choose: { count: 1, from: typeof grant.ability === "string" ? [grant.ability] : "any" } })
            : onPatch({
                choose: undefined,
                ability: isObject(grant.choose) && Array.isArray(grant.choose.from) ? grant.choose.from[0] : undefined,
              })
        }
      />
      {choosing ? (
        <ChooseFields choose={grant.choose} options={options} allowAny what="характеристик" error={errorOf(props, "choose")} onChange={(choose) => onPatch({ choose })} />
      ) : (
        <KeySelect label="Характеристика" options={options} value={grant.ability} required error={errorOf(props, "ability")} onChange={(ability) => onPatch({ ability })} />
      )}
      <Field
        as="select"
        label="Що робить"
        options={MODES}
        value={mode}
        error={errorOf(props, "mode")}
        onChange={(event) => onPatch({ mode: event.target.value, cap: event.target.value === "bonus" ? grant.cap : undefined })}
      />
      <div className="app-feature-uses">
        <BoundedIntField
          label={mode === "bonus" ? "На скільки" : mode === "set" ? "Значення" : "Новий максимум"}
          bound="Значення"
          min={-10}
          max={30}
          nullable={false}
          required
          value={typeof grant.value === "number" ? grant.value : null}
          error={errorOf(props, "value")}
          onChange={(value) => value !== null && onPatch({ value })}
        />
        {mode === "bonus" ? (
          <BoundedIntField
            label="Не вище за"
            note="необов'язково"
            hint="Порожньо — 20, як у книзі."
            bound="Межа"
            min={1}
            max={30}
            value={typeof grant.cap === "number" ? grant.cap : null}
            error={errorOf(props, "cap")}
            onChange={(cap) => onPatch({ cap: cap ?? undefined })}
          />
        ) : null}
      </div>
    </>
  );
}
