import { useEffect, useId, useState } from "react";

import { Button } from "../../../brand";
import type { Errors } from "../draft";
import { Counter } from "../fields";
import { lengthOf, MAX_SHORT, tooLong } from "../limits";

type Entry = Record<string, unknown>;

export interface EquipmentListProps {
  /** The contract's `starting_equipment` (dnd 2a1ff49, `homebrew.background_mechanics`): groups `{"_": […]}`, given
   * without a choice, and `{"a": […], "b": […], …}`, the player's pick of one; an entry is `{item, quantity?}`,
   * `{equipment_type, except?, quantity?, text_uk?}`, `{special, text_uk, quantity?}` or `{money}`. */
  value: unknown[];
  onChange: (value: unknown[]) => void;
  /** The form's problems by the server's paths; the list shows the ones under `path`, a row's named «Рядок N», and a
   * group shown read-only shows its own under it («Варіант а, предмет 1: …»). */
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

/** The problems under `path`, one line each: a row of the list (`<path>.<plainAt>._.<row>…`) as «Рядок N: …». A
 * problem inside another group (`<path>.<group>.<…>`) is that group's (`groupMessages`), not the list's. */
function messagesOf(errors: Errors, path: string, plainAt: number, groups: number[]): string | undefined {
  const rows = `${path}.${plainAt}._.`;
  const found = Object.keys(errors)
    .filter((key) => key === path || key.startsWith(`${path}.`))
    .filter((key) => !groups.some((at) => key.startsWith(`${path}.${at}.`)))
    .map((key) => {
      const row = plainAt >= 0 && key.startsWith(rows) ? /^\d+/.exec(key.slice(rows.length)) : null;
      return row ? `Рядок ${Number(row[0]) + 1}: ${errors[key]}` : errors[key];
    });
  return found.length > 0 ? found.join(" ") : undefined;
}

/** A group's key that stays with the group when one before it is taken out (its content, and which copy of that
 * content it is), so a button under the pointer is never the next group's reused one. Safe for an id. */
function groupKey(groups: unknown[], at: number): string {
  const content = JSON.stringify(groups[at]);
  const copy = groups.slice(0, at).filter((group) => JSON.stringify(group) === content).length;
  let hash = 0;
  for (const char of content) hash = (Math.imul(hash, 31) + (char.codePointAt(0) ?? 0)) | 0;
  return `${(hash >>> 0).toString(36)}-${copy}`;
}

/** What the offer says after one group is taken out. */
const removedWord = (group: unknown) => (isPlain(group) ? "Групу «Також» прибрано." : "Вибір прибрано.");

/** A message after a place and a colon: «Варіант а, предмет 1: не довше…», as `itemTooLong` says an item's. */
const lowered = (message: string) => message.charAt(0).toLowerCase() + message.slice(1);

/** Where in a group an entry is: «Варіант б, предмет 1» in a pick (its options lettered as `choiceLabel` letters
 * them), «Предмет 2» in a group given as it is. */
function placeIn(group: Entry, option: string, row: number): string {
  if (isPlain(group)) return `Предмет ${row + 1}`;
  const index = Object.keys(group).sort().indexOf(option);
  return `Варіант ${LETTERS[index] ?? option}, предмет ${row + 1}`;
}

/** The strings of an entry, at their keys (an `except` list's at `except.<i>`). */
function stringsOf(entry: Entry): [string, string][] {
  return Object.entries(entry).flatMap(([key, value]): [string, string][] => {
    if (typeof value === "string") return [[key, value]];
    if (Array.isArray(value)) return value.flatMap((item, at): [string, string][] => (typeof item === "string" ? [[`${key}.${at}`, item]] : []));
    return [];
  });
}

/**
 * The problems inside a group the form shows read-only (`<path>.<at>.<option>.<row>…`), each named by its place
 * («Варіант а, предмет 1: …»): the server's, else what is over the one-line limit now (said as the server will say
 * it), so a pick the author cannot edit here still says what blocks the publish (the way out: take the pick out).
 */
function groupMessages(errors: Errors, path: string, at: number, group: Entry): string[] {
  const prefix = `${path}.${at}.`;
  const server = Object.keys(errors)
    .filter((key) => key.startsWith(prefix))
    .map((key) => {
      const [option, row] = key.slice(prefix.length).split(".");
      return /^\d+$/.test(row ?? "") ? `${placeIn(group, option, Number(row))}: ${lowered(errors[key])}` : errors[key];
    });
  if (server.length > 0) return server;
  return Object.entries(group).flatMap(([option, entries]) =>
    (Array.isArray(entries) ? entries : []).flatMap((entry, row) =>
      (isEntry(entry) ? stringsOf(entry) : [])
        .filter(([, text]) => lengthOf(text) > MAX_SHORT)
        .map(([, text]) => `${placeIn(group, option, row)}: ${lowered(tooLong(lengthOf(text), MAX_SHORT))}`),
    ),
  );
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
 * kept as it is, a pick listed read-only: it can only be taken out whole («Прибрати», with «Повернути» until the
 * list changes again), and says what in it is too long to publish. An item's name is put in lower case as it is typed and trimmed when its
 * field is left. The list never saves on its own (opening an older draft's «Torch» saves nothing: a save would go
 * through the editor's edit and drop a pending «restore the local copy» offer); such a name is fixed by one blur,
 * or the publish names its row («Рядок N: …»). */
export function EquipmentList({ value, onChange, errors = {}, path = "mechanics.starting_equipment" }: EquipmentListProps) {
  const id = useId();
  const plainAt = value.findIndex(isPlain);
  const plain = plainAt >= 0 ? (value[plainAt] as { _: unknown[] })._ : [];
  const rows: Entry[] = plain.map((entry) => (isEntry(entry) ? entry : {}));
  const save = (next: Entry[]) => {
    const groups = [...value];
    if (plainAt >= 0 && next.length > 0) groups[plainAt] = { _: next };
    else if (plainAt >= 0) groups.splice(plainAt, 1);
    else if (next.length > 0) groups.unshift({ _: next });
    onChange(groups);
  };
  const others = value.flatMap((group, at) => (at !== plainAt && isEntry(group) ? [{ group, at }] : []));
  const error = messagesOf(
    errors,
    path,
    plainAt,
    others.map(({ at }) => at),
  );
  const change = (index: number, patch: Entry) => save(rows.map((row, at) => (at === index ? { ...row, ...patch } : row)));
  const remove = (index: number) => save(rows.filter((_, at) => at !== index));
  const numbers = rows.map((_, index) => rows.slice(0, index + 1).filter((row) => typeof row.item === "string").length);
  // A group taken out can be put back («Повернути») until the list changes again: the form cannot make a pick anew.
  // Several removals in a row are one offer: «Повернути» gives back the list as it was before the first. `first` is
  // where the first removed group was, for the focus to go back to.
  const [undo, setUndo] = useState<{ before: unknown[]; after: unknown[]; count: number; first: number } | null>(null);
  const undoable = undo !== null && JSON.stringify(undo.after) === JSON.stringify(value) ? undo : null;
  // Where the focus goes after a removal («Повернути») and after «Повернути» (the restored group's «Прибрати»): the
  // button that was focused is gone, or is the next group's.
  const [focus, setFocus] = useState<string | null>(null);
  useEffect(() => {
    if (focus === null) return;
    document.getElementById(focus)?.focus();
    setFocus(null);
  }, [focus]);
  const takeOut = (at: number) => {
    const after = value.filter((_, other) => other !== at);
    setUndo({
      before: undoable?.before ?? value,
      after,
      count: (undoable?.count ?? 0) + 1,
      first: undoable?.first ?? at,
    });
    onChange(after);
    setFocus(`${id}-undo`);
  };
  const putBack = (offer: NonNullable<typeof undoable>) => {
    onChange(offer.before);
    setUndo(null);
    setFocus(`${id}-remove-${groupKey(offer.before, offer.first)}`);
  };
  // Each kind of group numbered on its own: «вибір 1, 2», «Також 1».
  const kindNumbers = others.map(({ group }, index) =>
    others.slice(0, index + 1).filter((other) => isPlain(other.group) === isPlain(group)).length,
  );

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
                aria-describedby={`${id}-count-${index}`}
                aria-invalid={lengthOf(row.item) > MAX_SHORT ? "true" : undefined}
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
              <p className="vo-hint app-equipment-count" id={`${id}-count-${index}`}>
                <Counter length={lengthOf(row.item)} limit={MAX_SHORT} />
              </p>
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
          {others.map(({ group, at }, index) => {
            const plainGroup = isPlain(group);
            const problems = groupMessages(errors, path, at, group);
            const problemId = `${id}-group-${at}`;
            return (
              <li key={groupKey(value, at)} className="app-equipment-group">
                <span className="app-equipment-group-text">
                  {plainGroup ? `Також: ${group._.map(entryLabel).join(", ")}` : choiceLabel(group)}
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  className="vo-btn-sm"
                  id={`${id}-remove-${groupKey(value, at)}`}
                  aria-label={`Прибрати ${plainGroup ? "«Також»" : "вибір"} ${kindNumbers[index]}`}
                  aria-describedby={problems.length > 0 ? problemId : undefined}
                  onClick={() => takeOut(at)}
                >
                  Прибрати
                </Button>
                {problems.length > 0 ? (
                  <p className="vo-error app-equipment-group-error" id={problemId}>
                    {problems.join(" ")}
                  </p>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : null}
      <p className="vo-hint app-equipment-undo" role="status">
        {undoable ? (
          <>
            {undoable.count > 1 ? `Прибрано груп: ${undoable.count}.` : removedWord(undoable.before[undoable.first])}{" "}
            <Button id={`${id}-undo`} type="button" variant="ghost" className="vo-btn-sm" onClick={() => putBack(undoable)}>
              Повернути
            </Button>
          </>
        ) : null}
      </p>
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
