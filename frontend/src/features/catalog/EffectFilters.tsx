import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { type CatalogParams, type EffectFilter, effectFiltersOf } from "../../api/catalog";
import { getReferenceSpells } from "../../api/client";
import { Button, Field } from "../../brand";
import { countSet, EFFECT_LABELS, FILTER_OPTIONS, type Option, spellKey } from "./filters";

/** How many effect filters are set. */
export const activeFilters = (params: CatalogParams): number => countSet(params, effectFiltersOf(params.kind));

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
  const names = effectFiltersOf(params.kind);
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
    <details className="app-filter-group" open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        Що дає на листі{active > 0 ? <span className="app-muted"> · фільтрів: {active}</span> : null}
      </summary>
      <div className="app-filter-grid">
        {names.map((name) => (
          <Field
            key={name}
            as="select"
            label={EFFECT_LABELS[name].label}
            options={[{ value: "", label: EFFECT_LABELS[name].any }, ...options(name)]}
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
