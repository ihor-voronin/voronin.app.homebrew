import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";

import { searchCatalog } from "../../api/catalog";
import { getEntry, getReferenceSpells, getVersion, type ReferenceSpell } from "../../api/client";
import { Button, Field, Radio } from "../../brand";
import { type Errors, errorAt } from "./draft";
import { BoolField } from "./fields";
import { RULES } from "./rules";

/** A spell a subclass gives: one of dnd's by its English name, or a published public homebrew spell by its id. */
export type SpellRef = { name_en: string } | { homebrew: string };
export type SpellMode = "prepared" | "expanded";
/** `data.subclass_spells` of a subclass draft: how the spells are given and which, by class level ("1".."20"). */
export interface SubclassSpellsValue {
  mode: SpellMode;
  by_level: Record<string, SpellRef[]>;
}

const PATH = "data.subclass_spells";
const MODES: { value: SpellMode; label: string; hint: string }[] = [
  { value: "prepared", label: "завжди підготовлені", hint: "Як закляття домену чи клятви: не рахуються в ліміт підготовлених." },
  { value: "expanded", label: "додаються до списку класу", hint: "Як закляття покровителя: гравець може їх обрати." },
];
/** Results shown per source while searching. */
const SHOWN = 8;
const SEARCH_MS = 300;
const LEVELS = Array.from({ length: RULES.levels }, (_, at) => at + 1);

/** A subclass's `subclass_spells` as the editor reads it, or `null` when the draft has none (or not of this shape). */
export function subclassSpellsOf(value: unknown): SubclassSpellsValue | null {
  if (!value || typeof value !== "object") return null;
  const raw = value as Partial<SubclassSpellsValue>;
  const mode: SpellMode = raw.mode === "expanded" ? "expanded" : "prepared";
  const byLevel = raw.by_level && typeof raw.by_level === "object" ? raw.by_level : {};
  return { mode, by_level: byLevel };
}

export const sameRef = (a: SpellRef, b: SpellRef) =>
  "name_en" in a ? "name_en" in b && a.name_en === b.name_en : "homebrew" in b && a.homebrew === b.homebrew;
