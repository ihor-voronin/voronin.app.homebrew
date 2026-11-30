import { useQuery } from "@tanstack/react-query";

import { type Category, getMine, type MineEntry } from "../../api/client";

/** The compendium id a published entry has in dnd-sheet: `homebrew/<category>/<entry id>`. */
export const compendiumId = (entry: Pick<MineEntry, "id" | "category">): string => `homebrew/${entry.category}/${entry.id}`;

/** The author's own published entries of a category (a draft never published has no record to point at). */
export function useOwnPublished(category: Category): MineEntry[] {
  const mine = useQuery({ queryKey: ["mine"], queryFn: getMine, retry: false, staleTime: 30_000 });
  return (mine.data ?? []).filter((entry) => entry.category === category && entry.latest_version > 0);
}
