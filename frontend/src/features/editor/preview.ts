import type { Category, Draft } from "../../api/client";
import { dataOf } from "./draft";

const WITH_MECHANICS = new Set<Category>(["class", "species", "background"]);

/** What the card shows of a draft: the name, the data and the text, in the shape of a published version. (The server
 * builds the full records on publishing; the preview needs no more than the card draws.) */
export function draftToPreview(category: Category, draft: Draft) {
  const mechanics = WITH_MECHANICS.has(category) && draft.mechanics && typeof draft.mechanics === "object";
  return {
    compendium: {
      category,
      name_uk: typeof draft.name_uk === "string" ? draft.name_uk : "",
      name_en: typeof draft.name_en === "string" ? draft.name_en : null,
      text_uk: typeof draft.text_uk === "string" ? draft.text_uk : "",
      data: dataOf(draft),
    },
    mechanics: mechanics ? (draft.mechanics as Record<string, unknown>) : null,
  };
}
