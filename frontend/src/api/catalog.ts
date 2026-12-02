// `GET /api/v1/catalog`: the public catalog. Anyone gets page 1 (search and filters over everything); the next pages
// need a session and answer 401 `sign_in_required` without one, which the page shows as a prompt, not an error.
// `in_text=1` searches the descriptions too (name matches first; without `q` the server ignores it); `sort` is `new`
// (the default: with `q` the best matches first), `name` or `popular` (fewer than 5 players count as none). The effect
// filters (`effect`, `coverage`, `tag`, `spell`; an item's `attunement`, `charges`, `magic_bonus`, `base`), the kind
// filters (a spell's `school`, `class`, `ritual`, `concentration`, `cast`; an item's `type`; a subclass's `class`; a
// species' `subrace`, `size`, `speed`, `darkvision`; a feat's `prerequisite`, `ability`; an optional feature's
// `feature_type`; a background's `skill`) and any kind's `source`, `system` and `author` are sent only for the kinds
// that take them (the server's `kind_facets.filters_of`; anything else is a 422); each item says what it gives
// (`gives`) and, when it shows its author, the author's public handle (`author_handle`, what `?author=` takes).
// `GET /api/v1/catalog/kinds`: how many entries the search lists for each kind alone (the home page's buttons).

import { type Category, request } from "./client";

/** What a result row shows of the effects (`null`: nothing the sheet applies, or a spell): the badge, the chips (the
 * first grants, cut down to what a chip says) and an item's base, bonus and charges. */
export interface CatalogGives {
  coverage: "full" | "partial";
  grants: Record<string, unknown>[];
  /** How many more grants the card has. */
  more: number;
  charges: { max: number | null; on: string | null } | null;
  base: string | null;
  base_key: string | null;
  magic_bonus: number | null;
}

export interface CatalogItem {
  id: string;
  kind: Category;
  name_uk: string;
  name_en: string | null;
  /** Ready-made Ukrainian («Закляття, 1-й рівень, втілення»): shown as it is. */
  line: string;
  author: string | null;
  /** The author's public handle (what `?author=` takes); `null` when the entry hides its author. */
  author_handle?: string | null;
  version: number;
  /** Open5e's game system of an open material (`5e-2014`, `a5e`, `5e-2024`); `null` for a user's entry. */
  game_system?: string | null;
  /** «додали N»: how many players hold it in their library; `null` below 5 (the server never sends a smaller one). */
  added?: number | null;
  gives?: CatalogGives | null;
}

export interface CatalogPage {
  items: CatalogItem[];
  page: number;
  pages: number;
  total: number;
}

export interface CatalogParams {
  q: string;
  kind: Category | null;
  /** Spells only. */
  level: number | null;
  /** Items only: the server's key (`rare`, `very rare`…). */
  rarity: string | null;
  page: number;
  /** «Шукати й в описі». */
  in_text?: boolean;
  /** `new` when left out. */
  sort?: CatalogSort;
  /** The effect filters, each only where `FILTERS` allows it (the server answers 422 otherwise). */
  effect?: string | null;
  coverage?: string | null;
  tag?: string | null;
  /** A book spell's English name lowercased, or a homebrew spell's id. */
  spell?: string | null;
  /** Items: `1` / `0`. */
  attunement?: "1" | "0" | null;
  charges?: "1" | "0" | null;
  magic_bonus?: "1" | "2" | "3" | null;
  base?: string | null;
  /** A spell's school, list (`class`: also a subclass's class), `ritual`, `concentration` (`1` / `0`), casting time. */
  school?: string | null;
  class?: string | null;
  ritual?: "1" | "0" | null;
  concentration?: "1" | "0" | null;
  cast?: string | null;
  /** An item's type. */
  type?: string | null;
  /** A species: `base` / `sub`, its size, its walking speed in feet, darkvision (`1` / `0`). */
  subrace?: string | null;
  size?: string | null;
  speed?: string | null;
  darkvision?: "1" | "0" | null;
  /** A feat: has a prerequisite (`1` / `0`), an ability it raises. */
  prerequisite?: "1" | "0" | null;
  ability?: string | null;
  /** An optional feature's kind. */
  feature_type?: string | null;
  /** A background's skill. */
  skill?: string | null;
  /** Any kind: `open` / `players`, the game system, an author's public handle. */
  source?: string | null;
  system?: string | null;
  author?: string | null;
}

