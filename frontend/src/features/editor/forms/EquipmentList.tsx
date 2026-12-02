import { useEffect, useId, useRef } from "react";

import { Button } from "../../../brand";
import type { Errors } from "../draft";

type Entry = Record<string, unknown>;

export interface EquipmentListProps {
  /** The contract's `starting_equipment` (dnd 2a1ff49, `homebrew.background_mechanics`): groups `{"_": […]}`, given
   * without a choice, and `{"a": […], "b": […], …}`, the player's pick of one; an entry is `{item, quantity?}`,
   * `{equipment_type, except?, quantity?, text_uk?}`, `{special, text_uk, quantity?}` or `{money}`. */
  value: unknown[];
  onChange: (value: unknown[]) => void;
  /** The form's problems by the server's paths; the list shows the ones under `path`, a row's named «Рядок N». */
  errors?: Errors;
  /** Where the list is in the draft (`mechanics.starting_equipment.<group>._.<row>` is a row of the list). */
  path?: string;
}

/** Ukrainian letters of the options of a pick (ДСТУ 3008: no ґ, є, з, і, ї, й, о, ч, ь). */
const LETTERS = "абвгдежиклмнпрстуфхцшщюя";
/** dnd's Ukrainian names of the kinds of equipment (`characters/domain/starting_equipment.py`). */
const EQUIPMENT_TYPES: Record<string, string> = {
  toolArtisan: "ремісничі інструменти",
  instrumentMusical: "музичний інструмент",
  setGaming: "ігровий набір",
  weaponSimple: "проста зброя",
  weaponSimpleMelee: "проста зброя ближнього бою",
  weaponMartial: "воєнна зброя",
  weaponMartialMelee: "воєнна зброя ближнього бою",
  focusSpellcastingArcane: "магічна фокусувальна річ",
};
const COINS: Record<string, string> = { pp: "пм", gp: "зм", ep: "ем", sp: "ср", cp: "мм" };

const isEntry = (value: unknown): value is Entry => typeof value === "object" && value !== null && !Array.isArray(value);
const textOf = (value: unknown) => (typeof value === "string" && value.trim() ? value : null);
const quantityOf = (entry: Entry) => (typeof entry.quantity === "number" ? entry.quantity : 1);
const isPlain = (group: unknown): group is { _: unknown[] } =>
  isEntry(group) && Object.keys(group).length === 1 && Array.isArray(group._);
/** An item's name as dnd's compendium has it (and the server holds it to): in lower case, no spaces at its ends. */
const itemName = (name: string) => name.trim().toLowerCase();

/** `groups` with every item's name `itemName`d, in every group; null when every name is already. */
function withItemNames(groups: unknown[]): unknown[] | null {
  let changed = false;
  const fix = (entry: unknown) => {
    if (!isEntry(entry) || typeof entry.item !== "string" || entry.item === itemName(entry.item)) return entry;
    changed = true;
    return { ...entry, item: itemName(entry.item) };
  };
  const next = groups.map((group) =>
    isEntry(group)
      ? Object.fromEntries(Object.entries(group).map(([key, entries]) => [key, Array.isArray(entries) ? entries.map(fix) : entries]))
      : group,
  );
  return changed ? next : null;
}

/** The problems under `path`, one line each: a row of the list (`<path>.<plainAt>._.<row>…`) as «Рядок N: …». */
function messagesOf(errors: Errors, path: string, plainAt: number): string | undefined {
  const rows = `${path}.${plainAt}._.`;
  const found = Object.keys(errors)
    .filter((key) => key === path || key.startsWith(`${path}.`))
    .map((key) => {
      const row = plainAt >= 0 && key.startsWith(rows) ? /^\d+/.exec(key.slice(rows.length)) : null;
      return row ? `Рядок ${Number(row[0]) + 1}: ${errors[key]}` : errors[key];
    });
  return found.length > 0 ? found.join(" ") : undefined;
}

/** How the sheet shows an entry: its `text_uk`, else the item or the special; a kind of equipment by dnd's name. */
function entryLabel(entry: unknown): string {
  if (!isEntry(entry)) return String(entry);
  if (isEntry(entry.money)) {
    return Object.entries(entry.money)
      .map(([coin, amount]) => `${String(amount)} ${COINS[coin] ?? coin}`)
      .join(", ");
  }
  let label = textOf(entry.text_uk) ?? textOf(entry.item) ?? textOf(entry.special) ?? "";
  if (!label && typeof entry.equipment_type === "string") {
    const kind = EQUIPMENT_TYPES[entry.equipment_type] ?? entry.equipment_type;
    const except = Array.isArray(entry.except) ? entry.except.filter((name) => typeof name === "string") : [];
    label = `${kind} (на вибір${except.length > 0 ? `, крім ${except.join(", ")}` : ""})`;
  }
  const quantity = quantityOf(entry);
  return quantity > 1 ? `${quantity} × ${label}` : label;
}

