import { useReferenceKeys } from "../effects/useReferenceKeys";

/** The kinds whose card says «Мови». */
const WITH_LANGUAGES = new Set(["species", "background"]);

/**
 * dnd's labels of the language keys for «Мови» (`GET /reference/keys`, cached for the session), asked for only for a
 * species or a background: `null` while they load, so a raw key never flashes; `{}` when they cannot be loaded (the
 * keys stand in, as «Що дає на листі» does).
 */
export function useLanguageLabels(category: string): Record<string, string> | null {
  const { keys, failed } = useReferenceKeys(WITH_LANGUAGES.has(category));
  if (keys) return Object.fromEntries(keys.languages.map(({ key, label }) => [key, label]));
  return failed ? {} : null;
}