const fold = (text: string) => text.toLocaleLowerCase("uk").replace(/[’ʼ‘`]/g, "'");

/** The levels in order, as numbers. */
const levelsOf = (byLevel: Record<string, SpellRef[]>) =>
  Object.keys(byLevel)
    .map(Number)
    .sort((a, b) => a - b);

/** `by_level` with its keys in level order (the server keeps what it gets). */
function ordered(byLevel: Record<string, SpellRef[]>): Record<string, SpellRef[]> {
  return Object.fromEntries(levelsOf(byLevel).map((level) => [String(level), byLevel[String(level)]]));
}

/** dnd's spells, and whether their list could not be loaded (the search then says so, not «no such spell»). */
export function useReferenceSpells(): { spells: ReferenceSpell[]; failed: boolean } {
  const spells = useQuery({ queryKey: ["reference-spells"], queryFn: getReferenceSpells, staleTime: Infinity, retry: 1 });
  return { spells: spells.data ?? [], failed: spells.isError };
}

/** The Ukrainian name of a published homebrew spell (its latest version), for a pick made earlier. */
export function useHomebrewName(id: string | null): string | null {
  const name = useQuery({
    queryKey: ["spell-name", id],
    queryFn: async () => {
      const entry = await getEntry(id!);
      const version = await getVersion(id!, entry.latest_version);
      return typeof version.compendium.name_uk === "string" ? version.compendium.name_uk : null;
    },
    enabled: id !== null,
    staleTime: Infinity,
    retry: false,
  });
  return name.data ?? null;
}

export function dndLabel(spell: Pick<ReferenceSpell, "name_uk" | "name_en">): string {
  return spell.name_uk ? `${spell.name_uk} (${spell.name_en})` : spell.name_en;
}

/** One picked spell: its name and a button that takes it out of the level (`removeLabel` says where from, given the
 * spell's name; «з N-го рівня» by default). */
export function PickedSpell({
  spell,
  level,
  spells,
  onRemove,
  removeLabel,
}: {
  spell: SpellRef;
  level?: number;
  spells: ReferenceSpell[];
  onRemove: () => void;
  removeLabel?: (name: string) => string;
}) {
  const homebrew = "homebrew" in spell ? spell.homebrew : null;
  const hbName = useHomebrewName(homebrew);
  let label: string;
  if ("name_en" in spell) {
    const found = spells.find((item) => item.name_en === spell.name_en);
    label = found ? dndLabel(found) : spell.name_en;
  } else {
    label = hbName ? `${hbName} · homebrew` : `${spell.homebrew} · homebrew`;
  }
  return (
    <li className="vo-tag app-chip-tag">
      {label}
      <button type="button" className="app-chip-remove" aria-label={removeLabel ? removeLabel(hbName ?? label) : `Прибрати «${hbName ?? label}» з ${level}-го рівня`} onClick={onRemove}>
        ×
      </button>
    </li>
  );
}

/** The search of one level: dnd's spells (filtered here) and published public homebrew spells (the catalog). `label`
 * and `resultsLabel` name it elsewhere (an effect's spell); by default they name the level. */
export function SpellSearch({
  level,
  picked,
  spells,
  bookFailed,
  onPick,
  label,
  resultsLabel,
}: {
  level?: number;
  label?: string;
  resultsLabel?: string;
  picked: SpellRef[];
  spells: ReferenceSpell[];
  /** dnd's list could not be loaded: only homebrew spells can be found. */
  bookFailed: boolean;
  onPick: (ref: SpellRef) => void;
}) {
  const id = useId();
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(text.trim()), SEARCH_MS);
    return () => window.clearTimeout(timer);
  }, [text]);
  const searching = query.length >= 2;
  const homebrew = useQuery({
    queryKey: ["spell-search", query],
    queryFn: () => searchCatalog({ q: query, kind: "spell", level: null, rarity: null, page: 1 }),
    enabled: searching,
    staleTime: 60_000,
    retry: false,
  });

  const needle = fold(query);
  const fromDnd = searching
    ? spells
        .filter((spell) => fold(spell.name_en).includes(needle) || (spell.name_uk !== null && fold(spell.name_uk).includes(needle)))
        .filter((spell) => !picked.some((ref) => sameRef(ref, { name_en: spell.name_en })))
        .slice(0, SHOWN)
    : [];
  const fromHomebrew = searching
    ? (homebrew.data?.items ?? [])
        .filter((item) => item.kind === "spell" && !picked.some((ref) => sameRef(ref, { homebrew: item.id })))
        .slice(0, SHOWN)
    : [];

  function pick(ref: SpellRef, name?: string) {
    if ("homebrew" in ref && name) queryClient.setQueryData(["spell-name", ref.homebrew], name);
    onPick(ref);
    setText("");
    setQuery("");
  }

  const found = fromDnd.length + fromHomebrew.length;
  const catalogSays = homebrew.isError
    ? "Каталог homebrew теж недоступний: спробуйте за хвилину."
    : "У каталозі homebrew нічого не знайдено.";
  const status = !searching
    ? null
    : homebrew.isFetching && found === 0
      ? "Шукаємо…"
      : bookFailed
        ? `Список заклять із книги зараз недоступний.${found === 0 ? ` ${catalogSays}` : ""}`
        : found === 0
          ? homebrew.isError
            ? "У книзі такого закляття немає, а каталог зараз недоступний."
            : "Нічого не знайдено. Закляття homebrew мають бути опубліковані для всіх."
          : null;

  return (
    <div className="vo-field app-spell-search">
      <label className="vo-label" htmlFor={id}>
        {label ?? `Знайти закляття для ${level}-го рівня`}
      </label>
      <input
        id={id}
        className="vo-input"
        type="search"
        autoComplete="off"
        placeholder="Назва українською чи англійською"
        value={text}
        aria-describedby={`${id}-status`}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter") event.preventDefault();
        }}
      />
      <p className="vo-hint" id={`${id}-status`} role="status">
        {status}
      </p>
      {found > 0 ? (
        <ul className="app-spell-results" aria-label={resultsLabel ?? `Знайдені закляття для ${level}-го рівня`}>
          {fromDnd.map((spell) => (
            <li key={`dnd:${spell.name_en}`}>
              <button type="button" className="vo-chip" onClick={() => pick({ name_en: spell.name_en })}>
                {dndLabel(spell)}
              </button>
            </li>
          ))}
          {fromHomebrew.map((item) => (
            <li key={`hb:${item.id}`}>
              <button type="button" className="vo-chip" onClick={() => pick({ homebrew: item.id }, item.name_uk)}>
                {item.name_uk} · homebrew
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export interface SubclassSpellsProps {
  /** `data.subclass_spells`, or `null` when the subclass gives none (the key is then left out of the draft). */
  value: SubclassSpellsValue | null;
  onChange: (value: SubclassSpellsValue | null) => void;
  /** The level the first row starts at (the subclass's own level). */
  firstLevel?: number | null;
  errors: Errors;
}

/**
 * The spells a subclass gives (`data.subclass_spells`): always prepared (a domain, an oath) or added to the class's
 * list (a patron), by class level. A spell is one of dnd's or a published public homebrew spell; the publish says
 * which can't be used (`subclass_spell_unavailable` on the level's row).
 */
export function SubclassSpells({ value, onChange, firstLevel, errors }: SubclassSpellsProps) {
  const titleId = useId();
  const { spells, failed: bookFailed } = useReferenceSpells();
  const [confirming, setConfirming] = useState(false);
  const toggleRef = useRef<HTMLDivElement>(null);
  const confirmRef = useRef<HTMLDivElement>(null);
  const start = firstLevel ?? 1;

  const whole = [errors[PATH], errors[`${PATH}.by_level`]].filter(Boolean).join(" ") || undefined;
  const levels = value ? levelsOf(value.by_level) : [];
  const set = (byLevel: Record<string, SpellRef[]>) => onChange({ ...value!, by_level: ordered(byLevel) });
  const nextLevel = () => {
    const last = levels.length > 0 ? levels[levels.length - 1] + 2 : start;
    if (last <= RULES.levels && !levels.includes(last)) return last;
    return LEVELS.find((level) => !levels.includes(level)) ?? null;
  };
  const free = nextLevel();
  const picks = value ? Object.values(value.by_level).reduce((sum, refs) => sum + (Array.isArray(refs) ? refs.length : 0), 0) : 0;
  // Nothing left to lose (the picks were removed meanwhile): the question is moot.
  if (confirming && picks === 0) setConfirming(false);
  const open = confirming && value !== null && picks > 0;
  useEffect(() => {
    // The focus goes to «Залишити»: an Enter pressed by habit keeps the spells.
    if (open) confirmRef.current?.querySelector<HTMLButtonElement>("button[data-keep]")?.focus();
  }, [open]);
  /** Closes the question, `drop` saying whether the spells go, and gives the focus back to the checkbox. */
  function answer(drop: boolean) {
    setConfirming(false);
    if (drop) onChange(null);
    toggleRef.current?.querySelector<HTMLInputElement>("input[type=checkbox]")?.focus();
  }

  return (
    <section className="vo-stack app-subclass-spells" aria-labelledby={titleId}>
      <h2 className="vo-h3 app-form-section" id={titleId}>
        Закляття підкласу
      </h2>
      <div ref={toggleRef}>
        <BoolField
          label="Підклас дає закляття"
          hint="Закляття домену, клятви чи покровителя на рівнях класу."
          value={value !== null}
          onChange={(on) => {
            if (on) onChange({ mode: "prepared", by_level: { [String(start)]: [] } });
            else if (picks > 0) setConfirming(true);
            else onChange(null);
          }}
          error={value === null ? whole : undefined}
        />
      </div>
      {open ? (
        <div
          ref={confirmRef}
          className="vo-stack app-confirm"
          role="group"
          aria-labelledby={`${titleId}-confirm`}
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              event.preventDefault();
              answer(false);
            }
          }}
        >
          <p className="vo-hint" id={`${titleId}-confirm`} role="alert">
            Прибрати всі закляття підкласу ({picks})? Їх доведеться обирати знову.
          </p>
          <div className="vo-actions">
            <Button type="button" variant="secondary" className="vo-btn-sm" onClick={() => answer(true)}>
              Прибрати закляття
            </Button>
            <Button type="button" variant="ghost" className="vo-btn-sm" data-keep="" onClick={() => answer(false)}>
              Залишити
            </Button>
          </div>
        </div>
      ) : null}
      {value ? (
        <>
          <fieldset className="vo-fieldset">
            <legend className="vo-label">Ці закляття</legend>
            {MODES.map((mode) => (
              <Radio
                key={mode.value}
                name={`${titleId}-mode`}
                label={mode.label}
                hint={mode.hint}
                checked={value.mode === mode.value}
                onChange={() => onChange({ ...value, mode: mode.value })}
              />
            ))}
            {errorAt(errors, `${PATH}.mode`) ? <p className="vo-error">{errorAt(errors, `${PATH}.mode`)}</p> : null}
          </fieldset>
          {whole ? <p className="vo-error">{whole}</p> : null}
          {levels.map((level) => {
            const key = String(level);
            const picked = Array.isArray(value.by_level[key]) ? value.by_level[key] : [];
            const error = errorAt(errors, `${PATH}.by_level.${key}`);
            const options = LEVELS.filter((other) => other === level || !levels.includes(other)).map((other) => ({
              value: String(other),
              label: `${other}-й`,
            }));
            return (
              <fieldset key={key} className="vo-fieldset app-feature">
                <legend className="vo-label">Закляття {level}-го рівня</legend>
                <Field
                  as="select"
                  label="Рівень класу"
                  options={options}
                  value={key}
                  onChange={(event) => {
                    const { [key]: moved, ...rest } = value.by_level;
                    set({ ...rest, [event.target.value]: moved });
                  }}
                />
                {picked.length > 0 ? (
                  <ul className="vo-tags" aria-label={`Закляття ${level}-го рівня`}>
                    {picked.map((spell) => (
                      <PickedSpell
                        key={"name_en" in spell ? `dnd:${spell.name_en}` : `hb:${spell.homebrew}`}
                        spell={spell}
                        level={level}
                        spells={spells}
                        onRemove={() => set({ ...value.by_level, [key]: picked.filter((other) => !sameRef(other, spell)) })}
                      />
                    ))}
                  </ul>
                ) : (
                  <p className="vo-hint">Додайте закляття цього рівня або приберіть рівень.</p>
                )}
                {error ? <p className="vo-error">{error}</p> : null}
                <SpellSearch level={level} picked={picked} spells={spells} bookFailed={bookFailed} onPick={(ref) => set({ ...value.by_level, [key]: [...picked, ref] })} />
                <div className="vo-actions">
                  <Button
                    type="button"
                    variant="ghost"
                    className="vo-btn-sm"
                    aria-label={`Прибрати ${level}-й рівень заклять`}
                    onClick={() => {
                      const { [key]: _gone, ...rest } = value.by_level;
                      set(rest);
                    }}
                  >
                    Прибрати рівень
                  </Button>
                </div>
              </fieldset>
            );
          })}
          {free !== null ? (
            <div className="vo-actions">
              <Button type="button" variant="secondary" onClick={() => set({ ...value.by_level, [String(free)]: [] })}>
                Додати рівень
              </Button>
            </div>
          ) : null}
        </>
      ) : null}
    </section>
  );
}
