import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { type CatalogParams, type EffectFilter, filtersOf } from "../../api/catalog";
import { type Category, getReferenceSpells } from "../../api/client";
import { Button, Field } from "../../brand";

type Option = { value: string; label: string };

/** The values the server knows for each effect filter (`effect_facets`), with the page's words. */
export const FILTER_OPTIONS: Record<Exclude<EffectFilter, "spell">, Option[]> = {
  effect: [
    { value: "armor_class", label: "Клас захисту" },
    { value: "ability", label: "Характеристики" },
    { value: "speed", label: "Швидкість" },
    { value: "sense", label: "Чуття" },
    { value: "proficiency", label: "Володіння" },
    { value: "defense", label: "Опори й імунітети" },
    { value: "bonus", label: "Бонуси" },
    { value: "advantage", label: "Перевага" },
    { value: "spell", label: "Закляття" },
    { value: "spell_list", label: "Список заклять класу" },
    { value: "action", label: "Дії" },
    { value: "feature", label: "Уміння" },
    { value: "note", label: "Примітки" },
  ],
  coverage: [
    { value: "full", label: "Так, усе" },
    { value: "partial", label: "Частково" },
    { value: "none", label: "Лише текст" },
  ],
  tag: [
    { value: "movement", label: "Рух" },
    { value: "senses", label: "Чуття" },
    { value: "charges", label: "Заряди" },
    { value: "spells", label: "Закляття" },
    { value: "protection", label: "Захист" },
    { value: "consumable", label: "Витратний" },
  ],
  attunement: [
    { value: "1", label: "Потрібне" },
    { value: "0", label: "Не потрібне" },
  ],
  charges: [
    { value: "1", label: "Є" },
    { value: "0", label: "Немає" },
  ],
  magic_bonus: [
    { value: "1", label: "+1" },
    { value: "2", label: "+2" },
    { value: "3", label: "+3" },
  ],
  base: [
    { value: "armor", label: "Обладунок" },
    { value: "shield", label: "Щит" },
    { value: "weapon", label: "Зброя" },
    { value: "ammunition", label: "Боєприпаси" },
    { value: "other", label: "Інше" },
  ],
};
const LABELS: Record<EffectFilter, { label: string; any: string }> = {
  effect: { label: "Що дає", any: "Будь-що" },
  coverage: { label: "Автоматично на листі", any: "Будь-як" },
  tag: { label: "Тег", any: "Будь-який" },
  spell: { label: "Закляття, яке дає", any: "Будь-яке" },
  attunement: { label: "Налаштування", any: "Будь-яке" },
  charges: { label: "Заряди", any: "Будь-які" },
  magic_bonus: { label: "Магічний бонус", any: "Будь-який" },
  base: { label: "Базовий предмет", any: "Будь-який" },
};

/** A book spell as the `spell` filter names it: its English name lowercased (the server's `spell_key`). */
export const spellKey = (nameEn: string): string => nameEn.trim().replace(/\s+/g, " ").toLowerCase();
const SPELL_KEY = /^(hb-[a-z2-7]{10}|[a-z][a-z0-9 '’/:-]{0,79})$/;

/** The filter's value from the address, or null when the server would refuse it (unknown, or not for this kind). */
export function filterValue(name: EffectFilter, raw: string | null, kind: Category | null): string | null {
  if (!raw || !filtersOf(kind).includes(name)) return null;
  if (name === "spell") return SPELL_KEY.test(raw) ? raw : null;
  return FILTER_OPTIONS[name].some((option) => option.value === raw) ? raw : null;
}

/** How many effect filters are set. */
export const activeFilters = (params: CatalogParams): number => filtersOf(params.kind).filter((name) => params[name]).length;

/**
 * «Що дає на листі»: the effect filters the chosen kind takes (a spell has none), folded on a phone until opened; open
 * from the start when one is set. The spells' list is asked for only once it is open.
 */
export function EffectFilters({
  params,
  update,
}: {
  params: CatalogParams;
  update: (patch: Partial<CatalogParams>) => void;
}) {
  const names = filtersOf(params.kind);
  const active = activeFilters(params);
  const [open, setOpen] = useState(active > 0);
  const spells = useQuery({
    queryKey: ["reference-spells"],
    queryFn: getReferenceSpells,
    staleTime: Infinity,
    retry: 1,
    enabled: open && names.includes("spell"),
  });
  if (names.length === 0) return null;

  function options(name: EffectFilter): Option[] {
    if (name !== "spell") return FILTER_OPTIONS[name];
    const book = (spells.data ?? [])
      .map((spell) => ({ value: spellKey(spell.name_en), label: spell.name_uk || spell.name_en }))
      .sort((a, b) => a.label.localeCompare(b.label, "uk"));
    const chosen = params.spell;
    return chosen && !book.some((option) => option.value === chosen) ? [{ value: chosen, label: chosen }, ...book] : book;
  }

  return (
    <details className="app-effect-filters" open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        Що дає на листі{active > 0 ? <span className="app-muted"> · фільтрів: {active}</span> : null}
      </summary>
      <div className="app-effect-filters-grid">
        {names.map((name) => (
          <Field
            key={name}
            as="select"
            label={LABELS[name].label}
            options={[{ value: "", label: LABELS[name].any }, ...options(name)]}
            value={params[name] ?? ""}
            onChange={(event: { target: { value: string } }) => update({ [name]: event.target.value || null })}
          />
        ))}
      </div>
      {active > 0 ? (
        <Button
          variant="secondary"
          className="vo-btn-sm"
          onClick={() => update(Object.fromEntries(names.map((name) => [name, null])) as Partial<CatalogParams>)}
        >
          Скинути фільтри
        </Button>
      ) : null}
    </details>
  );
}