/** A pick, read-only: «Вибір: а) … б) …»; an option of several entries joined by «і». */
function choiceLabel(group: Entry): string {
  const options = Object.keys(group)
    .sort()
    .map((key, index) => {
      const entries = Array.isArray(group[key]) ? (group[key] as unknown[]) : [];
      return `${LETTERS[index] ?? key}) ${entries.map(entryLabel).join(" і ")}`;
    });
  return `Вибір: ${options.join(" ")}`;
}

/** Starting equipment. The first group given without a choice is the list to edit: an item's name and how many; its
 * other lines (money, a special line, a kind of equipment) are shown and kept in their place. Every other group is
 * kept as it is, a pick listed read-only. An item's name is put in lower case as it is typed and trimmed when its
 * field is left; a list loaded with names that are not (an older draft's «Torch», « rope ») is fixed at once, so
 * the publish never refuses them. */
export function EquipmentList({ value, onChange, errors = {}, path = "mechanics.starting_equipment" }: EquipmentListProps) {
  const id = useId();
  const plainAt = value.findIndex(isPlain);
  const plain = plainAt >= 0 ? (value[plainAt] as { _: unknown[] })._ : [];
  const rows: Entry[] = plain.map((entry) => (isEntry(entry) ? entry : {}));
  // What this list last saved: a value that is not it came from outside (a draft loaded, a copy restored).
  const saved = useRef<unknown[] | null>(null);
  const emit = (groups: unknown[]) => {
    saved.current = groups;
    onChange(groups);
  };
  const emitRef = useRef(emit);
  emitRef.current = emit;
  useEffect(() => {
    if (value === saved.current) return; // what is being typed is trimmed when its field is left, not here
    const fixed = withItemNames(value);
    if (fixed) emitRef.current(fixed);
  }, [value]);
  const save = (next: Entry[]) => {
    const groups = [...value];
    if (plainAt >= 0 && next.length > 0) groups[plainAt] = { _: next };
    else if (plainAt >= 0) groups.splice(plainAt, 1);
    else if (next.length > 0) groups.unshift({ _: next });
    emit(groups);
  };
  const error = messagesOf(errors, path, plainAt);
  const change = (index: number, patch: Entry) => save(rows.map((row, at) => (at === index ? { ...row, ...patch } : row)));
  const remove = (index: number) => save(rows.filter((_, at) => at !== index));
  const others = value.filter((group, index): group is Entry => index !== plainAt && isEntry(group));
  const numbers = rows.map((_, index) => rows.slice(0, index + 1).filter((row) => typeof row.item === "string").length);

  return (
    <fieldset className="vo-fieldset vo-field">
      <legend className="vo-label">Стартове спорядження</legend>
      <ul className="app-equipment">
        {rows.map((row, index) =>
          typeof row.item === "string" ? (
            <li key={index} className="app-equipment-row">
              <input
                className="vo-input"
                aria-label={`Предмет ${numbers[index]}`}
                value={row.item}
                onChange={(event) => change(index, { item: event.target.value.toLowerCase() })}
                onBlur={(event) => {
                  if (event.target.value !== itemName(event.target.value)) change(index, { item: itemName(event.target.value) });
                }}
              />
              <input
                className="vo-input app-equipment-qty"
                type="number"
                min={1}
                step={1}
                inputMode="numeric"
                aria-label={`Кількість ${numbers[index]}`}
                value={quantityOf(row)}
                onChange={(event) => change(index, { quantity: Math.max(1, Math.trunc(Number(event.target.value)) || 1) })}
              />
              <Button
                type="button"
                variant="ghost"
                className="vo-btn-sm"
                aria-label={`Прибрати предмет ${numbers[index]}`}
                onClick={() => remove(index)}
              >
                Прибрати
              </Button>
            </li>
          ) : (
            <li key={index} className="app-equipment-row">
              <span className="app-equipment-fixed">{entryLabel(row)}</span>
              <Button
                type="button"
                variant="ghost"
                className="vo-btn-sm"
                aria-label={`Прибрати «${entryLabel(row)}»`}
                onClick={() => remove(index)}
              >
                Прибрати
              </Button>
            </li>
          ),
        )}
      </ul>
      {others.length > 0 ? (
        <ul className="app-equipment-groups">
          {others.map((group, index) => (
            <li key={index}>{isPlain(group) ? `Також: ${group._.map(entryLabel).join(", ")}` : choiceLabel(group)}</li>
          ))}
        </ul>
      ) : null}
      <div className="vo-actions">
        <Button type="button" variant="secondary" className="vo-btn-sm" onClick={() => save([...rows, { item: "", quantity: 1 }])}>
          Додати предмет
        </Button>
      </div>
      {error ? (
        <p className="vo-error" id={`${id}-err`}>
          {error}
        </p>
      ) : (
        <p className="vo-hint">Назви англійською, як у довіднику (lantern, hooded), щоб лист знайшов предмет.</p>
      )}
    </fieldset>
  );
}
