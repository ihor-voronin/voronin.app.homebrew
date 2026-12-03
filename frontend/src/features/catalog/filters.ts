// The catalog's filters: the values the server knows for each (`effect_facets`, `kind_facets`), with the page's
// words, and what the address may say of them. The words are the card's (`card/facts.ts`: schools, item types, sizes,
// classes) and dnd's pinned labels (skills and abilities: `GET /reference/keys` on the page; the fallbacks here are the
// same labels, `contract/dnd-reference.json` → `labels`).

import {
  ANY_FILTERS,
  type CatalogParams,
  type EffectFilter,
  type Filter,
  filtersOf,
  type KindFilter,
  kindFiltersOf,
} from "../../api/catalog";
import type { Category } from "../../api/client";
import { CLASSES, ITEM_TYPES, SCHOOLS, SIZES } from "../card/facts";

export type Option = { value: string; label: string };

const YES_NO: Option[] = [
  { value: "1", label: "Так" },
  { value: "0", label: "Ні" },
];
const HAS: Option[] = [
  { value: "1", label: "Є" },
  { value: "0", label: "Немає" },
];
const entries = (words: Record<string, string>): Option[] => Object.entries(words).map(([value, label]) => ({ value, label }));

/** The values the server knows for each effect filter (`effect_facets`), with the page's words. */
export const FILTER_OPTIONS: Record<Exclude<EffectFilter, "spell">, Option[]> = {
  effect: [
    { value: "armor_class", label: "Клас захисту" },
    { value: "ability", label: "Характеристики" },
    { value: "speed", label: "Швидкість" },
    { value: "sense", label: "Чуття" },
    { value: "proficiency", label: "Володіння" },
    { value: "defense", label: "Опори й імунітети" },
    { value: "bonus", label: "Бонуси" },
    { value: "advantage", label: "Перевага" },
    { value: "spell", label: "Закляття" },
    { value: "spell_list", label: "Список заклять класу" },
    { value: "action", label: "Дії" },
    { value: "feature", label: "Уміння" },
    { value: "note", label: "Примітки" },
  ],
  coverage: [
    { value: "full", label: "Так, усе" },
    { value: "partial", label: "Частково" },
    { value: "none", label: "Лише текст" },
  ],
  tag: [
    { value: "movement", label: "Рух" },
    { value: "senses", label: "Чуття" },
    { value: "charges", label: "Заряди" },
    { value: "spells", label: "Закляття" },
    { value: "protection", label: "Захист" },
    { value: "consumable", label: "Витратний" },
  ],
  attunement: [
    { value: "1", label: "Потрібне" },
    { value: "0", label: "Не потрібне" },
  ],
  charges: HAS,
  magic_bonus: [
    { value: "1", label: "+1" },
    { value: "2", label: "+2" },
    { value: "3", label: "+3" },
  ],
  base: [
    { value: "armor", label: "Обладунок" },
    { value: "shield", label: "Щит" },
    { value: "weapon", label: "Зброя" },
    { value: "ammunition", label: "Боєприпаси" },
    { value: "other", label: "Інше" },
  ],
};
export const EFFECT_LABELS: Record<EffectFilter, { label: string; any: string }> = {
  effect: { label: "Що дає", any: "Будь-що" },
  coverage: { label: "Автоматично на листі", any: "Будь-як" },
  tag: { label: "Тег", any: "Будь-який" },
  spell: { label: "Закляття, яке дає", any: "Будь-яке" },
  attunement: { label: "Налаштування", any: "Будь-яке" },
  charges: { label: "Заряди", any: "Будь-які" },
  magic_bonus: { label: "Магічний бонус", any: "Будь-який" },
  base: { label: "Базовий предмет", any: "Будь-який" },
};

/** dnd's skills (its 18 and A5E's culture, engineering) and abilities with dnd's labels, in the contract's order: what
 * the selects show until `GET /reference/keys` answers (it says the same). */
export const DND_SKILLS: Option[] = [
  { value: "athletics", label: "Атлетика" },
  { value: "acrobatics", label: "Акробатика" },
  { value: "sleight_of_hand", label: "Спритність рук" },
  { value: "stealth", label: "Скритність" },
  { value: "arcana", label: "Магія" },
  { value: "history", label: "Історія" },
  { value: "investigation", label: "Розслідування" },
  { value: "nature", label: "Природа" },
  { value: "religion", label: "Релігія" },
  { value: "culture", label: "Культура" },
  { value: "engineering", label: "Інженерія" },
  { value: "animal_handling", label: "Поводження з тваринами" },
  { value: "insight", label: "Проникливість" },
  { value: "medicine", label: "Медицина" },
  { value: "perception", label: "Спостережливість" },
  { value: "survival", label: "Виживання" },
  { value: "deception", label: "Обман" },
  { value: "intimidation", label: "Залякування" },
  { value: "performance", label: "Виступ" },
  { value: "persuasion", label: "Переконання" },
];
export const DND_ABILITIES: Option[] = [
  { value: "str", label: "Сила" },
  { value: "dex", label: "Спритність" },
  { value: "con", label: "Статура" },
  { value: "int", label: "Інтелект" },
  { value: "wis", label: "Мудрість" },
  { value: "cha", label: "Харизма" },
];
/** The usual walking speeds of the books' species (feet). The server takes any whole number up to 120, but has no list
 * of the speeds present, so the select offers these (and keeps a chosen one from a link). */
