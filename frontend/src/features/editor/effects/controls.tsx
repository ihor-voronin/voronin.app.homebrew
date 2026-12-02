import { useId, useState } from "react";

import type { ReferenceKeys } from "../../../api/client";
import { Checkbox, Field } from "../../../brand";
import { type Errors, errorAt } from "../draft";
import { BoundedIntField, TextField } from "../fields";
import { ABILITY_LABELS, type Active, diceText, type Grant, isObject, isScaling, parseDice, PER_OPTIONS, SCALING_OPTIONS } from "../../effects/model";

type Option = { value: string; label: string };

/** What every card gets: its grant, a way to change it, the server's problems and dnd's keys. */
export interface CardProps {
  grant: Grant;
  /** Applies a patch to the grant (`undefined` takes a key out). */
  onPatch: (patch: Record<string, unknown>) => void;
  /** The grant's path in the draft (`data.effects.grants.2`): its fields' problems are under it. */
  path: string;
  errors: Errors;
  keys: ReferenceKeys | null;
  /** An item's block (`active`, `charges` and a cost in charges are an item's only), or `null` for the others. */
  item: ItemContext | null;
}

/** What a grant of an item's block needs to know of the item: whether it has charges, needs attunement, and when the
 * block applies. */
export interface ItemContext {
  charges: boolean;
  attunement: boolean;
  active: Active;
}

/** The problem of one key of the grant (and of its parts). */
export const errorOf = ({ errors, path }: Pick<CardProps, "errors" | "path">, key: string) => errorAt(errors, `${path}.${key}`);

/** The six abilities: dnd's labels when loaded. */
export function abilityOptions(keys: ReferenceKeys | null): Option[] {
  return keys ? keys.abilities.map(({ key, label }) => ({ value: key, label })) : Object.entries(ABILITY_LABELS).map(([value, label]) => ({ value, label }));
}

/** One key from a list (no free text): a select whose «Не обрано» takes the key out. */
export function KeySelect({
  label,
  options,
  value,
  onChange,
  error,
  hint,
  required,
}: {
  label: string;
  options: Option[];
  value: unknown;
  onChange: (value: string | undefined) => void;
  error?: string;
  hint?: string;
  required?: boolean;
}) {
  return (
    <TextField
      label={label}
      options={options}
      value={typeof value === "string" ? value : null}
      onChange={(next) => onChange(next ?? undefined)}
      error={error}
      hint={hint}
      required={required}
    />
  );
}

