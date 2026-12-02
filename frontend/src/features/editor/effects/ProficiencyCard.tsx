import type { ReferenceKeys } from "../../../api/client";
import { Field } from "../../../brand";
import { errorsOutside, OwnLanguages } from "../forms/OwnLanguages";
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
/** The contract's bound of `keys` (`grant_proficiency`: maxItems 20), dnd's keys and the own languages together. */
const MAX_KEYS = 20;
const ANY_BLOCKED = "Свої мови не входять у вибір з усіх мов — приберіть їх спершу.";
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
  // The own languages and where each is (`keys.3`, `choose.from.1`): a problem under one is named by its row there.
  const raw = language ? (choosing ? (from ?? []) : listed) : [];
  const ownAt = raw.flatMap((value, index) => (isCustom(value) ? [index] : []));
  const own = ownAt.map((index) => raw[index] as CustomLanguage);
  const rowPaths = ownAt.map((index) => `${props.path}.${choosing ? "choose.from" : "keys"}.${index}`);
  const rest = { errors: errorsOutside(props.errors, rowPaths), path: props.path };
  const count = isObject(grant.choose) && typeof grant.choose.count === "number" ? grant.choose.count : 1;
  // Nothing is ever cut: at the bound the adds stop and say why.
  const total = picked.length + own.length;
  const full =
    choosing || total < MAX_KEYS
      ? undefined
      : `Не більше ${MAX_KEYS} ${info.what}${total > MAX_KEYS ? `, зараз ${total}: приберіть зайві.` : ": щоб додати ще, приберіть одну."}`;
  const setOwn = (rows: unknown[] | undefined) => {
    const next = (rows ?? []).map((row) => ({ custom: row as Record<string, unknown> }));
    if (choosing) {
      const all = [...(from ?? []).filter((key) => typeof key === "string"), ...next];
      onPatch({ choose: { count: Math.min(count, Math.max(1, all.length)), from: all } });
    } else {
      const all = [...picked, ...next];
      onPatch({ keys: all.length > 0 ? all : undefined });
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
          error={errorOf(rest, "choose")}
          extra={own.length}
          anyBlocked={own.length > 0 ? ANY_BLOCKED : undefined}
          onChange={(choose) => {
            // «З усіх мов» never takes the own languages away (its checkbox is off while there are any).
            if (!Array.isArray(choose.from) && own.length > 0) return;
            onPatch({ choose: Array.isArray(choose.from) ? { ...choose, from: [...choose.from, ...own] } : choose });
          }}
        />
      ) : (
        <KeyList
          label={info.label}
          options={options}
          value={picked}
          required
          full={full}
          error={errorOf(rest, "keys")}
          onChange={(next) => {
            const all = [...next, ...own];
            onPatch({ keys: all.length > 0 ? all : undefined });
          }}
        />
      )}
      {language && (!choosing || from !== null) ? (
        <OwnLanguages
          value={own.map((item) => item.custom)}
          onChange={setOwn}
          errors={props.errors}
          path={null}
          rowPaths={rowPaths}
          full={full}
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
