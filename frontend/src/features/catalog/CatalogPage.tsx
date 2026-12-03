import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { type FormEvent, Fragment, type ReactNode, useEffect, useId, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { track } from "../../analytics";
import {
  type CatalogItem,
  catalogQuery,
  type CatalogParams,
  type CatalogSort,
  FILTERS,
  filtersOf,
  SIGN_IN_REQUIRED,
  SORTS,
  searchCatalog,
} from "../../api/catalog";
import { ApiError, getLibrary, getReferenceSpells } from "../../api/client";
import { loginUrl } from "../../app/navigation";
import { useTitle } from "../../app/useTitle";
import { Button, EmptyState, Field, Notice, Rows, Spinner, Switch, Tag } from "../../brand";
import { useMe } from "../../session";
import type { PreviewLabels } from "../effects/effectsPreview";
import { isObject } from "../effects/model";
import { useReferenceKeys } from "../effects/useReferenceKeys";
import { isCategory, KINDS } from "../kinds";
import { systemMarker } from "../systems";
import "./catalog.css";
import { EffectFilters } from "./EffectFilters";
import { countSet, filterValue } from "./filters";
import { KindFilters } from "./KindFilters";
import { KindIcon } from "./KindIcon";
import { LibraryButton, type LibraryState } from "./LibraryButton";
import { phraseFilters } from "./phrases";
import { CoverageBadge, RowDetail } from "./RowGives";

const DEBOUNCE_MS = 300;
const MAX_Q = 100;
/** The search form's `action`: the route template, never the address with the query (GA4 sends a form's `action`). */
const FORM_ACTION = "/catalog";

/** The server's rarity keys (`GET /catalog?rarity=`); «Звичайний» is `common` (`none` means the same). */
const RARITIES = [
  { value: "common", label: "Звичайний" },
  { value: "uncommon", label: "Незвичайний" },
  { value: "rare", label: "Рідкісний" },
  { value: "very rare", label: "Дуже рідкісний" },
  { value: "legendary", label: "Легендарний" },
  { value: "artifact", label: "Артефакт" },
];
const LEVELS = [
  { value: "", label: "Будь-який" },
  { value: "0", label: "Замовляння" },
  ...Array.from({ length: 9 }, (_, index) => ({ value: String(index + 1), label: `${index + 1}-й рівень` })),
];
const ANY_RARITY = [{ value: "", label: "Будь-яка" }, ...RARITIES];
/** The sorts; `new` with a query is the best matches first (then the newest), so it says so. */
function sortOptions(searching: boolean): { value: CatalogSort; label: string }[] {
  return [
    { value: "new", label: searching ? "Найкращі збіги" : "Нові" },
    { value: "name", label: "За назвою" },
    { value: "popular", label: "Найчастіше додають" },
  ];
}
/** «додали N» from this many players up (the server sends nothing smaller: one player's library stays private). */
const ADDED_SHOWN_FROM = 5;

function isSort(value: string | null): value is CatalogSort {
  return SORTS.some((sort) => sort === value);
}

/** The address of an author's entries in the catalog. */
const authorHref = (handle: string): string => `/catalog${catalogQuery({ q: "", kind: null, level: null, rarity: null, page: 1, author: handle })}`;

/** The line under a result's name: the kind's words, the author when shown (a link to their entries when the entry
 * gives their handle), «додали N» when N ≥ 5. */
function rowText(item: CatalogItem): ReactNode {
  const added = item.added != null && item.added >= ADDED_SHOWN_FROM ? `додали ${item.added}` : null;
  const author = item.author && item.author_handle ? (
    <Link className="vo-link app-result-author" to={authorHref(item.author_handle)}>
      {item.author}
    </Link>
  ) : (
    item.author
  );
  const parts: ReactNode[] = [item.line, author, added].filter(Boolean);
  return parts.map((part, index) => (
    <Fragment key={index}>
      {index > 0 ? " · " : null}
      {part}
    </Fragment>
  ));
}

/**
 * What the address says, made safe: an unknown kind, a level outside a spell search, a stray rarity, an unknown sort
 * or a filter the kind does not take (or with a value the server does not know) is dropped.
 */
export function paramsOf(search: URLSearchParams): CatalogParams {
  const kind = search.get("kind");
  const category = isCategory(kind) ? kind : null;
  const filters = Object.fromEntries(FILTERS.map((name) => [name, filterValue(name, search.get(name), category)]));
  const level = Number(search.get("level"));
  const rarity = search.get("rarity");
  const page = Number(search.get("page"));
  const sort = search.get("sort");
  return {
    q: (search.get("q") ?? "").trim().slice(0, MAX_Q),
    kind: isCategory(kind) ? kind : null,
    level: kind === "spell" && /^\d$/.test(search.get("level") ?? "") && Number.isInteger(level) && level >= 0 && level <= 9 ? level : null,
    rarity: kind === "item" && RARITIES.some((entry) => entry.value === rarity) ? rarity : null,
    page: Number.isInteger(page) && page >= 1 && page <= 1000 ? page : 1,
    in_text: search.get("in_text") === "1",
    sort: isSort(sort) ? sort : "new",
    ...(filters as Partial<CatalogParams>),
  };
}

/** The chips' words: dnd's labels and the book spells' Ukrainian names, asked for only when a result needs them. */
function useChipLabels(items: CatalogItem[] | undefined): PreviewLabels {
  const gives = (items ?? []).map((item) => item.gives).filter((found) => found != null);
  const { keys } = useReferenceKeys(gives.length > 0);
  const named = gives.some((found) => found.grants.some((grant) => isObject(grant.spell) && typeof grant.spell.name_en === "string"));
  const book = useQuery({ queryKey: ["reference-spells"], queryFn: getReferenceSpells, staleTime: Infinity, retry: 1, enabled: named });
  return {
    keys,
    spellName: (ref) => {
      if (isObject(ref) && typeof ref.name_en === "string") {
        const name = ref.name_en;
        return book.data?.find((spell) => spell.name_en === name)?.name_uk || name;
      }
      return "закляття"; // a homebrew spell: its name is on its own card
    },
  };
}

/** The row's tags: the badge of what the sheet applies, and an open material's system other than 5e 2014. */
function rowTags(item: CatalogItem) {
  const system = systemMarker(item.game_system);
  if (!item.gives && !system) return null;
  return (
    <span className="app-row-tags">
      {item.gives ? <CoverageBadge gives={item.gives} /> : null}
      {system ? <Tag tone="warn">{system}</Tag> : null}
    </span>
  );
}

/** What the reader can do with the library from a row: a guest's sign-in link, or the signed-in player's library state
 * of each entry (`pending`, a waiting button, while who they are or their library is not known yet). */
type RowLibrary = { here: string; stateOf: (id: string) => LibraryState | "guest" };

/**
 * One result: its name is the link to the card, stretched over the whole row, so the author's name in the line can be
 * a link of its own (a link cannot hold another).
 */
function ResultRow({ item, labels, library }: { item: CatalogItem; labels: PreviewLabels; library: RowLibrary }) {
  const titleId = useId();
  const tags = rowTags(item);
  const state = library.stateOf(item.id);
  const save =
    state !== "created" ? <LibraryButton id={item.id} describedBy={titleId} state={state} here={library.here} /> : null;
  return (
    <li className="vo-row app-result">
      <span className="vo-row-main">
        <a id={titleId} className="vo-row-title app-result-link" href={`/e/${encodeURIComponent(item.id)}`}>
          {item.name_uk}
        </a>
        <span className="vo-row-text">{rowText(item)}</span>
        {item.name_en || item.gives ? (
          <span className="vo-row-detail">
            <RowDetail nameEn={item.name_en} gives={item.gives} labels={labels} />
          </span>
        ) : null}
      </span>
      {tags || save ? (
        <span className="vo-row-end">
          {tags}
          {save}
        </span>
      ) : null}
    </li>
  );
}

function Pager({ page, pages, go }: { page: number; pages: number; go: (page: number) => void }) {
  return (
    <nav className="vo-cluster app-pager" aria-label="Сторінки">
      <Button variant="secondary" className="vo-btn-sm" disabled={page <= 1} onClick={() => go(page - 1)}>
        Назад
      </Button>
      <span className="app-muted">
        Сторінка {page} з {pages}
      </span>
      <Button variant="secondary" className="vo-btn-sm" disabled={page >= pages} onClick={() => go(page + 1)}>
        Далі
      </Button>
    </nav>
  );
}

/** «Каталог»: the public entries, searchable by text, kind, spell level, item rarity, the kind's own properties,
 * source, system, author and what they give on the sheet; a known phrase in the query offers itself as a filter. The
 * address holds the state. */
export function CatalogPage() {
  useTitle("Каталог");
  const [search, setSearch] = useSearchParams();
  const params = paramsOf(search);
  const me = useMe();
  const [text, setText] = useState(params.q);
  const committed = useRef(params.q);

  /** One change of the query; every change but the page goes back to page 1, a kind change drops the other kind's filter. */
  function update(patch: Partial<CatalogParams>, replace = false) {
    setSearch(
      (previous) => {
        const next = { ...paramsOf(previous), ...patch };
        if (patch.kind !== undefined) next.level = next.rarity = null;
        if (patch.page === undefined) next.page = 1;
        return new URLSearchParams(catalogQuery(next));
      },
      { replace },
    );
  }

  function commit(raw: string, replace: boolean) {
    const q = raw.trim().replace(/\s+/g, " ");
    if (q === committed.current) return;
    committed.current = q;
    if (q) track("catalog_search", params.kind ? { kind: params.kind } : {});
    update({ q }, replace);
  }

  // The address changed from outside (back, a link): the box follows, unless it is what this box just wrote.
  useEffect(() => {
    if (params.q !== committed.current) {
      committed.current = params.q;
      setText(params.q);
    }
  }, [params.q]);

  // Typing: the address follows 300 ms after the last key.
  useEffect(() => {
    if (text.trim().replace(/\s+/g, " ") === committed.current) return;
    const timer = window.setTimeout(() => commit(text, true), DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text]);

  const result = useQuery({
    queryKey: ["catalog", params],
    queryFn: () => searchCatalog(params),
    placeholderData: keepPreviousData,
    retry: false,
  });
  const labels = useChipLabels(result.data?.items);
  const here = `/catalog${catalogQuery(params)}`;
  const guest = !me.isPending && !me.data;
  // The whole library in one request (the card page's query, so a save there or here is seen in both), never one per row.
  // 30 s: paging and filtering do not ask again; a save here invalidates it.
  const library = useQuery({
    queryKey: ["library"],
    queryFn: getLibrary,
    enabled: Boolean(me.data),
    retry: false,
    staleTime: 30_000,
  });
  const origins = new Map<string, LibraryState>(
    (library.data ?? []).map((entry) => [entry.id, entry.origin === "created" ? "created" : "saved"]),
  );
  // While who the reader is loads, every row holds a waiting button: no shift when it turns into a link or a state.
  const rowLibrary: RowLibrary = {
    here,
    stateOf: (id) => (me.isPending ? "pending" : guest ? "guest" : library.isPending ? "pending" : (origins.get(id) ?? "none")),
  };
  const phrases = phraseFilters(params.q, params.kind, params);
  // The author's name from the results; «цей автор» while they are not known (loading, none, an error).
  const authorName = params.author
    ? (result.data?.items.find((item) => item.author_handle === params.author)?.author ?? "цей автор")
    : null;

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    commit(text, false);
  }

  let body;
  if (result.error instanceof ApiError && result.error.code === SIGN_IN_REQUIRED) {
    body = (
      <EmptyState
        title={result.error.title}
        text={result.error.detail}
        action={
          <>
            <a className="vo-btn vo-btn-primary" href={loginUrl(here)}>
              Увійти
            </a>
            <Link className="vo-btn vo-btn-secondary" to={`/catalog${catalogQuery({ ...params, page: 1 })}`}>
              До перших записів
            </Link>
          </>
        }
      />
    );
  } else if (result.isError) {
    body = (
      <Notice tone="error" title="Не вдалося завантажити каталог">
        Спробуйте оновити сторінку за хвилину.
      </Notice>
    );
  } else if (!result.data) {
    body = <Spinner label="Завантажуємо каталог" />;
  } else if (result.data.items.length === 0) {
    const filtered = Boolean(params.q || params.kind || countSet(params, filtersOf(params.kind)) > 0);
    body = filtered ? (
      <EmptyState title="Нічого не знайдено" text="Спробуйте інші слова або зніміть фільтри." />
    ) : (
      <EmptyState
        title="Тут ще нічого немає — опублікуйте перший запис"
        text="Публічні записи з'являються тут одразу після публікації."
        action={
          <Link className="vo-btn vo-btn-primary" to="/new">
            Створити запис
          </Link>
        }
      />
    );
  } else {
    const { items, page, pages, total } = result.data;
    body = (
      <div className="vo-stack">
        <Rows label="Записи каталогу">
          {items.map((item) => (
            <ResultRow key={item.id} item={item} labels={labels} library={rowLibrary} />
          ))}
        </Rows>
        {me.data && pages > 1 ? <Pager page={page} pages={pages} go={(next) => update({ page: next })} /> : null}
        {guest && pages > 1 ? (
          <p>
            <a className="vo-btn vo-btn-secondary" href={loginUrl(here)}>
              Увійдіть, щоб побачити всі {total}
            </a>
          </p>
        ) : null}
      </div>
    );
  }

  return (
    <main className="vo-page app-catalog">
      <div className="vo-page-head">
        <h1 className="vo-h1">Каталог</h1>
        <p className="vo-lead">Записи, які автори зробили публічними: закляття, предмети, класи та решта.</p>
      </div>
      <form
        id="catalog-search"
        name="catalog-search"
        role="search"
        action={FORM_ACTION}
        className="app-catalog-search"
        onSubmit={onSubmit}
      >
        <Field
          label="Пошук"
          type="search"
          name="q"
          value={text}
          maxLength={MAX_Q}
          autoComplete="off"
          placeholder="Назва або слово з тексту"
          onChange={(event: { target: { value: string } }) => setText(event.target.value)}
        />
        <Button variant="primary" type="submit">
          Шукати
        </Button>
      </form>
      {authorName !== null || phrases.length > 0 ? (
        <div className="vo-cluster app-catalog-chips" role="group" aria-label="Фільтри пошуку">
          {authorName !== null ? (
            <button
              className="vo-chip"
              type="button"
              aria-pressed="true"
              aria-label={`Прибрати фільтр «Автор: ${authorName}»`}
              onClick={() => update({ author: null })}
            >
              Автор: {authorName}
              <span aria-hidden="true">×</span>
            </button>
          ) : null}
          {phrases.map(({ label, patch }) => (
            <button key={label} className="vo-chip app-phrase-chip" type="button" onClick={() => update(patch)}>
              Шукати як фільтр: {label}
            </button>
          ))}
        </div>
      ) : null}
      <div className="app-catalog-options">
        <Switch
          label="Шукати й в описі"
          checked={Boolean(params.in_text)}
          onChange={(event: { target: { checked: boolean } }) => update({ in_text: event.target.checked })}
        />
        <Field
          as="select"
          label="Сортування"
          className="app-catalog-select"
          options={sortOptions(Boolean(params.q))}
          value={params.sort ?? "new"}
          onChange={(event: { target: { value: string } }) =>
            update({ sort: isSort(event.target.value) ? event.target.value : "new" })
          }
        />
      </div>
      {/* One row of kinds: on a phone it scrolls sideways instead of wrapping. */}
      <div className="app-kinds" role="group" aria-label="Тип запису">
        {KINDS.map((kind) => (
          <button
            key={kind.id}
            className="vo-chip app-kind"
            type="button"
            aria-pressed={params.kind === kind.id}
            onClick={() => update({ kind: params.kind === kind.id ? null : kind.id })}
          >
            <KindIcon kind={kind.id} />
            {kind.plural}
          </button>
        ))}
      </div>
      {params.kind === "spell" ? (
        <Field
          as="select"
          label="Рівень"
          className="app-catalog-select"
          options={LEVELS}
          value={params.level === null ? "" : String(params.level)}
          onChange={(event: { target: { value: string } }) =>
            update({ level: event.target.value === "" ? null : Number(event.target.value) })
          }
        />
      ) : null}
      {params.kind === "item" ? (
        <Field
          as="select"
          label="Рідкість"
          className="app-catalog-select"
          options={ANY_RARITY}
          value={params.rarity ?? ""}
          onChange={(event: { target: { value: string } }) => update({ rarity: event.target.value || null })}
        />
      ) : null}
      <KindFilters key={`own-${params.kind ?? "all"}`} params={params} update={update} />
      <EffectFilters key={params.kind ?? "all"} params={params} update={update} />
      <div aria-live="polite">{body}</div>
    </main>
  );
}
