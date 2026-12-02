import type { ReferenceKeys } from "../../../api/client";
import { Field } from "../../../brand";
import { OwnLanguages } from "../forms/OwnLanguages";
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

/** An own language of a language grant (dnd 528a87b, `$defs/custom_language`): `{"custom": {name_en, name_uk}}`. */
type CustomLanguage = { custom: Record<string, unknown> };
const isCustom = (value: unknown): value is CustomLanguage => isObject(value) && isObject(value.custom);

/** `proficiency`: skills, saving throws, armor, weapons, tools or languages, by dnd's keys or the player's choice;
 * proficiency, expertise or half the bonus. A language grant may also name languages of its own («Свої мови»), given
 * or among the player's pick, beside dnd's keys. */
export function ProficiencyCard(props: CardProps) {
  const { grant, onPatch, keys } = props;
  const category = typeof grant.category === "string" ? grant.category : "skill";
  const info = CATEGORIES.find((item) => item.value === category) ?? CATEGORIES[0];
  const options = keysOf(category, keys);
  const choosing = grant.choose !== undefined;
  const language = category === "language";
  const listed: unknown[] = Array.isArray(grant.keys) ? grant.keys : [];
  const picked = listed.filter((key): key is string => typeof key === "string");
  const from: unknown[] | null = isObject(grant.choose) && Array.isArray(grant.choose.from) ? grant.choose.from : null;
  const own = language ? (choosing ? (from ?? []) : listed).filter(isCustom) : [];
  const count = isObject(grant.choose) && typeof grant.choose.count === "number" ? grant.choose.count : 1;
  const setOwn = (rows: unknown[] | undefined) => {
    const next = (rows ?? []).map((row) => ({ custom: row as Record<string, unknown> }));
    if (choosing) {
      const all = [...(from ?? []).filter((key) => typeof key === "string"), ...next];
      onPatch({ choose: { count: Math.min(count, Math.max(1, all.length)), from: all } });
    } else {
      const all = [...picked, ...next];
      onPatch({ keys: all.length > 0 ? all.slice(0, 20) : undefined });
    }
  };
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
            ? onPatch({ keys: undefined, choose: { count: 1, from: listed.length > 0 ? listed : "any" } })
            : onPatch({ choose: undefined, keys: from && from.length > 0 ? from : undefined })
        }
      />
      {choosing ? (
        <ChooseFields
          choose={grant.choose}
          options={options}
          allowAny
          what={info.what}
          error={errorOf(props, "choose")}
          extra={own.length}
          onChange={(choose) => onPatch({ choose: Array.isArray(choose.from) ? { ...choose, from: [...choose.from, ...own] } : choose })}
        />
      ) : (
        <KeyList
          label={info.label}
          options={options}
          value={picked}
          required
          error={errorOf(props, "keys")}
          onChange={(next) => {
            const all = [...next, ...own];
            onPatch({ keys: all.length > 0 ? all.slice(0, 20) : undefined });
          }}
        />
      )}
      {language && (!choosing || from !== null) ? (
        <OwnLanguages
          value={own.map((item) => item.custom)}
          onChange={setOwn}
          hint="Мова, якої немає серед мов dnd (Void Speech): лист покаже її українську назву."
        />
      ) : null}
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
