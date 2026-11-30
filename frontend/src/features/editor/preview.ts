import type { Category, Draft } from "../../api/client";
import { dataOf } from "./draft";
import { featuresOf } from "./FeatureList";

const WITH_MECHANICS = new Set<Category>(["class", "species", "background"]);
const WITH_FEATURES = new Set<Category>(["class", "subclass", "species"]);

/** The text the builder publishes (`build._text`): the author's text, then each feature by level as
 * `### Name (N-й рівень)` and its text, so the preview card has the same sections as the published one. */
function publishedText(category: Category, draft: Draft): string {
  const own = typeof draft.text_uk === "string" ? draft.text_uk.trim() : "";
  const parts = own ? [own] : [];
  if (WITH_FEATURES.has(category)) {
    const features = [...featuresOf(draft)].sort((a, b) => a.level - b.level);
    for (const feature of features) {
      const heading = `### ${feature.name} (${feature.level}-й рівень)`;
      const text = typeof feature.text_uk === "string" ? feature.text_uk.trim() : "";
      parts.push(text ? `${heading}\n\n${text}` : heading);
    }
  }
  return parts.join("\n\n");
}

/** What the card shows of a draft: the name, the data and the text (with the features, as published), in the shape
 * of a published version. (The server builds the full records on publishing; the preview needs no more than the card
 * draws.) */
export function draftToPreview(category: Category, draft: Draft) {
  const mechanics = WITH_MECHANICS.has(category) && draft.mechanics && typeof draft.mechanics === "object";
  return {
    compendium: {
      category,
      name_uk: typeof draft.name_uk === "string" ? draft.name_uk : "",
      name_en: typeof draft.name_en === "string" ? draft.name_en : null,
      text_uk: publishedText(category, draft),
      data: dataOf(draft),
    },
    mechanics: mechanics ? (draft.mechanics as Record<string, unknown>) : null,
  };
}