/** Several keys from a list: the picked ones as chips (each can be taken out) and a select that adds one. */
export function KeyList({
  label,
  options,
  value,
  onChange,
  error,
  hint,
  required,
  full,
}: {
  label: string;
  options: Option[];
  value: string[];
  onChange: (value: string[]) => void;
  error?: string;
  hint?: string;
  required?: boolean;
  /** Why no key can be added (the contract's limit reached): said in place of the select. */
  full?: string;
}) {
  const id = useId();
  const left = full === undefined ? options.filter((option) => !value.includes(option.value)) : [];
  const labelOf = (key: string) => options.find((option) => option.value === key)?.label ?? key;
  const described = [error ? `${id}-err` : null, hint ? `${id}-hint` : null].filter(Boolean).join(" ") || undefined;
  return (
    <fieldset className={`vo-fieldset vo-field app-subform${required ? " app-required" : ""}`}>
      <legend className="vo-label">{label}</legend>
      {value.length > 0 ? (
        <ul className="vo-tags app-key-list" aria-label={label}>
          {value.map((key) => (
            <li key={key} className="vo-tag app-chip-tag">
              {labelOf(key)}
              <button
                type="button"
                className="app-chip-remove"
                aria-label={`Прибрати «${labelOf(key)}»`}
                onClick={() => onChange(value.filter((other) => other !== key))}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      {left.length > 0 ? (
        <select
          className="vo-select"
          aria-label={`${label}: додати`}
          aria-describedby={described}
          aria-invalid={error ? "true" : undefined}
          aria-required={required && value.length === 0 ? true : undefined}
          value=""
          onChange={(event) => {
            if (event.target.value) onChange([...value, event.target.value]);
          }}
        >
          <option value="">Додати…</option>
          {left.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      ) : null}
      {full !== undefined ? <p className="vo-hint">{full}</p> : null}
      {error ? (
        <p className="vo-error" id={`${id}-err`}>
          {error}
        </p>
      ) : null}
      {hint ? (
        <p className="vo-hint" id={`${id}-hint`}>
          {hint}
        </p>
      ) : null}
    </fieldset>
  );
}

const FIXED = "number";

/** A value that is a number or grows with the character (`scaling`: the proficiency bonus, the level, a modifier). */
export function ScalingField({
  label,
  value,
  onChange,
  min,
  max,
  error,
  hint,
  options = SCALING_OPTIONS,
}: {
  label: string;
  value: unknown;
  onChange: (value: number | string | undefined) => void;
  min: number;
  max: number;
  error?: string;
  hint?: string;
  options?: Option[];
}) {
  const fixed = !isScaling(value);
  return (
    <div className="app-feature-uses">
      <Field
        as="select"
        label={label}
        hint={hint}
        options={[{ value: FIXED, label: "стале число" }, ...options]}
        value={fixed ? FIXED : (value as string)}
        error={fixed ? undefined : error}
        onChange={(event) => onChange(event.target.value === FIXED ? (typeof value === "number" ? value : Math.max(min, 1)) : event.target.value)}
      />
      {fixed ? (
        <BoundedIntField
          label={`${label}: число`}
          bound={label}
          min={min}
          max={max}
          value={typeof value === "number" ? value : null}
          onChange={(next) => onChange(next ?? undefined)}
          error={error}
          required
        />
      ) : null}
    </div>
  );
}

/** Dice in the contract's notation (`1d6+1`); the author may type «1к6 + 1». The draft keeps the last good dice. */
export function DiceField({
  label,
  value,
  onChange,
  error,
  hint = "Як у книзі: 1к6+1 або 2d8.",
  required,
  nullable = true,
}: {
  label: string;
  value: unknown;
  onChange: (value: string | undefined) => void;
  error?: string;
  hint?: string;
  required?: boolean;
  /** `false`: the dice are never taken out; a cleared field gives nothing and comes back on leaving. */
  nullable?: boolean;
}) {
  const shown = typeof value === "string" ? diceText(value) : "";
  const [raw, setRaw] = useState(shown);
  const [seen, setSeen] = useState(value);
  if (value !== seen) {
    setSeen(value);
    setRaw(shown);
  }
  const text = raw.trim();
  const refused = text !== "" && parseDice(text) === null ? "Кості пишіть як 1к6+1: кількість, к, грань (4, 6, 8, 10, 12, 20, 100), бонус." : null;
  return (
    <Field
      label={label}
      hint={hint}
      value={raw}
      autoComplete="off"
      error={refused ?? error}
      aria-required={required || undefined}
      className={required ? "app-required" : undefined}
      onBlur={() => {
        if (!nullable && text === "") setRaw(shown);
      }}
      onChange={(event) => {
        const next = event.target.value;
        setRaw(next);
        if (next.trim() === "") {
          if (nullable) {
            setSeen(undefined);
            onChange(undefined);
          }
          return;
        }
        const dice = parseDice(next);
        if (dice !== null) {
          setSeen(dice);
          onChange(dice);
        }
      }}
    />
  );
}

/** What an empty «з яких» says: the player has nothing to pick from. */
export const EMPTY_CHOICE = "Оберіть хоча б один варіант, з якого гравець обиратиме.";

/** «Гравець обирає»: `count` of `from` (keys of a list, or any of them where the contract allows `any`). */
export function ChooseFields({
  choose,
  onChange,
  options,
  allowAny,
  what,
  error,
  extra = 0,
  anyBlocked,
}: {
  choose: unknown;
  onChange: (choose: { count: number; from: string[] | "any" }) => void;
  options: Option[];
  allowAny: boolean;
  /** «характеристик», «навичок»: what the player picks, for the labels. */
  what: string;
  error?: string;
  /** Options of `from` the card edits itself (a language grant's own languages): they count, the list leaves them. */
  extra?: number;
  /** Why «З усіх …» cannot be picked now (the own languages are not among «all»): the checkbox is off, this its hint. */
  anyBlocked?: string;
}) {
  const value = isObject(choose) ? choose : {};
  const count = typeof value.count === "number" ? value.count : 1;
  const any = value.from === "any";
  const from = Array.isArray(value.from) ? value.from.filter((key): key is string => typeof key === "string") : [];
  const offered = from.length + extra;
  const most = any ? 10 : Math.max(1, Math.min(10, offered || 10));
  // The contract wants at least one option (`from` minItems 1): said here, before the publish does.
  const empty = !any && offered === 0 ? EMPTY_CHOICE : undefined;
  return (
    <div className="vo-stack app-choose">
      <BoundedIntField
        label={`Скільки ${what} обирає гравець`}
        bound="Кількість на вибір"
        min={1}
        max={most}
        nullable={false}
        value={count}
        onChange={(next) => next !== null && onChange({ count: next, from: any ? "any" : from })}
      />
      {allowAny ? (
        <Checkbox
          label={`З усіх ${what}`}
          checked={any}
          disabled={anyBlocked !== undefined && !any}
          hint={any ? undefined : anyBlocked}
          onChange={(event) => onChange({ count, from: event.target.checked ? "any" : [] })}
        />
      ) : null}
      {any ? (
        error ? <p className="vo-error">{error}</p> : null
      ) : (
        <KeyList
          label={`З яких ${what}`}
          options={options}
          value={from}
          required
          error={[empty, error].filter(Boolean).join(" ") || undefined}
          onChange={(next) => onChange({ count: Math.min(count, Math.max(1, next.length + extra)), from: next })}
        />
      )}
    </div>
  );
}

/** «Гравець обирає»: the switch between a fixed key and the player's choice. */
export function ChooseToggle({ on, onToggle, label }: { on: boolean; onToggle: (on: boolean) => void; label: string }) {
  return <Checkbox label={label} hint="Лист спитає гравця, коли він додасть запис персонажу." checked={on} onChange={(event) => onToggle(event.target.checked)} />;
}

type UsesMode = "free" | "uses" | "charges";

/** How often a spell, an action or a feature can be used: without limit, so many times per a rest (`uses` + `per`), or
 * for a cost in the item's charges (`cost.charges`, an item's only). */
export function UsesFields({
  grant,
  onPatch,
  path,
  errors,
  item,
  allowCharges,
  freeLabel = "без обмежень",
}: Omit<CardProps, "keys"> & { allowCharges: boolean; freeLabel?: string }) {
  const mode: UsesMode = grant.uses !== undefined || grant.per !== undefined ? "uses" : isObject(grant.cost) ? "charges" : "free";
  const options: Option[] = [
    { value: "free", label: freeLabel },
    { value: "uses", label: "кілька разів до відпочинку" },
    ...(allowCharges && item ? [{ value: "charges", label: "за заряди предмета" }] : []),
  ];
  const cost = isObject(grant.cost) ? grant.cost : {};
  const err = (key: string) => errorOf({ errors, path }, key);
  return (
    <>
      <Field
        as="select"
        label="Як часто"
        options={options}
        value={mode}
        error={mode === "free" ? err("cost") : undefined}
        onChange={(event) => {
          const next = event.target.value as UsesMode;
          if (next === "uses") onPatch({ uses: 1, per: "long", cost: undefined });
          else if (next === "charges") onPatch({ uses: undefined, per: undefined, cost: { charges: 1 } });
          else onPatch({ uses: undefined, per: undefined, cost: undefined });
        }}
      />
      {mode === "uses" ? (
        <div className="app-feature-uses">
          <ScalingField
            label="Скільки разів"
            hint="Бонус майстерності чи модифікатор росте з персонажем; лист рахує щонайменше 1."
            min={1}
            max={99}
            value={grant.uses}
            error={err("uses")}
            onChange={(uses) => onPatch({ uses })}
          />
          <KeySelect label="До чого" options={PER_OPTIONS} value={grant.per} required error={err("per")} onChange={(per) => onPatch({ per })} />
        </div>
      ) : null}
      {mode === "charges" ? (
        <BoundedIntField
          label="Скільки зарядів коштує"
          bound="Вартість у зарядах"
          min={1}
          max={99}
          nullable={false}
          value={typeof cost.charges === "number" ? cost.charges : 1}
          error={err("cost")}
          hint={item?.charges ? undefined : "У предмета ще немає зарядів: додайте їх вище, у «Заряди»."}
          onChange={(charges) => charges !== null && onPatch({ cost: { charges } })}
        />
      ) : null}
    </>
  );
}
