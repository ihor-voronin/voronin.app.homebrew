import { useId } from "react";

import { Field } from "../../../brand";
import { type Errors, errorAt } from "../draft";
import { BoolField, BoundedIntField, TextField } from "../fields";
import { DiceField } from "./controls";
import { type Charges, isObject, RECHARGE_OPTIONS, type RechargeOn } from "../../effects/model";

type AmountMode = "all" | "number" | "dice" | "none";

export interface ChargesFieldProps {
  /** `charges` of an item's block, or `undefined` when the item has none. */
  value: Charges | undefined;
  onChange: (value: Charges | undefined) => void;
  /** `data.effects.charges`: the problems under it. */
  path: string;
  errors: Errors;
}

/** «Заряди» of an item: how many, when and how many come back (all, a number or dice the sheet rolls itself), and the
 * hint for when the last one is spent (decision 12: a hint only). Dawn and dusk come back on a long rest (decision 10). */
export function ChargesField({ value, onChange, path, errors }: ChargesFieldProps) {
  const titleId = useId();
  const err = (key: string) => errorAt(errors, `${path}.${key}`);
  const recharge = value && isObject(value.recharge) ? value.recharge : { on: "long" as RechargeOn };
  const amount = recharge.amount;
  const mode: AmountMode = amount === "all" ? "all" : typeof amount === "number" ? "number" : typeof amount === "string" ? "dice" : "none";
  const setRecharge = (next: Charges["recharge"]) => value && onChange({ ...value, recharge: next });
  const amountOptions = [
    ...(recharge.on === "special" ? [{ value: "none", label: "не вказано (гравець змінює сам)" }] : []),
    { value: "all", label: "усі" },
    { value: "number", label: "число" },
    { value: "dice", label: "кості (лист кидає сам)" },
  ];
  return (
    <section className="vo-stack app-charges" aria-labelledby={titleId}>
      <h3 className="vo-label" id={titleId}>
        Заряди
      </h3>
      <BoolField
        label="У предмета є заряди"
        hint="Один запас на предмет: його витрачають закляття й дії з вартістю в зарядах."
        value={value !== undefined}
        error={value === undefined ? errorAt(errors, path) : errors[path]}
        onChange={(on) => onChange(on ? { max: 3, recharge: { on: "dawn", amount: "1d3" } } : undefined)}
      />
      {value ? (
        <>
          <div className="app-feature-uses">
            <BoundedIntField
              label="Скільки зарядів"
              bound="Кількість зарядів"
              min={1}
              max={99}
              nullable={false}
              required
              value={typeof value.max === "number" ? value.max : null}
              error={err("max")}
              onChange={(max) => max !== null && onChange({ ...value, max })}
            />
            <Field
              as="select"
              label="Коли відновлюються"
              hint={recharge.on === "dawn" || recharge.on === "dusk" ? "Лист відновлює їх після тривалого відпочинку." : undefined}
              options={RECHARGE_OPTIONS}
              value={recharge.on}
              error={err("recharge.on")}
              onChange={(event) => {
                const on = event.target.value as RechargeOn;
                if (on === "never") setRecharge({ on });
                else if (on === "special") setRecharge({ on, ...(amount !== undefined ? { amount } : {}) });
                else setRecharge({ on, amount: amount ?? "all" });
              }}
            />
          </div>
          {recharge.on !== "never" ? (
            <div className="app-feature-uses">
              <Field
                as="select"
                label="Скільки відновлюється"
                options={amountOptions}
                value={mode}
                error={mode === "all" || mode === "none" ? err("recharge.amount") : undefined}
                onChange={(event) => {
                  const next = event.target.value as AmountMode;
                  const { amount: _old, ...rest } = recharge;
                  if (next === "none") setRecharge(rest);
                  else setRecharge({ ...rest, amount: next === "all" ? "all" : next === "number" ? 1 : "1d6" });
                }}
              />
              {mode === "number" ? (
                <BoundedIntField
                  label="Скільки зарядів відновлюється"
                  bound="Відновлення"
                  min={1}
                  max={99}
                  nullable={false}
                  value={amount as number}
                  error={err("recharge.amount")}
                  onChange={(next) => next !== null && setRecharge({ ...recharge, amount: next })}
                />
              ) : null}
              {mode === "dice" ? (
                <DiceField
                  label="Кості відновлення"
                  required
                  nullable={false}
                  value={amount}
                  error={err("recharge.amount")}
                  onChange={(dice) => dice && setRecharge({ ...recharge, amount: dice })}
                />
              ) : null}
            </div>
          ) : null}
          <TextField
            label="Коли витрачено останній заряд"
            note="необов'язково"
            hint="Лише підказка біля лічильника: «Киньте к20: на 1 предмет розсипається на порох»."
            multiline
            maxLength={500}
            value={typeof value.on_empty === "string" ? value.on_empty : null}
            error={err("on_empty")}
            onChange={(text) => {
              const { on_empty: _old, ...rest } = value;
              onChange(text === null ? rest : { ...rest, on_empty: text });
            }}
          />
        </>
      ) : null}
    </section>
  );
}
