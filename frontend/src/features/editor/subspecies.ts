import { ABILITY_OPTIONS, SIZE_OPTIONS } from "./rules";
import { SKILLS } from "./skills";

const HOMEBREW_SPECIES = /^homebrew\/species\/(hb-[a-z0-9]{10})$/;

/** The entry id of a homebrew species a `subrace_of` names, or `null` for a book species or nothing. */
export function parentEntryId(subraceOf: unknown): string | null {
  const match = typeof subraceOf === "string" ? HOMEBREW_SPECIES.exec(subraceOf) : null;
  return match ? match[1] : null;
}

/** One line of the parent's numbers as the editor shows them («Швидкість»: «30 футів»). */
export interface ParentLine {
  label: string;
  value: string;
}

const list = (value: unknown): string[] =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
/** The objects of a list (an own language `{name_en, name_uk}`, a hinted pick `{count, text_uk}`). */
const rows = (value: unknown): Record<string, unknown>[] =>
  Array.isArray(value) ? value.filter((item): item is Record<string, unknown> => typeof item === "object" && item !== null && !Array.isArray(item)) : [];
const count = (value: unknown): number => (typeof value === "number" && Number.isInteger(value) ? value : 0);
const sizeLabel = (size: string) => SIZE_OPTIONS.find((option) => option.value === size)?.label ?? size;
const abilityLabel = (ability: string) => ABILITY_OPTIONS.find((option) => option.value === ability)?.label ?? ability;
const skillLabel = (skill: string) => SKILLS.find((item) => item.key === skill)?.label ?? skill;
const signed = (amount: number) => (amount > 0 ? `+${amount}` : String(amount));

/** «common, elvish; ще 1 на вибір», or `null` when there is neither. */
function withAny(words: string[], any: number): string | null {
  const parts = [...(words.length > 0 ? [words.join(", ")] : []), ...(any > 0 ? [`ще ${any} на вибір`] : [])];
  return parts.length > 0 ? parts.join("; ") : null;
}

/**
 * The parent's numbers a subspecies inherits (its mechanics record: dnd's species from `GET /reference/species`, or a
 * homebrew species' published version), as lines for the read-only block «від батьківського виду». The builder
 * merges them with the subspecies' own at publishing: the fixed bonuses add up, the lists join, the counts add, the
 * larger darkvision wins, and the size, speed and the bonus to choose are the parent's where the subspecies says none.
 */
export function parentLines(mechanics: Record<string, unknown>): ParentLine[] {
  const lines: ParentLine[] = [];
  const add = (label: string, value: string | null) => {
    if (value) lines.push({ label, value });
  };
  const sizes = list(mechanics.size);
  add("Розмір", sizes.length > 0 ? sizes.map(sizeLabel).join(" або ") : "не вказано");
  add("Швидкість", typeof mechanics.speed === "number" ? `${mechanics.speed} футів` : "не вказано");
  const fixed = mechanics.ability_fixed && typeof mechanics.ability_fixed === "object" ? mechanics.ability_fixed : {};
  const bonuses = Object.entries(fixed as Record<string, unknown>)
    .filter(([, amount]) => typeof amount === "number" && amount !== 0)
    .map(([ability, amount]) => `${abilityLabel(ability)} ${signed(amount as number)}`);
  add("Бонуси характеристик", bonuses.length > 0 ? bonuses.join(", ") : "немає");
  const choice = mechanics.ability_choice as { count?: unknown; amount?: unknown; from?: unknown } | null | undefined;
  if (choice && typeof choice === "object") {
    const from = list(choice.from);
    const where = from.length > 0 ? ` (з: ${from.map(abilityLabel).join(", ")})` : "";
    add("Бонус на вибір", `+${count(choice.amount) || 1} до характеристик на вибір: ${count(choice.count) || 1}${where}`);
  }
  add("Темнозір", count(mechanics.darkvision) > 0 ? `${count(mechanics.darkvision)} футів` : "немає");
  add("Опори", list(mechanics.resistances).join(", ") || null);
  const own = list(rows(mechanics.languages_custom).map((row) => row.name_uk));
  const hinted = rows(mechanics.languages_custom_any).map((row) => {
    const hint = typeof row.text_uk === "string" && row.text_uk.trim() ? ` (${row.text_uk.trim()})` : "";
    return `ще ${count(row.count) || 1} на вибір${hint}`;
  });
  const languages = withAny([...list(mechanics.languages), ...own], count(mechanics.languages_any_standard));
  add("Мови", [...(languages ? [languages] : []), ...hinted].join("; ") || null);
  add("Навички", withAny(list(mechanics.skill_proficiencies).map(skillLabel), count(mechanics.skill_any)));
  add("Зброя", list(mechanics.weapon_proficiencies).join(", ") || null);
  add("Інструменти", withAny(list(mechanics.tool_proficiencies), count(mechanics.tools_any)));
  return lines;
}
