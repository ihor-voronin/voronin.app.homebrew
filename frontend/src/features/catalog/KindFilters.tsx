import { useState } from "react";

import type { CatalogParams } from "../../api/catalog";
import { Button, Field } from "../../brand";
import { OWN_CLASS } from "../card/facts";
import { useReferenceKeys } from "../effects/useReferenceKeys";
import { countSet, FILTER_DEFS, type Option, type OwnFilter, ownFiltersOf } from "./filters";

/** The section's options of `name`: dnd's own labels for skills and abilities once `GET /reference/keys` answers, and a
 * value from a link the list does not have (a homebrew class, an unusual speed) kept as chosen. */
function optionsOf(
  name: OwnFilter,
  value: string | null | undefined,
  kind: CatalogParams["kind"],
  dnd: Partial<Record<"skill" | "ability", Option[]>>,
): Option[] {
  const known = FILTER_DEFS[name].options;
  let options = known;
  if (name === "skill" || name === "ability") {
    const labelled = dnd[name];
    if (labelled) options = known.map((option) => labelled.find((found) => found.value === option.value) ?? option);
  }
  if (!value || options.some((option) => option.value === value)) return options;
  if (name === "speed") return [...options, { value, label: `${value} фт` }].sort((a, b) => Number(a.value) - Number(b.value));
  if (name === "class" && kind === "subclass") return [{ value, label: OWN_CLASS }, ...options];
  return options;
}

/** How many of the section's filters are set. */
export const activeOwnFilters = (params: CatalogParams): number => countSet(params, ownFiltersOf(params.kind));

/**
 * «Властивості й джерело»: the chosen kind's own filters (a spell's school, an item's type, a species' size…), then
 * source and system for any kind, folded until opened; open from the start when one is set.
 */
export function KindFilters({
  params,
  update,
}: {
  params: CatalogParams;
  update: (patch: Partial<CatalogParams>) => void;
}) {
  const names = ownFiltersOf(params.kind);
  const active = activeOwnFilters(params);
  const [open, setOpen] = useState(active > 0);
  const { keys } = useReferenceKeys(open && (names.includes("skill") || names.includes("ability")));
  const dnd = {
    skill: keys?.skills.map(({ key, label }) => ({ value: key, label })),
    ability: keys?.abilities.map(({ key, label }) => ({ value: key, label })),
  };

  return (
    <details className="app-filter-group" open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        Властивості й джерело{active > 0 ? <span className="app-muted"> · вибрано: {active}</span> : null}
      </summary>
      <div className="app-filter-grid">
        {names.map((name) => (
          <Field
            key={name}
            as="select"
            label={FILTER_DEFS[name].label}
            options={[{ value: "", label: FILTER_DEFS[name].any }, ...optionsOf(name, params[name], params.kind, dnd)]}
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
          Скинути
        </Button>
      ) : null}
    </details>
  );
}
