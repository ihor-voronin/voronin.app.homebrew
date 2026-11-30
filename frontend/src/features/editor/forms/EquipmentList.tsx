import { useId } from "react";

import { Button } from "../../../brand";

interface Line {
  item: string;
  quantity: number;
}

export interface EquipmentListProps {
  /** The contract's `starting_equipment`: `[{"_": [{item, quantity}, …]}]`: one group with no choice in it. */
  value: unknown[];
  onChange: (value: unknown[]) => void;
  error?: string;
}

function linesOf(value: unknown[]): Line[] {
  const group = value[0];
  const list = group && typeof group === "object" ? (group as Record<string, unknown>)._ : null;
  if (!Array.isArray(list)) return [];
  return list.map((entry) => {
    const line = (entry && typeof entry === "object" ? entry : {}) as Record<string, unknown>;
    return {
      item: typeof line.item === "string" ? line.item : "",
      quantity: typeof line.quantity === "number" ? line.quantity : 1,
    };
  });
}

/** Starting equipment as a plain list: a name and how many. (Choices between items come with a later stage.) */
export function EquipmentList({ value, onChange, error }: EquipmentListProps) {
  const id = useId();
  const lines = linesOf(value);
  const save = (next: Line[]) => onChange(next.length > 0 ? [{ _: next }] : []);
  const change = (index: number, patch: Partial<Line>) =>
    save(lines.map((line, at) => (at === index ? { ...line, ...patch } : line)));

  return (
    <fieldset className="vo-fieldset vo-field">
      <legend className="vo-label">Стартове спорядження</legend>
      <ul className="app-equipment">
        {lines.map((line, index) => (
          <li key={index} className="app-equipment-row">
            <input
              className="vo-input"
              aria-label={`Предмет ${index + 1}`}
              value={line.item}
              onChange={(event) => change(index, { item: event.target.value })}
            />
            <input
              className="vo-input app-equipment-qty"
              type="number"
              min={1}
              step={1}
              inputMode="numeric"
              aria-label={`Кількість ${index + 1}`}
              value={line.quantity}
              onChange={(event) => change(index, { quantity: Math.max(1, Math.trunc(Number(event.target.value)) || 1) })}
            />
            <Button
              type="button"
              variant="ghost"
              className="vo-btn-sm"
              aria-label={`Прибрати предмет ${index + 1}`}
              onClick={() => save(lines.filter((_, at) => at !== index))}
            >
              Прибрати
            </Button>
          </li>
        ))}
      </ul>
      <div className="vo-actions">
        <Button type="button" variant="secondary" className="vo-btn-sm" onClick={() => save([...lines, { item: "", quantity: 1 }])}>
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
