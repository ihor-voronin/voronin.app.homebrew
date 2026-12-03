// What an entry grants a character (`effects`), as dnd-sheet's `contract/effects.schema.json` says it: the block, its
// grants and the words the editor shows for their keys. The server checks the block against the schema and dnd's rules
// (`effect_invalid`; a text over its `maxLength` is `too_long`, as homebrew's own limits) and puts the keys in the
// contract's order; the editor keeps the same order so a draft reads the same way before and after a save.

export type Active = "carried" | "equipped" | "attuned";
export type Coverage = "full" | "partial";
export type GrantType =
  | "ability"
  | "armor_class"
  | "speed"
  | "sense"
  | "proficiency"
  | "defense"
  | "bonus"
  | "advantage"
  | "spell"
  | "spell_list"
  | "action"
  | "feature"
  | "note";

/** One grant: `id` (stable in the whole record: the sheet's counters and the player's choices hang on it), `type`, the
 * common `level` / `level_max` / `active`, the type's own keys and, where a player picks, `choose`. */
export interface Grant {
  id: string;
  type: GrantType;
  [key: string]: unknown;
}

export interface Charges {
  max: number;
  recharge: { on: RechargeOn; amount?: "all" | number | string };
  on_empty?: string;
}
export type RechargeOn = "short" | "long" | "dawn" | "dusk" | "special" | "never";

/** `data.effects` of an item, feat, optional feature, background or species; `features[].effects` of a class, subclass or
 * species feature (no `active`, no `charges`: those are an item's). */
export interface Effects {
  format: 1;
  active?: Active;
  charges?: Charges;
  grants: Grant[];
  coverage: Coverage;
}

/** The contract's bounds (`effects.schema.json`). */
export const MAX_GRANTS = 50;
export const ID_PATTERN = /^[a-z0-9][a-z0-9_-]{0,31}$/;
export const DICE_PATTERN = /^[1-9][0-9]?d(2|3|4|6|8|10|12|20|100)([+-][1-9][0-9]?)?$/;

export const ABILITY_KEYS = ["str", "dex", "con", "int", "wis", "cha"] as const;

/** Key orders, as the server writes them (`effects.py` → `ENVELOPE_KEYS`, `COMMON_KEYS`, `GRANT_KEYS`; `choose`
 * last, as dnd's fixtures write it). */
const ENVELOPE_KEYS = ["format", "active", "charges", "grants", "coverage"];
const COMMON_KEYS = ["id", "type", "level", "level_max", "active"];
const GRANT_KEYS: Record<GrantType, string[]> = {
  ability: ["ability", "mode", "value", "cap"],
  armor_class: ["mode", "value", "add", "max_dex", "when"],
  speed: ["movement", "mode", "value"],
  sense: ["sense", "range", "mode"],
  proficiency: ["category", "keys", "degree"],
  defense: ["mode", "damage", "conditions"],
  bonus: ["target", "value"],
  advantage: ["on", "against", "disadvantage"],
  spell: ["spell", "cast_level", "cost", "uses", "per", "dc", "attack", "always_prepared", "consumes_slot"],
  spell_list: ["class", "by_level"],
  action: ["name", "text", "activation", "uses", "per", "cost", "attack", "save", "damage", "range"],
  feature: ["name", "text", "uses", "per"],
  note: ["place", "text"],
};

/** The keys a card of the type edits: the common ones, the type's own and `choose`. A problem at any other key of a
 * grant is shown by the card as a whole. */
export function grantKeys(type: GrantType): string[] {
  return [...COMMON_KEYS, ...(GRANT_KEYS[type] ?? []), "choose"];
}

function ordered<T extends object>(value: T, keys: string[]): T {
  const source = value as Record<string, unknown>;
  const result: Record<string, unknown> = {};
  for (const key of keys) if (key in source) result[key] = source[key];
  for (const [key, item] of Object.entries(source)) if (!(key in result)) result[key] = item;
  return result as T;
}

/** `grant` with `patch` applied: a key set to `undefined` is taken out; the keys in the contract's order. */
export function patchGrant(grant: Grant, patch: Record<string, unknown>): Grant {
  const next: Record<string, unknown> = { ...grant };
  for (const [key, value] of Object.entries(patch)) {
    if (value === undefined) delete next[key];
    // A nested object's key left `undefined` (`{...damage, add: undefined}`) is taken out too.
    else next[key] = isObject(value) ? Object.fromEntries(Object.entries(value).filter(([, item]) => item !== undefined)) : value;
  }
  return ordered(next as Grant, grantKeys(next.type as GrantType));
}

