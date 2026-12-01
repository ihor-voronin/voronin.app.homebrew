// `GET /api/v1/catalog`: the public catalog. Anyone gets page 1 (search and filters over everything); the next pages
// need a session and answer 401 `sign_in_required` without one, which the page shows as a prompt, not an error.
// `in_text=1` searches the descriptions too (name matches first; without `q` the server ignores it); `sort` is `new`
// (the default: with `q` the best matches first), `name` or `popular` (fewer than 5 players count as none).

import { type Category, request } from "./client";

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
  if (params.sort && params.sort !== "new") query.set("sort", params.sort);
  if (params.page > 1) query.set("page", String(params.page));
  const text = query.toString();
  return text ? `?${text}` : "";
}

export function searchCatalog(params: CatalogParams): Promise<CatalogPage> {
  return request("GET", `/catalog${catalogQuery(params)}`);
}
