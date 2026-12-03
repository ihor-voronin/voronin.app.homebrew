// The card's header and key data per category, in Ukrainian: the same words as the PNG card
// (src/homebrew/cards/domain/facts.py), so the screen and the picture say the same. What the author left
// empty is skipped.

export const CATEGORY_UK: Record<string, string> = {
  class: "Клас",
  subclass: "Підклас",
  species: "Вид",
  background: "Передісторія",
  feat: "Риса",
  optionalfeature: "Додаткова риса",
  spell: "Закляття",
  item: "Предмет",
};
export const SCHOOLS: Record<string, string> = {
  abjuration: "Захист",
  conjuration: "Виклик",
  divination: "Передбачення",
  enchantment: "Зачарування",
  evocation: "Втілення",
  illusion: "Ілюзія",
  necromancy: "Некромантія",
  transmutation: "Перетворення",
};
export const RARITIES: Record<string, string> = {
  none: "Звичайний",
  common: "Звичайний",
  uncommon: "Незвичайний",
  rare: "Рідкісний",
  "very rare": "Дуже рідкісний",
  legendary: "Легендарний",
  artifact: "Артефакт",
  varies: "Різна",
  unknown: "Невідома",
};
export const ITEM_TYPES: Record<string, string> = {
  weapon: "Зброя",
  armor: "Обладунок",
  shield: "Щит",
  potion: "Зілля",
  ring: "Перстень",
  rod: "Жезл",
  scroll: "Сувій",
  staff: "Посох",
  wand: "Паличка",
  "wondrous item": "Дивовижний предмет",
  "adventuring gear": "Спорядження",
  tool: "Інструмент",
  ammunition: "Боєприпаси",
};
export const SIZES: Record<string, string> = {
  tiny: "Крихітний",
  small: "Малий",
  medium: "Середній",
  large: "Великий",
  huge: "Величезний",
  gargantuan: "Гігантський",
};
const ABILITIES: Record<string, string> = { str: "Сил", dex: "Спр", con: "Тіл", int: "Інт", wis: "Мдр", cha: "Хар" };
const CASTERS: Record<string, string> = {
  none: "Немає",
  full: "Повний",
  "1/2": "Половинний",
  "1/3": "Третинний",
  pact: "Пакт",
};
export const CLASSES: Record<string, string> = {
  barbarian: "Варвар",
  bard: "Бард",
  cleric: "Жрець",
  druid: "Друїд",
  fighter: "Воїн",
  monk: "Монах",
  paladin: "Паладин",
  ranger: "Рейнджер",
  rogue: "Негідник",
  sorcerer: "Чародій",
  warlock: "Чаклун",
  wizard: "Маг",
};

export interface Fact {
  label: string;
  value: string;
}

type Data = Record<string, unknown>;

export interface FactsInput {
  category: string;
  data: Data;
  mechanics: Data | null;
  /** dnd's Ukrainian label of each language key (`GET /reference/keys` → `languages`), for «Мови»; `null` while they
   * load (the line waits, so a raw key never flashes); left out: the keys as they are. */
  languageLabels?: Record<string, string> | null;
}

/** The category line: `Закляття · 2-й рівень`, `Предмет · Рідкісний`. */
export function subtitle({ category, data }: FactsInput): string {
  const parts = [CATEGORY_UK[category] ?? category];
  if (category === "spell") {
    const level = levelText(data.level, true);
    if (level) parts.push(level === "Замовляння" ? level : `${level} рівень`);
  } else if (category === "item") {
    const rarity = mapped(data.rarity, RARITIES);
    if (rarity) parts.push(rarity);
  } else if (category === "subclass") {
    const level = levelText(data.level);
    if (level) parts.push(`${level} рівень`);
  }
  return parts.join(" · ");
}

