import type { Category } from "../api/client";

export interface Kind {
  id: Category;
  /** «Закляття», for a tag and a card (the same words as the PNG card's `CATEGORY_UK`). */
  singular: string;
  /** «Закляття», for a tab. */
  plural: string;
  /** «Створити закляття». */
  create: string;
  /** The editor has a form for it (classes, subclasses and species come with the next task). */
  editable: boolean;
  /** A line under the kind in the picker. */
  hint: string;
}

/** The kinds in the order of the library's tabs. */
export const KINDS: readonly Kind[] = [
  { id: "spell", singular: "Закляття", plural: "Закляття", create: "Створити закляття", editable: true, hint: "Рівень, школа, час, дистанція, компоненти, тривалість." },
  { id: "item", singular: "Предмет", plural: "Предмети", create: "Створити предмет", editable: true, hint: "Тип, рідкість, налаштування, вага й ціна." },
  { id: "feat", singular: "Риса", plural: "Риси", create: "Створити рису", editable: true, hint: "Назва, передумова й текст." },
  { id: "optionalfeature", singular: "Додаткова риса", plural: "Додаткові риси", create: "Створити додаткову рису", editable: true, hint: "Прийом, виклик, стиль бою: те, що клас дає на вибір." },
  { id: "background", singular: "Передісторія", plural: "Передісторії", create: "Створити передісторію", editable: true, hint: "Навички, інструменти, мови, особливість і спорядження." },
  { id: "class", singular: "Клас", plural: "Класи", create: "Створити клас", editable: false, hint: "Кістка здоров'я, вміння за рівнями, заклинання." },
  { id: "subclass", singular: "Підклас", plural: "Підкласи", create: "Створити підклас", editable: false, hint: "Вміння підкласу за рівнями." },
  { id: "species", singular: "Вид", plural: "Види", create: "Створити вид", editable: false, hint: "Розмір, швидкість, бонуси характеристик, вміння." },
];

export function kindOf(category: string): Kind | undefined {
  return KINDS.find((kind) => kind.id === category);
}

export function isCategory(value: string | null): value is Category {
  return KINDS.some((kind) => kind.id === value);
}
