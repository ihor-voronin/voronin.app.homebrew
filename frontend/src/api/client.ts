// The API of the same origin (`/api/v1`). Errors are RFC 9457 problems (`application/problem+json`) and become
// `ApiError`. A 401 on an action that saves something sends the browser through sign-in and back to the page it
// was on; reads answer the 401 to the caller, which decides what to show.
//
// Not done: the brief's `&then=<action>` (repeat the action after sign-in). The server's `/login` takes only
// `return_to`; the editor keeps its draft in localStorage, so after returning the person loses nothing.

import { currentPath, loginUrl, nav } from "../app/navigation";

const API = "/api/v1";

export type Category =
  | "class"
  | "subclass"
  | "species"
  | "background"
  | "feat"
  | "optionalfeature"
  | "spell"
  | "item";
export type Visibility = "private" | "link" | "public";
/** A draft as the server stores it (`name_uk`, `text_uk`, `data`, `features`, …); the editors give it shape. */
export type Draft = Record<string, unknown>;

export interface Me {
  sub: string;
  name: string;
  picture: string | null;
}
export interface FieldProblem {
  path: string;
  message: string;
  /** What kind of problem, where the server names it (`name_taken`, `parent_not_public`, `subclass_spell_unavailable`). */
  code?: string;
}
export interface MineEntry {
  id: string;
  category: Category;
  name_uk: string;
  visibility: Visibility;
  show_author: boolean;
  latest_version: number;
  draft_rev: number;
  state: "unpublished" | "published" | "changed";
}
export interface LibraryItem {
  id: string;
  category: Category;
  name_uk: string | null;
  author_name: string | null;
  latest_version: number;
  origin: string;
  available: boolean;
}
export interface DraftState {
  category: Category;
  draft: Draft;
  draft_rev: number;
  latest_version: number;
  visibility: Visibility;
  show_author: boolean;
}
/** Where an open material comes from (`source` of the material itself, `based_on` of a copy of one). */
export interface SourceInfo {
  /** Anchors the book on `/licenses`. */
  document_key: string;
  document_title: string;
  publisher: string;
  authors: string;
  /** Open5e's game system: `5e-2014`, `5e-2024`, `a5e`. */
  game_system: string;
  /** `CC-BY-4.0`, `OGL-1.0a` or `ORC`. */
  license: string;
  url: string;
}
export interface EntryInfo {
  id: string;
  category: Category;
  author: { name: string; picture: string | null } | null;
  visibility: Visibility;
  latest_version: number;
  versions: number[];
  show_author?: boolean;
  source?: SourceInfo | null;
  based_on?: SourceInfo | null;
}
export interface Version {
  compendium: Record<string, unknown>;
  mechanics: Record<string, unknown> | null;
}

/** The builder's slot tables (`GET /meta/slot-tables`): `spell_slots` by caster type, 20 rows of 9 (slots of spell
 * levels 1–9); `pact_slots.pact`, 20 rows of [slots, slot level]. */
export interface SlotTables {
  spell_slots: Record<string, number[][]>;
  pact_slots: Record<string, number[][]>;
}

/** One of dnd's spells (`GET /reference/spells`): a subclass spell names it by `name_en`. */
export interface ReferenceSpell {
  name_uk: string | null;
  name_en: string;
}

/** One of dnd's species (`GET /reference/species`): its key (a subspecies' `subrace_of`) and the numbers the builder
 * merges into a subspecies of it, as dnd's mechanics record has them. */
export interface ReferenceSpecies {
  key: string;
  name_uk: string | null;
  name_en: string;
  [field: string]: unknown;
}

/** One key an effect may name and its Ukrainian label, as dnd-sheet shows it. */
export interface ReferenceKey {
  key: string;
  label: string;
}

/** The keys an effect may name (`GET /reference/keys`), from the pinned effects schema: the editor's pickers. */
export interface ReferenceKeys {
  abilities: ReferenceKey[];
  skills: ReferenceKey[];
  damage_types: ReferenceKey[];
  conditions: ReferenceKey[];
  senses: ReferenceKey[];
  movements: ReferenceKey[];
  armor: ReferenceKey[];
  weapons: ReferenceKey[];
  tools: ReferenceKey[];
  languages: ReferenceKey[];
  item_base: Record<"armor" | "shield" | "weapon" | "ammunition", ReferenceKey[]>;
  note_places: ReferenceKey[];
  bonus_targets: ReferenceKey[];
  advantage_targets: ReferenceKey[];
}

/** What the server said went wrong (or `status` 0, `code` `network`: it could not be reached). */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly title: string;
  readonly detail: string;
  readonly problems: FieldProblem[];

  constructor(status: number, code: string, title: string, detail = "", problems: FieldProblem[] = []) {
    super(detail ? `${title}. ${detail}` : title);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.title = title;
    this.detail = detail;
    this.problems = problems;
  }
}

