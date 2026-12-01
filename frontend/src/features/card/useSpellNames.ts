import { useQueries, useQuery } from "@tanstack/react-query";

import { getEntry, getReferenceSpells, getVersion } from "../../api/client";
import { isObject } from "../effects/model";

/** What the rows call a spell nobody could name (a homebrew spell that is gone or private): never its id. */
export const SOME_SPELL = "закляття";

/** The ids of the homebrew spells a record's effects name (`{homebrew: id}` anywhere in `data`). */
export function homebrewSpellIds(value: unknown, found: Set<string> = new Set()): string[] {
  if (Array.isArray(value)) value.forEach((item) => homebrewSpellIds(item, found));
  else if (isObject(value)) {
    if (typeof value.homebrew === "string") found.add(value.homebrew);
    else Object.values(value).forEach((item) => homebrewSpellIds(item, found));
  }
  return [...found];
}

/** `spellName` for the card's rows: dnd's Ukrainian name of a book spell, the entry's own `name_uk` of a homebrew one
 * (both public, cached); «закляття» while a name is unknown, never a raw id. */
export function useSpellNames(data: unknown): (ref: unknown) => string {
  const book = useQuery({
    queryKey: ["reference-spells"],
    queryFn: getReferenceSpells,
    staleTime: Infinity,
    retry: 1,
    enabled: JSON.stringify(data ?? null).includes('"name_en"'),
  });
  const ids = homebrewSpellIds(data);
  const homebrew = useQueries({
    queries: ids.map((id) => ({
      queryKey: ["spell-name", id],
      queryFn: async () => {
        const entry = await getEntry(id);
        const version = await getVersion(id, entry.latest_version);
        return typeof version.compendium.name_uk === "string" ? version.compendium.name_uk : null;
      },
      staleTime: Infinity,
      retry: false,
    })),
  });
  return (ref) => {
    if (!isObject(ref)) return SOME_SPELL;
    if (typeof ref.name_en === "string") {
      const found = book.data?.find((spell) => spell.name_en === ref.name_en);
      return found?.name_uk || ref.name_en;
    }
    if (typeof ref.homebrew === "string") return homebrew[ids.indexOf(ref.homebrew)]?.data || SOME_SPELL;
    return SOME_SPELL;
  };
}
