import { BoundedIntField, LowerField } from "./fields";
import { SKILLS } from "./skills";

const SKILL_OPTIONS = SKILLS.map(({ key, label }) => ({ value: key, label }));

interface Choice {
  count: number;
  from: string[];
}

export interface SkillChoicesProps {
  /** The contract's `skill_choices`: `[{count, from}]`, or `[]` when the class gives no choice. */
  value: unknown[];
  onChange: (value: Choice[]) => void;
  error?: string;
}

function choiceOf(value: unknown[]): Choice {
  const first = (value[0] && typeof value[0] === "object" ? value[0] : {}) as Record<string, unknown>;
  return {
    count: typeof first.count === "number" ? first.count : 0,
    from: Array.isArray(first.from) ? (first.from as string[]) : [],
  };
}

/** «Choose two from …»: how many skills and which. Only dnd-sheet's 18 skill keys can be chosen (P3.1). */
export function SkillChoices({ value, onChange, error }: SkillChoicesProps) {
  const choice = choiceOf(value);
  const save = (next: Choice) => onChange(next.count > 0 || next.from.length > 0 ? [next] : []);
  return (
    <>
      <BoundedIntField
        label="Скільки навичок обрати"
        bound="Кількість навичок"
        min={0}
        max={SKILLS.length}
        value={choice.count || null}
        onChange={(count) => save({ ...choice, count: count ?? 0 })}
        error={error}
      />
      <LowerField
        label="Навички на вибір"
        hint="Зі списку яких навичок гравець обирає."
        options={SKILL_OPTIONS}
        value={choice.from.length > 0 ? choice.from : null}
        onChange={(from) => save({ ...choice, from: from ?? [] })}
      />
    </>
  );
}
