import type { Draft, Version } from "../../api/client";
import { dataOf, mechanicsOf } from "./draft";

/** What the builder writes into every record itself: never copied from the parent. */
const OWN_KEYS = new Set(["name_en", "source_id", "edition", "srd", "basic_rules", "subrace_of"]);
const DATA_KEYS = ["ability_increases", "size", "speed"] as const;
const OWN_SPECIES = /^homebrew\/species\/(hb-[a-z0-9]{10})$/;

/** The entry id of the author's own species a `subrace_of` names, or `null` for a book species or nothing. */
export function parentEntryId(subraceOf: unknown): string | null {
  const match = typeof subraceOf === "string" ? OWN_SPECIES.exec(subraceOf) : null;
  return match ? match[1] : null;
}

/**
 * The subspecies with its parent's fields (P3.2): dnd-sheet reads a subspecies record alone, so it must say
 * everything the parent says. The parent's mechanics and its size, speed and ability increases replace the draft's;
 * the draft keeps its own name, text, features and `subrace_of`. The author then changes what differs.
 */
export function inheritFromParent(draft: Draft, parent: Pick<Version, "mechanics"> & { compendium: { data?: unknown } }): Draft {
  const data = dataOf(draft);
  const mechanics = mechanicsOf(draft);
  const parentData = (parent.compendium.data && typeof parent.compendium.data === "object" ? parent.compendium.data : {}) as Record<
    string,
    unknown
  >;
  const inherited = Object.fromEntries(Object.entries(parent.mechanics ?? {}).filter(([key]) => !OWN_KEYS.has(key)));
  return {
    ...draft,
    data: {
      ...data,
      ...Object.fromEntries(DATA_KEYS.filter((key) => key in parentData).map((key) => [key, structuredClone(parentData[key])])),
    },
    mechanics: { ...mechanics, ...structuredClone(inherited), subrace_of: mechanics.subrace_of ?? data.subrace_of ?? null },
  };
}
