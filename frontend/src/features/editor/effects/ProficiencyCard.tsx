import type { ReferenceKeys } from "../../../api/client";
import { Field } from "../../../brand";
import { SKILLS } from "../skills";
import { abilityOptions, type CardProps, ChooseFields, ChooseToggle, errorOf, KeyList } from "./controls";
import { isObject } from "../../effects/model";
import { optionsOf } from "../../effects/useReferenceKeys";

const CATEGORIES = [
  { value: "skill", label: "Навички", what: "навичок" },
  { value: "save", label: "Рятівні кидки", what: "рятівних кидків" },
  { value: "armor", label: "Обладунки", what: "обладунків" },
  { value: "weapon", label: "Зброя", what: "видів зброї" },
  { value: "tool", label: "Інструменти", what: "інструментів" },
  { value: "language", label: "Мови", what: "мов" },
];
const DEGREES = [
  { value: "proficient", label: "володіння" },
  { value: "expertise", label: "компетентність (подвійний бонус майстерності)" },
  { value: "half", label: "половина бонусу майстерності" },
];

function keysOf(category: string, keys: ReferenceKeys | null): { value: string; label: string }[] {
  switch (category) {
    case "skill":
      return keys ? optionsOf(keys.skills) : SKILLS.map(({ key, label }) => ({ value: key, label }));
    case "save":
      return abilityOptions(keys);
    case "armor":
      return optionsOf(keys?.armor);
    case "weapon":
      return optionsOf(keys?.weapons);
    case "tool":
      return optionsOf(keys?.tools);
    case "language":
      return optionsOf(keys?.languages);
    default:
      return [];
  }
}

/** `proficiency`: skills, saving throws, armor, weapons, tools or languages, by dnd's keys or the player's choice;
 * proficiency, expertise or half the bonus. */
export function ProficiencyCard(props: CardProps) {
  const { grant, onPatch, keys } = props;
  const category = typeof grant.category === "string" ? grant.category : "skill";
  const info = CATEGORIES.find((item) => item.value === category) ?? CATEGORIES[0];
  const options = keysOf(category, keys);
  const choosing = grant.choose !== undefined;
  const picked = Array.isArray(grant.keys) ? (grant.keys as string[]) : [];
  return (
    <>
      <Field
        as="select"
        label="Чим володіє"
        options={CATEGORIES}
        value={category}
        error={errorOf(props, "category")}
        onChange={(event) => onPatch({ category: event.target.value, keys: undefined, choose: undefined })}
      />
      <ChooseToggle
        label={`Гравець обирає (${info.label.toLocaleLowerCase("uk")})`}
        on={choosing}
        onToggle={(on) =>
          on
            ? onPatch({ keys: undefined, choose: { count: 1, from: picked.length > 0 ? picked : "any" } })
            : onPatch({
                choose: undefined,
                keys: isObject(grant.choose) && Array.isArray(grant.choose.from) && grant.choose.from.length > 0 ? grant.choose.from : undefined,
              })
        }
      />
      {choosing ? (
        <ChooseFields choose={grant.choose} options={options} allowAny what={info.what} error={errorOf(props, "choose")} onChange={(choose) => onPatch({ choose })} />
      ) : (
        <KeyList
          label={info.label}
          options={options}
          value={picked}
          required
          error={errorOf(props, "keys")}
          onChange={(next) => onPatch({ keys: next.length > 0 ? next.slice(0, 20) : undefined })}
        />
      )}
      <Field
        as="select"
        label="Ступінь"
        options={DEGREES}
        value={typeof grant.degree === "string" ? grant.degree : "proficient"}
        error={errorOf(props, "degree")}
        onChange={(event) => onPatch({ degree: event.target.value === "proficient" ? undefined : event.target.value })}
      />
    </>
  );
}
