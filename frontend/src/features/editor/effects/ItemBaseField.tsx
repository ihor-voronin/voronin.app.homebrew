import { useId } from "react";

import { Field } from "../../../brand";
import { type Errors, errorAt } from "../draft";
import { KeySelect } from "./controls";
import { isObject } from "../../effects/model";
import { optionsOf, useReferenceKeys } from "../../effects/useReferenceKeys";

type Kind = "armor" | "shield" | "weapon" | "ammunition";
/** `data.item_base` of an item: what book item it is made from (`other`: none, as no `item_base`). */
export interface ItemBase {
  kind: Kind | "other";
  key?: string;
}

const NONE = "";
const KINDS: { value: Kind | typeof NONE; label: string }[] = [
  { value: NONE, label: "предмет" },
  { value: "armor", label: "обладунок" },
  { value: "shield", label: "щит" },
  { value: "weapon", label: "зброя" },
  { value: "ammunition", label: "боєприпаси" },
];
const KEY_LABELS: Record<Exclude<Kind, "shield">, string> = {
  armor: "Базовий обладунок",
  weapon: "Базова зброя",
  ammunition: "Базові боєприпаси",
};
/** The bases a magic bonus may be on (`compendium-format.json` → `effects.rules`; +1 arrows too). */
const MAGIC_KINDS: string[] = ["armor", "shield", "weapon", "ammunition"];
const BONUS_OPTIONS = [0, 1, 2, 3].map((n) => ({ value: String(n), label: `+${n}` }));

export interface ItemBaseFieldProps {
  base: unknown;
  magicBonus: unknown;
  /** The new `item_base` and `magic_bonus`; `undefined` takes the key out of the draft. */
  onChange: (base: ItemBase | undefined, magicBonus: number | undefined) => void;
  errors: Errors;
}

/** «Базовий тип»: a plain item, or armor, a shield, a weapon, ammunition made from a book item (the sheet takes its AC,
 * damage and properties), and the magic bonus +0…+3 of armor, a shield, a weapon or ammunition. */
export function ItemBaseField({ base, magicBonus, onChange, errors }: ItemBaseFieldProps) {
  const titleId = useId();
  const { keys } = useReferenceKeys();
  const current = isObject(base) ? base : null;
  const kind = current && typeof current.kind === "string" && current.kind !== "other" ? (current.kind as Kind) : NONE;
  const bonus = typeof magicBonus === "number" ? magicBonus : 0;
  const magical = kind !== NONE && MAGIC_KINDS.includes(kind);
  return (
    <section className="vo-stack" aria-labelledby={titleId}>
      <h3 className="vo-label" id={titleId}>
        Базовий предмет
      </h3>
      <div className="app-feature-uses">
        <Field
          as="select"
          label="Базовий тип"
          hint="Обладунок, щит чи зброя з книги: лист візьме з неї КЗ, кістку шкоди й властивості."
          options={KINDS}
          value={kind}
          error={errorAt(errors, "data.item_base.kind") ?? errors["data.item_base"]}
          onChange={(event) => {
            const next = event.target.value as Kind | typeof NONE;
            const keepsBonus = next !== NONE && MAGIC_KINDS.includes(next) && bonus > 0 ? bonus : undefined;
            if (next === NONE) onChange(undefined, undefined);
            else onChange(next === "shield" ? { kind: next, key: "shield" } : { kind: next }, keepsBonus);
          }}
        />
        {kind !== NONE && kind !== "shield" ? (
          <KeySelect
            label={KEY_LABELS[kind]}
            options={optionsOf(keys?.item_base[kind])}
            value={current?.key}
            required
            error={errorAt(errors, "data.item_base.key")}
            onChange={(key) => onChange({ kind, ...(key ? { key } : {}) }, magical && bonus > 0 ? bonus : undefined)}
          />
        ) : null}
        {magical ? (
          <Field
            as="select"
            label="Магічний бонус"
            hint="До КЗ обладунку чи щита, до атаки й шкоди зброї (боєприпасів — зброї, якою ними стріляють)."
            options={BONUS_OPTIONS}
            value={String(bonus)}
            error={errorAt(errors, "data.magic_bonus")}
            onChange={(event) => onChange(current as unknown as ItemBase, Number(event.target.value) || undefined)}
          />
        ) : null}
      </div>
      {!magical && errorAt(errors, "data.magic_bonus") ? <p className="vo-error">{errorAt(errors, "data.magic_bonus")}</p> : null}
    </section>
  );
}