/** The same for the block. */
export function patchEffects(effects: Effects, patch: Partial<Record<keyof Effects, unknown>>): Effects {
  const next: Record<string, unknown> = { ...effects };
  for (const [key, value] of Object.entries(patch)) {
    if (value === undefined) delete next[key];
    else next[key] = value;
  }
  return ordered(next as unknown as Effects, ENVELOPE_KEYS);
}

export const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

/** A draft's effects block as the editor reads it, or `null` when there is none (or it is no object). */
export function effectsOf(value: unknown): Effects | null {
  if (!isObject(value)) return null;
  const grants = Array.isArray(value.grants) ? value.grants.filter(isObject) : [];
  return { ...(value as object), grants: grants as Grant[] } as Effects;
}

/** A new block with nothing in it yet: everything in the text is expressed until the author says otherwise. */
export function emptyEffects(): Effects {
  return { format: 1, grants: [], coverage: "full" };
}

/** Nothing in the block: no grants, no charges (a condition of its own alone applies nothing). The editor then takes it
 * out of the draft; the server refuses such a block (`effects.py` → `_block_problems`). */
export function isBlank(effects: Effects): boolean {
  return effects.grants.length === 0 && effects.charges === undefined;
}

/** The ids of a block's grants. */
export function idsOf(effects: Effects | null): string[] {
  return effects ? effects.grants.map((grant) => grant.id).filter((id): id is string => typeof id === "string") : [];
}

const ID_LETTERS = "abcdefghijkmnpqrstuvwxyz23456789";

/** A new id for a grant of `type` that no grant of the record has: `armor-class-k3f9`. The suffix is random, so an id
 * a removed grant had is not given again (a player's stored choice or counter must not land on another effect); an
 * existing grant's id is never changed. `random` is for the tests. */
export function nextId(type: GrantType, taken: Iterable<string>, random: () => number = Math.random): string {
  const used = new Set(taken);
  const prefix = type.replace(/_/g, "-");
  for (;;) {
    let suffix = "";
    for (let at = 0; at < 4; at += 1) suffix += ID_LETTERS[Math.floor(random() * ID_LETTERS.length) % ID_LETTERS.length];
    const id = `${prefix}-${suffix}`;
    if (!used.has(id) && ID_PATTERN.test(id)) return id;
  }
}

/** What a new grant of `type` starts with: the keys the author must fill are left out (the card marks them), the
 * rest have the most usual value. */
export function newGrant(type: GrantType, id: string): Grant {
  const start: Record<GrantType, Record<string, unknown>> = {
    ability: { mode: "bonus", value: 1 },
    armor_class: { mode: "bonus", value: 1 },
    speed: { movement: "walk", mode: "bonus", value: 10 },
    sense: { sense: "darkvision", range: 60 },
    proficiency: { category: "skill" },
    defense: { mode: "resistance" },
    bonus: { value: 1 },
    advantage: {},
    spell: {},
    spell_list: {},
    action: { activation: "action" },
    feature: {},
    note: {},
  };
  return patchGrant({ id, type }, start[type]);
}

/** The groups of «+ Додати ефект», in the menu's order, with the types each card can be. */
export const GROUPS: { key: string; label: string; types: GrantType[] }[] = [
  { key: "ability", label: "Характеристики", types: ["ability"] },
  { key: "armor_class", label: "Клас захисту", types: ["armor_class"] },
  { key: "movement", label: "Швидкість і чуття", types: ["speed", "sense"] },
  { key: "proficiency", label: "Володіння", types: ["proficiency"] },
  { key: "defense", label: "Опори й імунітети", types: ["defense"] },
  { key: "bonus", label: "Бонуси", types: ["bonus"] },
  { key: "advantage", label: "Перевага", types: ["advantage"] },
  { key: "spell", label: "Закляття", types: ["spell"] },
  // A subclass has its own spells section (`data.subclass_spells`); this is for an item, feat or species.
  { key: "spell_list", label: "Список заклять класу", types: ["spell_list"] },
  { key: "action", label: "Дія", types: ["action"] },
  { key: "feature", label: "Уміння", types: ["feature"] },
  { key: "note", label: "Примітка", types: ["note"] },
];

/** The card's title of each type. */
export const TYPE_LABELS: Record<GrantType, string> = {
  ability: "Характеристика",
  armor_class: "Клас захисту",
  speed: "Швидкість",
  sense: "Чуття",
  proficiency: "Володіння",
  defense: "Опір чи імунітет",
  bonus: "Бонус",
  advantage: "Перевага",
  spell: "Закляття",
  spell_list: "Список заклять класу",
  action: "Дія",
  feature: "Уміння",
  note: "Примітка",
};

type Options<T extends string = string> = { value: T; label: string }[];

