// The bounds and names of dnd-sheet's `contract/mechanics-format.json` → `rules`, which the server checks a record
// against (`rules.test.ts` compares this copy with the file). The editor refuses what the contract would refuse, with
// the contract's own words.

export const RULES = {
  hit_die: { min: 4, max: 20 },
  speed: { min: 0, max: 120 },
  darkvision: { min: 0, max: 120 },
  ability_score_requirement: { min: 8, max: 20 },
  spell_levels: 9,
  levels: 20,
  abilities: ["str", "dex", "con", "int", "wis", "cha"],
  sizes: ["tiny", "small", "medium", "large", "huge", "gargantuan"],
} as const;

export type Ability = (typeof RULES.abilities)[number];

/** The contract's message for a number out of its bounds: «Швидкість має бути від 0 до 120». */
export function boundMessage(label: string, min: number, max: number): string {
  return `${label} має бути від ${min} до ${max}`;
}

/** The six abilities by the contract's short keys, in its order. */
export const ABILITY_OPTIONS: { value: Ability; label: string }[] = [
  { value: "str", label: "Сила" },
  { value: "dex", label: "Спритність" },
  { value: "con", label: "Статура" },
  { value: "int", label: "Інтелект" },
  { value: "wis", label: "Мудрість" },
  { value: "cha", label: "Харизма" },
];

/** The long keys of a species' `data.ability_increases` → the short keys of its mechanics. */
export const SHORT_ABILITY: Record<string, Ability> = {
  strength: "str",
  dexterity: "dex",
  constitution: "con",
  intelligence: "int",
  wisdom: "wis",
  charisma: "cha",
};

/** The class types the builder has slot tables for (`artificer` of the contract has none in homebrew). */
export const CASTER_OPTIONS = [
  { value: "none", label: "Не заклинач" },
  { value: "full", label: "Повний (як маг)" },
  { value: "1/2", label: "Половинний (як паладин)" },
  { value: "1/3", label: "Третинний (як лицар-чародій)" },
  { value: "pact", label: "Магія договору (як чаклун)" },
] as const;

export const SIZE_OPTIONS = [
  { value: "tiny", label: "Крихітний" },
  { value: "small", label: "Малий" },
  { value: "medium", label: "Середній" },
  { value: "large", label: "Великий" },
  { value: "huge", label: "Величезний" },
  { value: "gargantuan", label: "Гігантський" },
];

/** The level as the books say it: «3-й». */
export const levelName = (level: number): string => `${level}-й`;
