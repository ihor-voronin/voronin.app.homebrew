/**
 * How long what the author types may be before the entry is published: the server refuses a longer field with a
 * problem at its path, but saves the draft whatever its length. Mirrors `src/homebrew/authoring/domain/limits.py`:
 * change both together. The effects' own limits (`maxLength` of `contract/effects.schema.json`) stay on their fields.
 */

/** `name_uk`, `name_en`, a feature's `name`. */
export const MAX_NAME = 120;
/** Every one-line string of `data` or `mechanics`: a top-level value, or a string in a top-level list. */
export const MAX_SHORT = 300;
/** `text_uk`, a feature's `text_uk` and the long texts of `data` (`LONG_TEXT_KEYS`). */
export const MAX_TEXT = 20_000;
/** The keys of `data` that hold a long text (the multiline fields), not a one-line value. */
export const LONG_TEXT_KEYS: readonly string[] = ["at_higher_levels"];

/** The limit of `data.<key>`: a long text's or a one-line value's. */
export const dataLimit = (key: string): number => (LONG_TEXT_KEYS.includes(key) ? MAX_TEXT : MAX_SHORT);

/** Characters as the server counts them (Python `len`): code points, so an emoji is one. */
export const lengthOf = (text: string): number => Array.from(text).length;

/** «20 000»: thousands with a no-break space, as the server's messages write them. */
export const formatCount = (n: number): string => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, " ");

/** How full a field is: `near` from 90 % of its limit, `over` past it. */
export type Fullness = "ok" | "near" | "over";

export function fullness(length: number, limit: number): Fullness {
  if (length > limit) return "over";
  return length >= limit * 0.9 ? "near" : "ok";
}
