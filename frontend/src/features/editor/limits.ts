/**
 * How long what the author types may be before the entry is published: the server refuses a longer field with a
 * problem at its path, but saves the draft whatever its length. Mirrors `src/homebrew/authoring/domain/limits.py`:
 * change both together. The effects' own limits (`maxLength` of `contract/effects.schema.json`) and an own language's
 * (60) are their fields' `limit`s the same way: counted, never cut; the contract refuses a longer one on publish, said
 * and coded as these (`too_long`).
 */

/** `name_uk`, `name_en`, a feature's `name`. */
export const MAX_NAME = 120;
/** Every other string of `data` or `mechanics`: a top-level value, an item of a word list (each counted on its own),
 * a string nested in an object (a starting-equipment item's name, a multiclass proficiency). */
export const MAX_SHORT = 300;
/** `text_uk`, a feature's `text_uk` and the long texts of `data` (`LONG_TEXT_KEYS`). */
export const MAX_TEXT = 20_000;
/** The keys of `data` that hold a long text (the multiline fields), not a one-line value. */
export const LONG_TEXT_KEYS: readonly string[] = ["at_higher_levels"];

/** The limit of `data.<key>`: a long text's or a one-line value's. */
export const dataLimit = (key: string): number => (LONG_TEXT_KEYS.includes(key) ? MAX_TEXT : MAX_SHORT);

/** Characters as the server counts them (Python `len`): code points, so an emoji is one. */
export const lengthOf = (text: string): number => Array.from(text).length;

/** An own language's text as dnd-sheet (and the server's contract check) counts it: without the spaces at its ends. */
export const trimmedLength = (text: string): number => lengthOf(text.trim());

/** «20 000»: thousands with a no-break space, as the server's messages write them. */
export const formatCount = (n: number): string => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");

/** How full a field is: `near` from 90 % of its limit, `over` past it. */
export type Fullness = "ok" | "near" | "over";

export function fullness(length: number, limit: number): Fullness {
  if (length > limit) return "over";
  return length >= limit * 0.9 ? "near" : "ok";
}

/** The code of the server's length problem: the editor drops it once the field it names is edited. */
export const TOO_LONG_CODE = "too_long";

/** How much of an item a message quotes to say which one it is (the server's `EXCERPT`). */
export const EXCERPT = 24;

/** The server's message: «Не довше 120 символів: зараз 135, скоротіть на 15». */
export const tooLong = (length: number, limit: number): string =>
  `Не довше ${formatCount(limit)} символів: зараз ${formatCount(length)}, скоротіть на ${formatCount(length - limit)}`;

/** `text` of at most `limit` characters: its start and «…» when it is longer (the server's `excerpt`). */
export function excerpt(text: string, limit = EXCERPT): string {
  const chars = Array.from(text);
  return chars.length <= limit ? text : `${chars.slice(0, limit - 1).join("").trimEnd()}…`;
}

/** The server's message for an item of a list: «Пункт 2 («…»): не довше 300 символів: …». */
export function itemTooLong(index: number, item: string, limit: number): string {
  const message = tooLong(lengthOf(item), limit);
  return `Пункт ${index + 1} («${excerpt(item)}»): ${message[0].toLowerCase()}${message.slice(1)}`;
}