export const SPEEDS = [20, 25, 30, 35, 40, 50];
export const MAX_SPEED = 120;

/** The section «Властивості й джерело»: a kind's own filters, source and system (author is a chip, not a select). */
export type OwnFilter = KindFilter | Exclude<(typeof ANY_FILTERS)[number], "author">;

export const FILTER_DEFS: Record<OwnFilter, { label: string; any: string; options: Option[] }> = {
  school: { label: "Школа", any: "Будь-яка", options: entries(SCHOOLS) },
  class: { label: "Клас", any: "Будь-який", options: [...entries(CLASSES), { value: "artificer", label: "Артифіцер" }] },
  ritual: { label: "Ритуал", any: "Будь-яке", options: YES_NO },
  concentration: { label: "Концентрація", any: "Будь-яке", options: YES_NO },
  cast: {
    label: "Час накладання",
    any: "Будь-який",
    options: [
      { value: "action", label: "Дія" },
      { value: "bonus", label: "Бонусна дія" },
      { value: "reaction", label: "Реакція" },
      { value: "longer", label: "Довше (хвилини, години)" },
      { value: "other", label: "Інше" },
    ],
  },
  type: { label: "Тип предмета", any: "Будь-який", options: entries(ITEM_TYPES) },
  subrace: {
    label: "Вид чи підвид",
    any: "Будь-який",
    options: [
      { value: "base", label: "Основний вид" },
      { value: "sub", label: "Підвид" },
    ],
  },
  size: { label: "Розмір", any: "Будь-який", options: entries(SIZES) },
  speed: { label: "Швидкість", any: "Будь-яка", options: SPEEDS.map((feet) => ({ value: String(feet), label: `${feet} фт` })) },
  darkvision: { label: "Темний зір", any: "Будь-який", options: HAS },
  prerequisite: { label: "Передумова", any: "Будь-яка", options: HAS },
  ability: { label: "Характеристика", any: "Будь-яка", options: DND_ABILITIES },
  feature_type: {
    label: "Різновид",
    any: "Будь-який",
    options: [
      { value: "eldritch invocation", label: "Містичний виклик" },
      { value: "fighting style", label: "Бойовий стиль" },
      { value: "maneuver", label: "Маневр" },
      { value: "metamagic", label: "Метамагія" },
      { value: "infusion", label: "Інфузія" },
      { value: "rune", label: "Руна" },
      { value: "pact boon", label: "Дар угоди" },
      { value: "elemental discipline", label: "Стихійна дисципліна" },
    ],
  },
  skill: { label: "Навичка", any: "Будь-яка", options: DND_SKILLS },
  source: {
    label: "Джерело",
    any: "Будь-яке",
    options: [
      { value: "open", label: "Відкриті матеріали" },
      { value: "players", label: "Гравці" },
    ],
  },
  system: {
    label: "Система правил",
    any: "Будь-яка",
    options: [
      { value: "5e-2014", label: "5e (2014)" },
      { value: "a5e", label: "Advanced 5th Edition" },
      { value: "5e-2024", label: "5e (2024)" },
    ],
  },
};

/** The section's filters for the kind: its own, then source and system. */
export function ownFiltersOf(kind: Category | null): OwnFilter[] {
  return [...kindFiltersOf(kind), "source", "system"];
}

/** A book spell as the `spell` filter names it: its English name lowercased (the server's `spell_key`). */
export const spellKey = (nameEn: string): string => nameEn.trim().replace(/\s+/g, " ").toLowerCase();
const SPELL_KEY = /^(hb-[a-z2-7]{10}|[a-z][a-z0-9 '’/:-]{0,79})$/;
/** A homebrew class a subclass belongs to (`kind_facets.HOMEBREW_CLASS`). */
export const HOMEBREW_CLASS = /^homebrew\/class\/hb-[a-z2-7]{10}$/;
/** An author's public handle (`authors.HANDLE`). */
const HANDLE = /^a[a-z2-7]{10}$/;
const SPEED = /^(0|[1-9][0-9]{0,2})$/;

/** The filter's value from the address, or null when the server would refuse it (unknown, or not for this kind). */
export function filterValue(name: Filter, raw: string | null, kind: Category | null): string | null {
  if (!raw || !filtersOf(kind).includes(name)) return null;
  if (name === "spell") return SPELL_KEY.test(raw) ? raw : null;
  if (name === "author") return HANDLE.test(raw) ? raw : null;
  if (name === "speed") return SPEED.test(raw) && Number(raw) <= MAX_SPEED ? raw : null;
  if (name === "class" && HOMEBREW_CLASS.test(raw)) return kind === "subclass" ? raw : null; // a spell's lists are dnd's
  const options = name in FILTER_OPTIONS ? FILTER_OPTIONS[name as keyof typeof FILTER_OPTIONS] : FILTER_DEFS[name as OwnFilter].options;
  return options.some((option) => option.value === raw) ? raw : null;
}

/** How many of these filters are set. */
export const countSet = (params: CatalogParams, names: readonly Filter[]): number => names.filter((name) => params[name]).length;