export const ACTIVE_OPTIONS: Options<Active> = [
  { value: "carried", label: "при собі" },
  { value: "equipped", label: "споряджено" },
  { value: "attuned", label: "налаштовано" },
];
export const ACTIVE_ORDER: Record<Active, number> = { carried: 0, equipped: 1, attuned: 2 };

/** When an item's effects apply if the block does not say: attuned when it needs attunement, else equipped. */
export const defaultActive = (attunement: boolean): Active => (attunement ? "attuned" : "equipped");

export const RECHARGE_OPTIONS: Options<RechargeOn> = [
  { value: "short", label: "після короткого відпочинку" },
  { value: "long", label: "після тривалого відпочинку" },
  { value: "dawn", label: "на світанку" },
  { value: "dusk", label: "у сутінки" },
  { value: "special", label: "за особливою подією" },
  { value: "never", label: "ніколи (витратний)" },
];

/** `uses` + `per` of a spell, an action, a feature: per a rest or a time of day. */
export const PER_OPTIONS: Options<"short" | "long" | "dawn" | "dusk"> = [
  { value: "short", label: "до короткого відпочинку" },
  { value: "long", label: "до тривалого відпочинку" },
  { value: "dawn", label: "до світанку" },
  { value: "dusk", label: "до сутінків" },
];
/** The same, short, for the preview: «3/3, світанок». */
export const PER_SHORT: Record<string, string> = {
  short: "короткий відпочинок",
  long: "тривалий відпочинок",
  dawn: "світанок",
  dusk: "сутінки",
};

export const ABILITY_LABELS: Record<string, string> = {
  str: "Сила",
  dex: "Спритність",
  con: "Статура",
  int: "Інтелект",
  wis: "Мудрість",
  cha: "Харизма",
};

/** «модифікатор Сили»: the abilities in the genitive. */
const ABILITY_OF: Record<string, string> = {
  str: "Сили",
  dex: "Спритності",
  con: "Статури",
  int: "Інтелекту",
  wis: "Мудрості",
  cha: "Харизми",
};

/** The values that grow with the character (`scaling` of the schema), besides a number. */
export const SCALING_OPTIONS: Options = [
  { value: "proficiency_bonus", label: "бонус майстерності" },
  { value: "level", label: "рівень" },
  ...ABILITY_KEYS.map((key) => ({ value: `${key}_mod`, label: `модифікатор ${ABILITY_OF[key]}` })),
];
export const isScaling = (value: unknown): value is string =>
  typeof value === "string" && SCALING_OPTIONS.some((option) => option.value === value);

export const ACTIVATION_OPTIONS: Options = [
  { value: "action", label: "дія" },
  { value: "bonus", label: "бонусна дія" },
  { value: "reaction", label: "реакція" },
  { value: "free", label: "без дії" },
  { value: "minute", label: "хвилина й більше" },
  { value: "special", label: "особливе" },
];

export const NOTE_PLACE_FALLBACK: Record<string, string> = {
  armor_class: "Клас броні",
  saving_throws: "Рятівні кидки",
  skills: "Навички",
  speed: "Швидкість",
  senses: "Чуття",
  defenses: "Захист",
  attacks: "Атаки",
  spells: "Закляття",
};

/** Where a numeric grant goes on the sheet, if the author turns it into a note (a conditional effect, decision 9). */
export function notePlaceOf(grant: Grant): string | null {
  switch (grant.type) {
    case "armor_class":
      return "armor_class";
    case "speed":
      return "speed";
    case "sense":
      return "senses";
    case "defense":
      return "defenses";
    case "ability":
      return "skills";
    case "bonus": {
      // A bonus the player picks the target of (dnd e78fb62): its first pick says the place.
      const picks = isObject(grant.choose) && Array.isArray(grant.choose.from) ? grant.choose.from : [];
      const first: unknown = typeof grant.target === "string" ? grant.target : picks[0];
      const target = typeof first === "string" ? first : "";
      if (target.startsWith("saving_throws")) return "saving_throws";
      if (target.startsWith("attack") || target.startsWith("damage")) return "attacks";
      if (target === "spell_dc") return "spells";
      if (target.startsWith("hp")) return "defenses";
      return "skills";
    }
    default:
      return null;
  }
}

/** Dice as the sheet shows them in Ukrainian: `1d6+1` → «1к6+1». */
export const diceText = (dice: string): string => dice.replace(/d/g, "к");
/** What the author typed as dice («1к6 + 1», «1D6+1») in the contract's notation, or `null` if it is not dice. */
export function parseDice(text: string): string | null {
  const dice = text.replace(/\s+/g, "").replace(/[кК]/g, "d").toLowerCase();
  return DICE_PATTERN.test(dice) ? dice : null;
}
