import { useId } from "react";

/** The six keys of the contract's `ability_increases`, in its order, with their Ukrainian names. */
export const ABILITIES = [
  { key: "strength", label: "Сила" },
  { key: "dexterity", label: "Спритність" },
  { key: "constitution", label: "Статура" },
  { key: "intelligence", label: "Інтелект" },
  { key: "wisdom", label: "Мудрість" },
  { key: "charisma", label: "Харизма" },
] as const;

export type AbilityIncreases = Record<(typeof ABILITIES)[number]["key"], number | null>;

export interface AbilityIncreasesFieldProps {
  label: string;
  value: Record<string, number | null> | null;
  onChange: (value: AbilityIncreases) => void;
  error?: string;
  hint?: string;
}

/** `ability_increases`: the six abilities, each a whole number or empty (`null`), always all six and in order. */
export function AbilityIncreasesField({ label, value, onChange, error, hint }: AbilityIncreasesFieldProps) {
  const id = useId();
  const current = (key: string): number | null => {
    const score = value?.[key];
    return typeof score === "number" ? score : null;
  };
  function set(key: string, raw: string) {
    const number = Number(raw.trim());
    const next = Object.fromEntries(
      ABILITIES.map((ability) => [
        ability.key,
        ability.key === key ? (raw.trim() === "" || !Number.isFinite(number) ? null : Math.trunc(number)) : current(ability.key),
      ]),
    ) as AbilityIncreases;
    onChange(next);
  }
  return (
    <fieldset className="vo-fieldset vo-field" aria-describedby={error ? `${id}-err` : undefined}>
      <legend className="vo-label">{label}</legend>
      <div className="app-abilities">
        {ABILITIES.map((ability) => (
          <div key={ability.key} className="vo-field">
            <label className="vo-label" htmlFor={`${id}-${ability.key}`}>
              {ability.label}
            </label>
            <input
              id={`${id}-${ability.key}`}
              className="vo-input"
              type="number"
              inputMode="numeric"
              step={1}
              value={current(ability.key) ?? ""}
              onChange={(event) => set(ability.key, event.target.value)}
            />
          </div>
        ))}
      </div>
      {error ? (
        <p className="vo-error" id={`${id}-err`}>
          {error}
        </p>
      ) : null}
      {hint ? <p className="vo-hint">{hint}</p> : null}
    </fieldset>
  );
}