function plainTitle(status: number): string {
  if (status >= 500) return "Сервіс тимчасово недоступний";
  if (status === 401) return "Потрібно увійти";
  if (status === 403) return "Доступ заборонено";
  if (status === 404) return "Не знайдено";
  return "Запит не вдалося виконати";
}

async function failure(response: Response): Promise<ApiError> {
  const status = response.status;
  if ((response.headers.get("Content-Type") ?? "").includes("json")) {
    try {
      const body = (await response.json()) as Record<string, unknown>;
      return new ApiError(
        status,
        typeof body.code === "string" ? body.code : `http_${status}`,
        typeof body.title === "string" ? body.title : plainTitle(status),
        typeof body.detail === "string" ? body.detail : "",
        Array.isArray(body.problems) ? (body.problems as FieldProblem[]) : [],
      );
    } catch {
      // not the JSON it said: the generic error below
    }
  }
  return new ApiError(status, `http_${status}`, plainTitle(status), "Спробуйте ще раз за хвилину.");
}

interface Options {
  /** The request saves something: a 401 sends the browser through sign-in. */
  saving?: boolean;
}

export async function request<T>(method: string, path: string, body?: unknown, options: Options = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const init: RequestInit = { method, headers, credentials: "same-origin" };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  let response: Response;
  try {
    response = await fetch(`${API}${path}`, init);
  } catch {
    throw new ApiError(0, "network", "Немає зв'язку з сервером", "Перевірте з'єднання й спробуйте ще раз.");
  }
  if (response.ok) {
    return (response.status === 204 ? undefined : await response.json()) as T;
  }
  const error = await failure(response);
  if (error.status === 401 && options.saving) nav.goto(loginUrl(currentPath()));
  throw error;
}

const enc = encodeURIComponent;

/** The signed-in user, or `null` without a session (that is no error). */
export async function getMe(): Promise<Me | null> {
  try {
    return await request<Me>("GET", "/me");
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null;
    throw error;
  }
}

/** Ends the session; the browser goes to the returned address, where id.voronin.app ends its own. */
export async function logout(): Promise<string> {
  return (await request<{ redirect: string }>("POST", "/auth/logout")).redirect;
}

export async function getMine(): Promise<MineEntry[]> {
  return (await request<{ entries: MineEntry[] }>("GET", "/mine")).entries;
}

export async function getLibrary(): Promise<LibraryItem[]> {
  return (await request<{ items: LibraryItem[] }>("GET", "/library/me")).items;
}

export function createEntry(category: Category, draft: Draft): Promise<{ id: string; draft_rev: number }> {
  return request("POST", "/entries", { category, draft }, { saving: true });
}

export function getDraft(id: string): Promise<DraftState> {
  return request("GET", `/entries/${enc(id)}/draft`);
}

export function saveDraft(id: string, draft: Draft, rev: number): Promise<{ draft_rev: number }> {
  return request("PUT", `/entries/${enc(id)}/draft`, { draft, draft_rev: rev }, { saving: true });
}

export function publish(id: string): Promise<{ n: number; changed: boolean }> {
  return request("POST", `/entries/${enc(id)}/publish`, undefined, { saving: true });
}

export function setSharing(
  id: string,
  visibility: Visibility,
  showAuthor: boolean,
): Promise<{ visibility: Visibility; show_author: boolean }> {
  return request("PUT", `/entries/${enc(id)}/sharing`, { visibility, show_author: showAuthor }, { saving: true });
}

export function getEntry(id: string): Promise<EntryInfo> {
  return request("GET", `/entries/${enc(id)}`);
}

/** Makes the reader's own private copy of an entry (an open material); returns the copy's id. */
export function forkEntry(id: string): Promise<{ id: string; draft_rev: number }> {
  return request("POST", `/entries/${enc(id)}/fork`, undefined, { saving: true });
}

export function getVersion(id: string, n: number): Promise<Version> {
  return request("GET", `/entries/${enc(id)}/versions/${n}`);
}

export function saveToLibrary(id: string): Promise<void> {
  return request("POST", `/library/${enc(id)}`, undefined, { saving: true });
}

export function unsave(id: string): Promise<void> {
  return request("DELETE", `/library/${enc(id)}`, undefined, { saving: true });
}

export function getSlotTables(): Promise<SlotTables> {
  return request("GET", "/meta/slot-tables");
}

/** dnd's spells, for the subclass spell picker (public, cached a day). */
export function getReferenceSpells(): Promise<ReferenceSpell[]> {
  return request("GET", "/reference/spells");
}

/** The keys an effect may name with their labels, for the effects editor (public, cached a day). */
export function getReferenceKeys(): Promise<ReferenceKeys> {
  return request("GET", "/reference/keys");
}

/** dnd's species with their numbers, for a subspecies' parent (public, cached a day). */
export function getReferenceSpecies(): Promise<ReferenceSpecies[]> {
  return request("GET", "/reference/species");
}
