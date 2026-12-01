import { Field } from "../../../brand";
import { type CardProps, ChooseFields, ChooseToggle, errorOf, KeyList } from "./controls";
import { isObject } from "../../effects/model";
import { optionsOf } from "../../effects/useReferenceKeys";

const MODES = [
  { value: "resistance", label: "опір" },
  { value: "immunity", label: "імунітет" },
  { value: "vulnerability", label: "вразливість" },
];

/** `defense`: resistance, immunity or vulnerability to damage types (or the player's pick of them); immunity to
 * conditions too. */
export function DefenseCard(props: CardProps) {
  const { grant, onPatch, keys } = props;
  const mode = typeof grant.mode === "string" ? grant.mode : "resistance";
  const damage = Array.isArray(grant.damage) ? (grant.damage as string[]) : [];
  const conditions = Array.isArray(grant.conditions) ? (grant.conditions as string[]) : [];
  const choosing = grant.choose !== undefined;
  const damageOptions = optionsOf(keys?.damage_types);
  return (
    <>
      <Field
        as="select"
        label="Що дає"
        options={MODES}
        value={mode}
        error={errorOf(props, "mode")}
        onChange={(event) => onPatch({ mode: event.target.value, conditions: event.target.value === "immunity" ? grant.conditions : undefined })}
      />
      <ChooseToggle
        label="Гравець обирає вид шкоди"
        on={choosing}
        onToggle={(on) =>
          on
            ? onPatch({ damage: undefined, choose: { count: 1, from: damage } })
            : onPatch({
                choose: undefined,
                damage: isObject(grant.choose) && Array.isArray(grant.choose.from) && grant.choose.from.length > 0 ? grant.choose.from : undefined,
              })
        }
      />
      {choosing ? (
        <ChooseFields
          choose={grant.choose}
          options={damageOptions}
          allowAny={false}
          what="видів шкоди"
          error={errorOf(props, "choose")}
          onChange={(choose) => onPatch({ choose })}
        />
      ) : (
        <KeyList
          label="Види шкоди"
          options={damageOptions}
          value={damage}
          required={mode !== "immunity" || conditions.length === 0}
          error={errorOf(props, "damage")}
          onChange={(next) => onPatch({ damage: next.length > 0 ? next : undefined })}
        />
      )}
      {mode === "immunity" ? (
        <KeyList
          label="Стани"
          hint="Імунітет до станів: отруєння, зачарування…"
          options={optionsOf(keys?.conditions)}
          value={conditions}
          error={errorOf(props, "conditions")}
          onChange={(next) => onPatch({ conditions: next.length > 0 ? next : undefined })}
        />
      ) : null}
    </>
  );
}
