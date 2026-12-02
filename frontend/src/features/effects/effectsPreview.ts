import type { Category, ReferenceKey, ReferenceKeys } from "../../api/client";
import {
  ABILITY_LABELS,
  ACTIVATION_OPTIONS,
  ACTIVE_OPTIONS,
  diceText,
  type Effects,
  type Grant,
  isObject,
  NOTE_PLACE_FALLBACK,
  PER_SHORT,
  RECHARGE_OPTIONS,
  SCALING_OPTIONS,
} from "./model";

/** What the preview names the keys by: dnd's labels (`/reference/keys`) and a spell's name, when known; a key with
 * no label is shown as it is. */
export interface PreviewLabels {
  keys?: ReferenceKeys | null;
  spellName?: (ref: unknown) => string;
}

const SOURCE_KIND: Record<Category, string> = {
  item: "предмета",
  feat: "риси",
  optionalfeature: "опційного вміння",
  background: "передісторії",
  class: "класу",
  subclass: "підкласу",
  species: "виду",
  spell: "закляття",
};

/** «від предмета «Плащ захисту»»: where the sheet says an effect comes from. */
export function sourceLabel(category: Category, name: unknown): string {
  const named = typeof name === "string" && name.trim() ? ` «${name.trim()}»` : "";
  return `від ${SOURCE_KIND[category]}${named}`;
}

const NOT_SET = "(не обрано)";
const str = (value: unknown): string | null => (typeof value === "string" && value.trim() ? value : null);
const int = (value: unknown): number | null => (typeof value === "number" && Number.isInteger(value) ? value : null);
const signed = (n: number): string => (n >= 0 ? `+${n}` : `${n}`);
const capital = (text: string): string => text.charAt(0).toLocaleUpperCase("uk") + text.slice(1);
const listOf = (value: unknown): string[] => (Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : []);
/** A language grant's own language (`{"custom": {name_en, name_uk}}`, dnd 528a87b): the sheet shows its `name_uk`. */
const customName = (key: unknown): string | null => (isObject(key) && isObject(key.custom) ? str(key.custom.name_uk) : null);
/** The keys of a proficiency grant: dnd's keys, and a language grant's own languages. */
const keysOf = (value: unknown): unknown[] => (Array.isArray(value) ? value.filter((item) => typeof item === "string" || customName(item) !== null) : []);

/** «1 заряд», «3 заряди», «5 зарядів». */
export function chargesWord(n: number): string {
  const tens = n % 100;
  const ones = n % 10;
  if (tens >= 11 && tens <= 14) return `${n} зарядів`;
  if (ones === 1) return `${n} заряд`;
  if (ones >= 2 && ones <= 4) return `${n} заряди`;
  return `${n} зарядів`;
}

function scalingText(value: unknown): string {
  const n = int(value);
  if (n !== null) return signed(n);
  const found = SCALING_OPTIONS.find((option) => option.value === value);
  return found ? `+ ${found.label}` : NOT_SET;
}

function usesText(grant: Grant): string | null {
  const per = typeof grant.per === "string" ? PER_SHORT[grant.per] : null;
  if (grant.uses === undefined || !per) return null;
  const n = int(grant.uses);
  const count = n !== null ? `${n}/${n}` : (SCALING_OPTIONS.find((option) => option.value === grant.uses)?.label ?? "?");
  return `${count}, ${per}`;
}

function costText(grant: Grant): string | null {
  const charges = isObject(grant.cost) ? int(grant.cost.charges) : null;
  return charges !== null ? chargesWord(charges) : null;
}

class Words {
  constructor(private readonly labels: PreviewLabels) {}

  private in(list: ReferenceKey[] | undefined, key: string): string {
    return list?.find((item) => item.key === key)?.label ?? key;
  }

  ability(key: unknown): string {
    if (typeof key !== "string") return NOT_SET;
    return this.labels.keys ? this.in(this.labels.keys.abilities, key) : (ABILITY_LABELS[key] ?? key);
  }

