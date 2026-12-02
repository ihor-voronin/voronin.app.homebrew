// `GET /api/v1/catalog`: the public catalog. Anyone gets page 1 (search and filters over everything); the next pages
// need a session and answer 401 `sign_in_required` without one, which the page shows as a prompt, not an error.
// `in_text=1` searches the descriptions too (name matches first; without `q` the server ignores it); `sort` is `new`
// (the default: with `q` the best matches first), `name` or `popular` (fewer than 5 players count as none). The effect
// filters (`effect`, `coverage`, `tag`, `spell`; an item's `attunement`, `charges`, `magic_bonus`, `base`) are sent only
// for the kinds that take them; each item says what it gives (`gives`).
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
}

/** The effect filters, in the address's order. */
export const EFFECT_FILTERS = ["effect", "coverage", "tag", "spell", "attunement", "charges", "magic_bonus", "base"] as const;
export type EffectFilter = (typeof EFFECT_FILTERS)[number];
const COMMON_FILTERS: EffectFilter[] = ["effect", "coverage", "tag", "spell"];
const ITEM_FILTERS: EffectFilter[] = [...COMMON_FILTERS, "attunement", "charges", "magic_bonus", "base"];

/** Which effect filters a kind takes (the server's `effect_facets.FILTERS`): a spell none, an item all, the other
 * kinds and «all kinds» the common ones. */
export function filtersOf(kind: Category | null): EffectFilter[] {
  if (kind === "spell") return [];
  return kind === "item" ? ITEM_FILTERS : COMMON_FILTERS;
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
  for (const name of EFFECT_FILTERS) {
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
