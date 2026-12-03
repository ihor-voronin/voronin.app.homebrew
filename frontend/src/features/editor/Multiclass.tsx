import { Button, Field } from "../../brand";
import { BoundedIntField, LowerField } from "./fields";
import { ABILITY_OPTIONS, type Ability, RULES } from "./rules";

/** Armor training as dnd-sheet's records say it. */
export const ARMOR_OPTIONS = [
  { value: "light", label: "Легкі" },
  { value: "medium", label: "Середні" },
  { value: "heavy", label: "Важкі" },
  { value: "shield", label: "Щити" },
];
export const WEAPON_WORDS = ["simple", "martial"];
export const WEAPON_HINT = "Англійською, як у довіднику: simple, martial або назви (longswords). Кілька через кому.";
export const TOOL_HINT = "Англійською, як у довіднику: thieves' tools. Кілька через кому.";

const DEFAULT_SCORE = 13;
const { min: LOW, max: HIGH } = RULES.ability_score_requirement;

interface Gained {
  armor: string[];
  weapons: string[];
  tools: string[];
}

export interface MulticlassProps {
  /** `multiclass_requirements`: alternatives, each `{ability: score}` all needed together. The form edits one. */
  requirements: unknown[];
  gained: unknown;
  onRequirements: (value: Record<string, number>[]) => void;
  onGained: (value: Gained) => void;
  /** The requirements' problem, or one with `multiclass_gained` as a whole. */
  error?: string;
  /** The problems of each list of `multiclass_gained` (an item too long), shown under that list only. */
  gainedErrors?: Partial<Record<keyof Gained, string>>;
}

function gainedOf(value: unknown): Gained {
  const raw = (value && typeof value === "object" ? value : {}) as Record<string, unknown>;
  const list = (key: string) => (Array.isArray(raw[key]) ? (raw[key] as string[]) : []);
  return { armor: list("armor"), weapons: list("weapons"), tools: list("tools") };
}

/** What a character needs to take this class as a second one, and what it gets then. */
export function Multiclass({ requirements, gained, onRequirements, onGained, error, gainedErrors = {} }: MulticlassProps) {
  const first = (requirements[0] && typeof requirements[0] === "object" ? requirements[0] : {}) as Record<string, number>;
  const rows = Object.entries(first) as [Ability, number][];
  const save = (next: [string, number][]) => onRequirements(next.length > 0 ? [Object.fromEntries(next)] : []);
  const used = new Set(rows.map(([ability]) => ability));
  const unused = ABILITY_OPTIONS.filter((option) => !used.has(option.value));
  const get = gainedOf(gained);
  const setGained = (key: keyof Gained) => (value: string[] | null) => onGained({ ...get, [key]: value ?? [] });

  return (
    <fieldset className="vo-fieldset vo-stack app-subform">
      <legend className="vo-h3 app-form-section">Мультиклас</legend>
      <p className="vo-hint">
        Вимоги до характеристик, усі разом (як у паладина: Сила 13 і Харизма 13). Без вимог клас можна взяти будь-кому.
      </p>
      {rows.map(([ability, score], index) => (
        <div key={ability} className="app-requirement">
          <Field
            as="select"
            label={`Характеристика ${index + 1}`}
            options={ABILITY_OPTIONS.filter((option) => option.value === ability || !used.has(option.value))}
            value={ability}
            onChange={(event) =>
              save(rows.map(([a, s]) => (a === ability ? [event.target.value, s] : [a, s])) as [string, number][])
            }
          />
          <BoundedIntField
            label={`Значення ${index + 1}`}
            bound="Значення характеристики"
            min={LOW}
            max={HIGH}
            nullable={false}
            value={score}
            onChange={(next) => next !== null && save(rows.map(([a, s]) => [a, a === ability ? next : s]))}
          />
          <Button
            type="button"
            variant="ghost"
            className="vo-btn-sm"
            aria-label={`Прибрати вимогу ${index + 1}`}
            onClick={() => save(rows.filter(([a]) => a !== ability))}
          >
            Прибрати
          </Button>
        </div>
      ))}
      {error ? <p className="vo-error">{error}</p> : null}
      {unused.length > 0 ? (
        <div className="vo-actions">
          <Button
            type="button"
            variant="secondary"
            className="vo-btn-sm"
            onClick={() => save([...rows, [unused[0].value, DEFAULT_SCORE]])}
          >
            Додати вимогу
          </Button>
        </div>
      ) : null}
      <LowerField
        label="Обладунки"
        hint="Чим учиться володіти персонаж, що бере клас другим."
        options={ARMOR_OPTIONS}
        value={get.armor.length > 0 ? get.armor : null}
        onChange={setGained("armor")}
        error={gainedErrors.armor}
      />
      <LowerField
        label="Зброя"
        hint={WEAPON_HINT}
        suggestions={WEAPON_WORDS}
        value={get.weapons.length > 0 ? get.weapons : null}
        onChange={setGained("weapons")}
        error={gainedErrors.weapons}
      />
      <LowerField
        label="Інструменти"
        hint={TOOL_HINT}
        value={get.tools.length > 0 ? get.tools : null}
        onChange={setGained("tools")}
        error={gainedErrors.tools}
      />
    </fieldset>
  );
}