  of(list: keyof Omit<ReferenceKeys, "item_base">, key: unknown): string {
    const custom = list === "languages" ? customName(key) : null;
    if (custom !== null) return custom;
    if (typeof key !== "string") return NOT_SET;
    if (list === "abilities") return this.ability(key);
    if (list === "note_places" && !this.labels.keys) return NOTE_PLACE_FALLBACK[key] ?? key;
    return this.in(this.labels.keys?.[list], key);
  }

  spell(ref: unknown): string {
    if (this.labels.spellName) return this.labels.spellName(ref);
    if (isObject(ref) && typeof ref.name_en === "string") return ref.name_en;
    if (isObject(ref) && typeof ref.homebrew === "string") return `${ref.homebrew} · homebrew`;
    return NOT_SET;
  }
}

/** «1 на вибір: Сила, Спритність», «2 на вибір, будь-які». */
function chooseText(choose: unknown, name: (key: unknown) => string): string {
  if (!isObject(choose)) return NOT_SET;
  const count = int(choose.count) ?? 1;
  if (choose.from === "any") return `${count} на вибір, будь-які`;
  const from = Array.isArray(choose.from) ? choose.from.map(name) : [];
  return from.length > 0 ? `${count} на вибір: ${from.join(", ")}` : `${count} на вибір`;
}

/** The targets of a bonus the player picks one of (dnd e78fb62), their common part said once: «Пасивна навичка» and
 * «Спостережливість, Розслідування» for `passive:perception`, `passive:investigation`; «Бонус» and the whole names when
 * they have none («Ініціатива», «Пасивна навичка: Спостережливість»). */
function bonusChoice(grant: Grant, words: Words): { subject: string; names: string[] } {
  const labels = listOf(isObject(grant.choose) ? grant.choose.from : undefined).map((key) => words.of("bonus_targets", key));
  const split = labels.map((label) => {
    const at = label.indexOf(": ");
    return at > 0 ? { head: label.slice(0, at), tail: label.slice(at + 2) } : { head: null, tail: label };
  });
  const head = split[0]?.head;
  if (head && split.every((part) => part.head === head)) return { subject: head, names: split.map((part) => part.tail) };
  return { subject: "Бонус", names: labels };
}

const PROFICIENCY_LIST: Record<string, keyof Omit<ReferenceKeys, "item_base">> = {
  skill: "skills",
  save: "abilities",
  armor: "armor",
  weapon: "weapons",
  tool: "tools",
  language: "languages",
};
const PROFICIENCY_CATEGORY: Record<string, string> = {
  skill: "навички",
  save: "рятівні кидки",
  armor: "обладунки",
  weapon: "зброя",
  tool: "інструменти",
  language: "мови",
};
const DEGREE: Record<string, string> = {
  proficient: "Володіння",
  expertise: "Компетентність",
  half: "Половина бонусу майстерності",
};
const DEFENSE: Record<string, string> = { resistance: "Опір", immunity: "Імунітет", vulnerability: "Вразливість" };
const WHEN: Record<string, string> = { unarmored: "без обладунку", no_shield: "без щита" };
const CLASS_NAMES: Record<string, string> = {
  barbarian: "варвара",
  bard: "барда",
  cleric: "жерця",
  druid: "друїда",
  fighter: "воїна",
  monk: "монаха",
  paladin: "паладина",
  ranger: "слідопита",
  rogue: "пройдисвіта",
  sorcerer: "чародія",
  warlock: "чаклуна",
  wizard: "мага",
  artificer: "артифіцера",
};