/** The key data of the category, in reading order; empty values are left out. */
export function facts({ category, data, mechanics, languageLabels }: FactsInput): Fact[] {
  const m = mechanics ?? {};
  let rows: [string, string | null][];
  switch (category) {
    case "spell":
      rows = [
        ["Рівень", levelText(data.level, true)],
        ["Школа", mapped(data.school, SCHOOLS)],
        ["Час накладання", text(data.casting_time)],
        ["Дистанція", text(data.range)],
        ["Компоненти", text(data.components)],
        ["Тривалість", text(data.duration)],
      ];
      break;
    case "item":
      rows = [
        ["Тип", mapped(data.item_type, ITEM_TYPES)],
        ["Рідкість", mapped(data.rarity, RARITIES)],
        ["Налаштування", text(data.attunement)],
      ];
      break;
    case "class": {
      const saves = Array.isArray(m.saving_throws) ? (m.saving_throws as string[]) : null;
      rows = [
        ["Кістка здоровʼя", typeof m.hit_die === "number" ? `к${m.hit_die}` : null],
        ["Рятівні кидки", saves && saves.length ? text(saves.map((a) => ABILITIES[a] ?? a)) : null],
        ["Заклинач", mechanics ? mapped(m.caster_progression || "none", CASTERS) : null],
      ];
      break;
    }
    case "species":
      rows = [
        ["Розмір", mapped(data.size, SIZES)],
        ["Швидкість", typeof data.speed === "number" ? `${data.speed} фт` : null],
        ["Мови", languageLabels === null ? null : languagesText(m, languageLabels ?? {})],
      ];
      break;
    case "background":
      rows = [
        ["Особливість", text(data.feature)],
        ["Мови", languageLabels === null ? null : languagesText(m, languageLabels ?? {})],
      ];
      break;
    case "feat":
    case "optionalfeature":
      rows = [["Передумова", text(data.prerequisite)]];
      break;
    case "subclass":
      rows = [
        ["Клас", ownClass(data.class) ?? mapped(data.class, CLASSES)],
        ["Рівень", levelText(data.level)],
      ];
      break;
    default:
      rows = [];
  }
  return rows.filter((row): row is [string, string] => Boolean(row[1])).map(([label, value]) => ({ label, value }));
}

/**
 * «Мови» of a species, subspecies or background: dnd's keys by dnd's labels (a string that is not a key, as an old copy
 * may hold, as it is), the record's own languages, then «N на вибір» of any standard language and «N: <підказка>» of
 * each own pick. Mirrors `_languages` of `cards/domain/facts.py`: change both together.
 */
export function languagesText(mechanics: Data, labels: Record<string, string>): string | null {
  const parts = list(mechanics.languages)
    .filter(filled)
    .map((key) => (Object.hasOwn(labels, key) ? labels[key] : key).trim());
  for (const own of list(mechanics.languages_custom)) {
    const name = field(own, "name_uk");
    if (filled(name)) parts.push(name.trim());
  }
  const any = count(mechanics.languages_any_standard);
  if (any !== null) parts.push(`${any} на вибір`);
  for (const pick of list(mechanics.languages_custom_any)) {
    const picks = count(field(pick, "count"));
    if (picks === null) continue;
    const hint = field(pick, "text_uk");
    parts.push(filled(hint) ? `${picks}: ${hint.trim()}` : `${picks} на вибір`);
  }
  const joined = parts.join(", ");
  return joined ? joined.charAt(0).toUpperCase() + joined.slice(1) : null;
}

const list = (value: unknown): unknown[] => (Array.isArray(value) ? value : []);
const field = (value: unknown, key: string): unknown =>
  value !== null && typeof value === "object" && !Array.isArray(value) ? (value as Data)[key] : undefined;
const filled = (value: unknown): value is string => typeof value === "string" && value.trim() !== "";
/** A positive whole count; anything else (0, a boolean, a string) is none. */
const count = (value: unknown): number | null => (typeof value === "number" && Number.isInteger(value) && value > 0 ? value : null);

/** A subclass of the author's own class names it by its compendium id; the card says whose class it is instead. */
function ownClass(value: unknown): string | null {
  return typeof value === "string" && value.startsWith("homebrew/class/") ? OWN_CLASS : null;
}
export const OWN_CLASS = "Клас автора (homebrew)";

function text(value: unknown): string | null {
  if (value === null || value === undefined || value === "") return null;
  if (typeof value === "boolean") return value ? "Так" : "Ні";
  if (Array.isArray(value)) return value.map(String).join(", ") || null;
  return String(value).trim() || null;
}

function mapped(value: unknown, names: Record<string, string>): string | null {
  const raw = text(value);
  return raw === null ? null : (names[raw.toLowerCase()] ?? raw);
}

function levelText(value: unknown, cantrip = false): string | null {
  if (typeof value !== "number" || !Number.isInteger(value)) return text(value);
  return cantrip && value === 0 ? "Замовляння" : `${value}-й`;
}
