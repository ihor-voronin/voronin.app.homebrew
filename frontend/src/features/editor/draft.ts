import type { Category, Draft, FieldProblem } from "../../api/client";

/** Problems by the path the server uses (`name_uk`, `data.school`, `mechanics.languages`). */
export type Errors = Record<string, string>;

export function errorsOf(problems: FieldProblem[]): Errors {
  const errors: Errors = {};
  for (const { path, message } of problems) {
    errors[path] = errors[path] ? `${errors[path]} ${message}` : message;
  }
  return errors;
}

/** The message for a field: its own path, or one of its parts (`mechanics.starting_equipment.0.item`). */
export function errorAt(errors: Errors, path: string): string | undefined {
  const found = Object.keys(errors).filter((key) => key === path || key.startsWith(`${path}.`));
  return found.length > 0 ? found.map((key) => errors[key]).join(" ") : undefined;
}

type Record_ = Record<string, unknown>;

export function dataOf(draft: Draft): Record_ {
  return (draft.data && typeof draft.data === "object" ? draft.data : {}) as Record_;
}

export function mechanicsOf(draft: Draft): Record_ {
  return (draft.mechanics && typeof draft.mechanics === "object" ? draft.mechanics : {}) as Record_;
}

export function withTop(draft: Draft, key: string, value: unknown): Draft {
  return { ...draft, [key]: value };
}

export function withData(draft: Draft, key: string, value: unknown): Draft {
  return { ...draft, data: { ...dataOf(draft), [key]: value } };
}

export function withMechanics(draft: Draft, key: string, value: unknown): Draft {
  return { ...draft, mechanics: { ...mechanicsOf(draft), [key]: value } };
}

/** What every form gets: the draft, a way to change it and the server's problems by field. */
export interface FormProps {
  draft: Draft;
  onChange: (next: Draft) => void;
  errors: Errors;
}

/** The new entry of a category: every key of the contract's `data` is there (unknown is `null`, a flag is `false`),
 * so a draft the author has not touched still has the shape the server checks. */
export function emptyDraft(category: Category, name = ""): Draft {
  const base: Draft = { name_uk: name, name_en: null, text_uk: "", data: {}, mechanics: null, features: [] };
  switch (category) {
    case "spell":
      return {
        ...base,
        data: {
          level: 1,
          school: null,
          ritual: false,
          concentration: false,
          casting_time: null,
          range: null,
          components: null,
          duration: null,
          classes: null,
          at_higher_levels: null,
        },
      };
    case "item":
      return {
        ...base,
        data: {
          item_type: null,
          rarity: null,
          magical: false,
          attunement: false,
          base_item: null,
          group: null,
          cost: null,
          weight: null,
          armor_class: null,
          damage: null,
          properties: null,
          stealth: null,
          strength: null,
        },
      };
    case "feat":
      return { ...base, data: { prerequisite: null } };
    case "optionalfeature":
      return { ...base, data: { feature_type: null, prerequisite: null } };
    case "background":
      return {
        ...base,
        data: { feature: null },
        mechanics: {
          skill_proficiencies: [],
          skill_any: 0,
          tool_proficiencies: [],
          tools_any: 0,
          languages: [],
          languages_any_standard: 0,
          feature: null,
          starting_equipment: [],
        },
      };
    case "class":
      return { ...base, mechanics: emptyClassMechanics() };
    case "subclass":
      return { ...base, data: { class: null, level: null } };
    case "species":
      return {
        ...base,
        data: {
          ability_increases: {
            strength: null,
            dexterity: null,
            constitution: null,
            intelligence: null,
            wisdom: null,
            charisma: null,
          },
          size: null,
          speed: null,
          subrace_of: null,
        },
        mechanics: {
          subrace_of: null,
          size: [],
          speed: null,
          ability_fixed: {},
          ability_choice: null,
          skill_proficiencies: [],
          skill_any: 0,
          weapon_proficiencies: [],
          tool_proficiencies: [],
          languages: [],
          languages_any_standard: 0,
          darkvision: 0,
          resistances: [],
          shared_cantrips: [],
          cantrip_choice: null,
          granted_spells: [],
        },
      };
    default:
      return base;
  }
}

/** The mechanics fields of a class the author fills, one per `files.class.required` of the contract (the builder adds
 * `name_en`, the slot tables and the feature list). `caster_progression` `none` is the builder's word for no table. */
function emptyClassMechanics(): Record<string, unknown> {
  return {
    hit_die: null,
    saving_throws: [],
    skill_choices: [],
    skill_any: 0,
    armor_training: [],
    weapon_training: [],
    tool_training: [],
    spellcasting_ability: null,
    caster_progression: "none",
    prepares_spells: false,
    cantrips_known: [],
    spells_known: [],
    subclass_title: null,
    subclass_level: null,
    multiclass_requirements: [],
    multiclass_gained: { armor: [], weapons: [], tools: [] },
    optional_features: {},
    starting_equipment: [],
    subclass_spells: {},
  };
}