/** One grant in the sheet's words, without its source. */
export function grantText(grant: Grant, labels: PreviewLabels = {}): string {
  const words = new Words(labels);
  switch (grant.type) {
    case "ability": {
      const subject = grant.choose !== undefined ? `Характеристика (${chooseText(grant.choose, (key) => words.ability(key))})` : words.ability(grant.ability);
      const value = int(grant.value);
      if (grant.mode === "set") return `${subject}: стає ${value ?? "?"}`;
      if (grant.mode === "max") return `${subject}: максимум ${value ?? "?"}`;
      const cap = int(grant.cap);
      return `${subject} ${value !== null ? signed(value) : "?"}${cap !== null && cap !== 20 ? ` (до ${cap})` : ""}`;
    }
    case "armor_class": {
      const value = int(grant.value);
      if (grant.mode !== "base") return `КЗ ${value !== null ? signed(value) : "?"}`;
      const add = listOf(grant.add).map((key) => ` + ${words.ability(key)}`).join("");
      const maxDex = int(grant.max_dex);
      const cap = maxDex !== null ? ` (Спритність не більше +${maxDex})` : "";
      const when = listOf(grant.when).map((key) => WHEN[key] ?? key);
      return `КЗ ${value ?? "?"}${add}${cap}${when.length > 0 ? `, ${when.join(" і ")}` : ""}`;
    }
    case "speed": {
      const movement = words.of("movements", grant.movement);
      const value = int(grant.value);
      if (grant.mode === "equal_walk") return `Швидкість (${movement}) дорівнює швидкості ходьби`;
      if (grant.mode === "set") return `Швидкість (${movement}) ${value ?? "?"} фт`;
      return `Швидкість (${movement}) ${value !== null ? signed(value) : "?"} фт`;
    }
    case "sense": {
      const sense = capital(words.of("senses", grant.sense));
      const range = int(grant.range);
      return grant.mode === "bonus" ? `${sense} +${range ?? "?"} фт` : `${sense} ${range ?? "?"} фт`;
    }
    case "proficiency": {
      const category = typeof grant.category === "string" ? grant.category : "";
      const degree = DEGREE[typeof grant.degree === "string" ? grant.degree : "proficient"] ?? DEGREE.proficient;
      const list = PROFICIENCY_LIST[category];
      const name = (key: unknown) => (list ? words.of(list, key) : String(key));
      const what =
        grant.choose !== undefined
          ? `${PROFICIENCY_CATEGORY[category] ?? category} (${chooseText(grant.choose, name)})`
          : keysOf(grant.keys).map(name).join(", ") || NOT_SET;
      return category === "save" && grant.choose === undefined ? `${degree}: рятівні кидки (${what})` : `${degree}: ${what}`;
    }
    case "defense": {
      const mode = DEFENSE[typeof grant.mode === "string" ? grant.mode : ""] ?? "Захист";
      const parts: string[] = [];
      const damage = listOf(grant.damage).map((key) => words.of("damage_types", key));
      if (damage.length > 0) parts.push(damage.join(", "));
      if (grant.choose !== undefined) parts.push(`шкода ${chooseText(grant.choose, (key) => words.of("damage_types", key))}`);
      const conditions = listOf(grant.conditions).map((key) => words.of("conditions", key));
      if (conditions.length > 0) parts.push(`стани: ${conditions.join(", ")}`);
      return `${mode}: ${parts.join("; ") || NOT_SET}`;
    }
    case "bonus": {
      if (grant.choose === undefined) return `${words.of("bonus_targets", grant.target)} ${scalingText(grant.value)}`;
      const { subject, names } = bonusChoice(grant, words);
      const count = isObject(grant.choose) ? (int(grant.choose.count) ?? 1) : 1;
      return `${subject} (${chooseText({ count, from: names }, String)}) ${scalingText(grant.value)}`;
    }
    case "advantage": {
      const on = words.of("advantage_targets", grant.on);
      const against = str(grant.against);
      return `${grant.disadvantage === true ? "Завада" : "Перевага"}: ${on}${against ? ` (${against})` : ""}`;
    }
    case "spell": {
      const name =
        grant.choose !== undefined ? `на вибір (${chooseText(grant.choose, (ref) => words.spell(ref))})` : words.spell(grant.spell);
      const parts: string[] = [];
      const castLevel = int(grant.cast_level);
      if (castLevel !== null && castLevel > 0) parts.push(`${castLevel}-й рівень`);
      const cost = costText(grant);
      if (cost) parts.push(cost);
      const uses = usesText(grant);
      if (uses) parts.push(uses);
      if (grant.dc === "own") parts.push("КС персонажа");
      else if (int(grant.dc) !== null) parts.push(`КС ${grant.dc}`);
      if (grant.attack === "own") parts.push("атака персонажа");
      else if (int(grant.attack) !== null) parts.push(`атака ${signed(grant.attack as number)}`);
      return `Закляття: ${name}${parts.length > 0 ? ` (${parts.join(", ")})` : ""}`;
    }
    case "spell_list": {
      const byLevel = isObject(grant.by_level) ? Object.values(grant.by_level) : [];
      const count = byLevel.reduce<number>((sum, refs) => sum + (Array.isArray(refs) ? refs.length : 0), 0);
      const owner = typeof grant.class === "string" ? (CLASS_NAMES[grant.class] ?? grant.class) : NOT_SET;
      return `Список заклять ${owner}: +${count}`;
    }
    case "action": {
      const parts: string[] = [];
      if (typeof grant.activation === "string" && grant.activation !== "action") {
        parts.push(ACTIVATION_OPTIONS.find((option) => option.value === grant.activation)?.label ?? grant.activation);
      }
      const uses = usesText(grant) ?? costText(grant);
      if (uses) parts.push(uses);
      if (isObject(grant.attack)) {
        parts.push(int(grant.attack.bonus) !== null ? `атака ${signed(grant.attack.bonus as number)}` : `атака (${words.ability(grant.attack.ability)})`);
      }
      if (isObject(grant.save)) {
        const dc = grant.save.dc;
        const dcText = dc === "own" ? "КС персонажа" : typeof dc === "string" ? `КС 8 + бонус майстерності + ${words.ability(dc.split("+")[2])}` : `КС ${dc ?? "?"}`;
        parts.push(`рятівний кидок: ${words.ability(grant.save.ability)}, ${dcText}`);
      }
      if (isObject(grant.damage)) {
        const dice = str(grant.damage.dice);
        const add = typeof grant.damage.add === "string" ? ` + ${words.ability(grant.damage.add)}` : "";
        parts.push(`${dice ? diceText(dice) : "?"}${add} ${words.of("damage_types", grant.damage.type)}`);
      }
      return `Дія «${str(grant.name) ?? NOT_SET}»${parts.length > 0 ? ` (${parts.join("; ")})` : ""}`;
    }
    case "feature": {
      const uses = usesText(grant);
      return `Уміння «${str(grant.name) ?? NOT_SET}»${uses ? ` (${uses})` : ""}`;
    }
    case "note":
      return `Примітка (${words.of("note_places", grant.place)}): ${str(grant.text) ?? NOT_SET}`;
    default:
      return String(grant.type);
  }
}

