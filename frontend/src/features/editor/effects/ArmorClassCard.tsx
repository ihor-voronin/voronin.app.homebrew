import { Checkbox, Field } from "../../../brand";
import { BoundedIntField } from "../fields";
import { abilityOptions, type CardProps, errorOf, KeyList } from "./controls";

const MODES = [
  { value: "bonus", label: "бонус до КЗ (+1, як плащ захисту)" },
  { value: "base", label: "базова формула КЗ (13 + Спритність)" },
];
const WHEN = [
  { value: "unarmored", label: "лише без обладунку" },
  { value: "no_shield", label: "лише без щита" },
];

/** `armor_class`: a bonus to AC, or a base formula that competes with armor (the sheet takes the best). */
export function ArmorClassCard(props: CardProps) {
  const { grant, onPatch, keys } = props;
  const base = grant.mode === "base";
  const when = Array.isArray(grant.when) ? (grant.when as string[]) : [];
  const add = Array.isArray(grant.add) ? (grant.add as string[]) : [];
  return (
    <>
      <Field
        as="select"
        label="Що дає"
        options={MODES}
        value={base ? "base" : "bonus"}
        error={errorOf(props, "mode")}
        onChange={(event) =>
          event.target.value === "base"
            ? onPatch({ mode: "base", value: 13, add: ["dex"] })
            : onPatch({ mode: "bonus", value: 1, add: undefined, max_dex: undefined })
        }
      />
      <div className="app-feature-uses">
        <BoundedIntField
          label={base ? "Базове КЗ" : "На скільки"}
          bound="КЗ"
          min={-10}
          max={30}
          nullable={false}
          required
          value={typeof grant.value === "number" ? grant.value : null}
          error={errorOf(props, "value")}
          onChange={(value) => value !== null && onPatch({ value })}
        />
        {base ? (
          <BoundedIntField
            label="Спритність не більше"
            note="необов'язково"
            hint="Порожньо — без межі."
            bound="Межа Спритності"
            min={0}
            max={10}
            value={typeof grant.max_dex === "number" ? grant.max_dex : null}
            error={errorOf(props, "max_dex")}
            onChange={(maxDex) => onPatch({ max_dex: maxDex ?? undefined })}
          />
        ) : null}
      </div>
      {base ? (
        <KeyList
          label="Додати модифікатори"
          hint="До трьох: Спритність, Статура (як захист без обладунку варвара)."
          options={abilityOptions(keys)}
          value={add}
          error={errorOf(props, "add")}
          onChange={(next) => onPatch({ add: next.length > 0 ? next.slice(0, 3) : undefined })}
        />
      ) : null}
      <fieldset className="vo-fieldset app-subform">
        <legend className="vo-label">Діє</legend>
        {WHEN.map((option) => (
          <Checkbox
            key={option.value}
            label={option.label}
            checked={when.includes(option.value)}
            onChange={(event) => {
              const next = event.target.checked ? [...when, option.value] : when.filter((key) => key !== option.value);
              onPatch({ when: next.length > 0 ? WHEN.map((item) => item.value).filter((key) => next.includes(key)) : undefined });
            }}
          />
        ))}
        {errorOf(props, "when") ? <p className="vo-error">{errorOf(props, "when")}</p> : null}
        <p className="vo-hint">Лист сам знає, чи вдягнено обладунок і щит.</p>
      </fieldset>
    </>
  );
}