/** The effect filters, in the address's order. */
export const EFFECT_FILTERS = ["effect", "coverage", "tag", "spell", "attunement", "charges", "magic_bonus", "base"] as const;
export type EffectFilter = (typeof EFFECT_FILTERS)[number];
const COMMON_FILTERS: EffectFilter[] = ["effect", "coverage", "tag", "spell"];
const ITEM_FILTERS: EffectFilter[] = [...COMMON_FILTERS, "attunement", "charges", "magic_bonus", "base"];
/** The filters of a kind's own facets (the server's `kind_facets.KIND_FILTERS`), in the address's order. */
export const KIND_FILTERS = [
  "school",
  "class",
  "ritual",
  "concentration",
  "cast",
  "type",
  "subrace",
  "size",
  "speed",
  "darkvision",
  "prerequisite",
  "ability",
  "feature_type",
  "skill",
] as const;
export type KindFilter = (typeof KIND_FILTERS)[number];
/** The filters every kind takes, and «all kinds» too (`kind_facets.ANY_FILTERS`). */
export const ANY_FILTERS = ["source", "system", "author"] as const;
export type AnyFilter = (typeof ANY_FILTERS)[number];
/** Every filter, in the address's order. */
export const FILTERS = [...EFFECT_FILTERS, ...KIND_FILTERS, ...ANY_FILTERS] as const;
export type Filter = (typeof FILTERS)[number];
const OWN_FILTERS: Partial<Record<Category, KindFilter[]>> = {
  spell: ["school", "class", "ritual", "concentration", "cast"],
  item: ["type"],
  subclass: ["class"],
  species: ["subrace", "size", "speed", "darkvision"],
  feat: ["prerequisite", "ability"],
  optionalfeature: ["feature_type"],
  background: ["skill"],
};

/** Which effect filters a kind takes (the server's `effect_facets.FILTERS`): a spell none, an item all, the other
 * kinds and «all kinds» the common ones. */
export function effectFiltersOf(kind: Category | null): EffectFilter[] {
  if (kind === "spell") return [];
  return kind === "item" ? ITEM_FILTERS : COMMON_FILTERS;
}

/** The filters of the kind's own facets (none without a kind). */
export function kindFiltersOf(kind: Category | null): KindFilter[] {
  return (kind && OWN_FILTERS[kind]) || [];
}

/** Every filter a search of the kind takes (the server's `kind_facets.filters_of`). */
export function filtersOf(kind: Category | null): Filter[] {
  return [...effectFiltersOf(kind), ...kindFiltersOf(kind), ...ANY_FILTERS];
}

/** «Нові» (with a query: the best matches first), «За назвою», «Найчастіше додають». */
export const SORTS = ["new", "name", "popular"] as const;
export type CatalogSort = (typeof SORTS)[number];

export const SIGN_IN_REQUIRED = "sign_in_required";

/** The query string of a catalog request or of the page's own address: only what is set. */
export function catalogQuery(params: CatalogParams): string {
  const query = new URLSearchParams();
  if (params.q) query.set("q", params.q);
  if (params.kind) query.set("kind", params.kind);
  if (params.kind === "spell" && params.level !== null) query.set("level", String(params.level));
  if (params.kind === "item" && params.rarity) query.set("rarity", params.rarity);
  if (params.in_text) query.set("in_text", "1");
  const allowed = filtersOf(params.kind);
  for (const name of FILTERS) {
    const value = params[name];
    if (value && allowed.includes(name)) query.set(name, value);
  }
  if (params.sort && params.sort !== "new") query.set("sort", params.sort);
  if (params.page > 1) query.set("page", String(params.page));
  const text = query.toString();
  return text ? `?${text}` : "";
}

export function searchCatalog(params: CatalogParams): Promise<CatalogPage> {
  return request("GET", `/catalog${catalogQuery(params)}`);
}

/** One kind of «Що є в каталозі»: what `GET /api/v1/catalog?kind=<kind>` finds (its `total`; 0 too). */
export interface CatalogKindCount {
  kind: Category;
  count: number;
}

/** Every kind in the home page's order, with its count. */
export function catalogKinds(): Promise<{ kinds: CatalogKindCount[] }> {
  return request("GET", "/catalog/kinds");
}