/** When a grant applies, if it says: «з 5-го рівня», «до 10-го рівня», «коли налаштовано». */
function conditionText(grant: Grant): string[] {
  const parts: string[] = [];
  const level = int(grant.level);
  const levelMax = int(grant.level_max);
  if (level !== null) parts.push(`з ${level}-го рівня`);
  if (levelMax !== null) parts.push(`до ${levelMax}-го рівня`);
  const active = ACTIVE_OPTIONS.find((option) => option.value === grant.active);
  if (active) parts.push(`коли ${active.label}`);
  return parts;
}

/** The charges of an item: «Заряди: 7 (на світанку: 1к6+1)». */
function chargesText(charges: unknown): string | null {
  if (!isObject(charges)) return null;
  const max = int(charges.max) ?? "?";
  const recharge = isObject(charges.recharge) ? charges.recharge : {};
  if (recharge.on === "never") return `Заряди: ${max} (витратні, не відновлюються)`;
  const on = RECHARGE_OPTIONS.find((option) => option.value === recharge.on)?.label ?? NOT_SET;
  const amount = recharge.amount;
  const howMany =
    amount === "all" ? "усі" : typeof amount === "number" ? String(amount) : typeof amount === "string" ? diceText(amount) : null;
  return `Заряди: ${max} (${on}${howMany ? `: ${howMany}` : ""})`;
}

/**
 * The rows the sheet will show for a block, each with where it comes from: «КЗ +1 — від предмета «Плащ»»,
 * «Темний зір 60 фт — від предмета «Окуляри»». Distances in feet, as the card and the book write them.
 */
export function effectsPreview(effects: Effects | null, source: string, labels: PreviewLabels = {}): string[] {
  if (!effects) return [];
  const rows: string[] = [];
  const charges = chargesText(effects.charges);
  if (charges) rows.push(`${charges} — ${source}`);
  for (const grant of effects.grants) {
    const condition = conditionText(grant);
    const text = grantText(grant, labels);
    rows.push(`${text}${condition.length > 0 ? ` (${condition.join(", ")})` : ""} — ${source}`);
  }
  return rows;
}

/** At most `limit` names, «…» for the rest. */
function some(names: string[], limit = 2): string {
  return names.length > limit ? `${names.slice(0, limit).join(", ")}…` : names.join(", ");
}

/**
 * One grant as a short chip of a catalog result: «КЗ +1», «Темний зір 60 фт», «Опір: вогонь», «Вогняна куля». The
 * catalog sends a grant cut down to these keys (no texts, at most three keys of a list, `choose` as its count only, but a
 * bonus's with its targets: «Пасивна навичка на вибір: Спостережливість, Розслідування… +2»).
 * An own language in a language grant's keys comes as `{"custom": {"name_uk"}}` and is named so.
 */
export function chipText(grant: Grant, labels: PreviewLabels = {}): string {
  const words = new Words(labels);
  const value = int(grant.value);
  switch (grant.type) {
    case "ability": {
      const subject = grant.choose !== undefined ? "Характеристика" : words.ability(grant.ability);
      if (grant.mode === "set") return `${subject} ${value ?? "?"}`;
      if (grant.mode === "max") return `${subject}: максимум ${value ?? "?"}`;
      return `${subject} ${value !== null ? signed(value) : "?"}`;
    }
    case "armor_class": {
      if (grant.mode !== "base") return `КЗ ${value !== null ? signed(value) : "?"}`;
      const add = listOf(grant.add).map((key) => ` + ${words.ability(key)}`).join("");
      return `КЗ ${value ?? "?"}${add}`;
    }
    case "speed": {
      const movement = capital(words.of("movements", grant.movement));
      if (grant.mode === "equal_walk") return `${movement} = ходьба`;
      return `${movement} ${grant.mode === "set" ? (value ?? "?") : value !== null ? signed(value) : "?"} фт`;
    }
    case "sense": {
      const range = int(grant.range);
      return `${capital(words.of("senses", grant.sense))} ${grant.mode === "bonus" ? "+" : ""}${range ?? "?"} фт`;
    }
    case "proficiency": {
      const category = typeof grant.category === "string" ? grant.category : "";
      const degree = grant.degree === "expertise" ? "Компетентність" : "Володіння";
      const list = PROFICIENCY_LIST[category];
      const keys = keysOf(grant.keys).map((key) => (list ? words.of(list, key) : String(key)));
      const what = grant.choose !== undefined || keys.length === 0 ? (PROFICIENCY_CATEGORY[category] ?? category) : some(keys);
      return `${degree}: ${what}`;
    }
    case "defense": {
      const mode = DEFENSE[typeof grant.mode === "string" ? grant.mode : ""] ?? "Захист";
      const damage = listOf(grant.damage).map((key) => words.of("damage_types", key));
      const conditions = listOf(grant.conditions).map((key) => words.of("conditions", key));
      const what = some([...damage, ...conditions]);
      return what ? `${mode}: ${what}` : mode;
    }
    case "bonus": {
      if (grant.choose === undefined) return `${words.of("bonus_targets", grant.target)} ${scalingText(grant.value)}`;
      const { subject, names } = bonusChoice(grant, words);
      return `${subject} на вибір${names.length > 0 ? `: ${some(names)}` : ""} ${scalingText(grant.value)}`;
    }
    case "advantage":
      return `${grant.disadvantage === true ? "Завада" : "Перевага"}: ${words.of("advantage_targets", grant.on)}`;
    case "spell":
      return grant.choose !== undefined ? "Закляття на вибір" : capital(words.spell(grant.spell));
    case "spell_list":
      return "Список заклять";
    case "action":
    case "feature":
      return str(grant.name) ?? (grant.type === "action" ? "Дія" : "Уміння");
    default:
      return String(grant.type);
  }
}

/** «7 зарядів · світанок» (витратні: «3 заряди · витратні»). */
export function chargesChip(max: unknown, on: unknown): string | null {
  const n = int(max);
  if (n === null) return null;
  if (on === "never") return `${chargesWord(n)} · витратні`;
  const when = typeof on === "string" ? PER_SHORT[on] : undefined;
  return when ? `${chargesWord(n)} · ${when}` : chargesWord(n);
}
