import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { ApiError, type Category, getLibrary, getMine, type LibraryItem, type MineEntry } from "../../api/client";
import { loginUrl } from "../../app/navigation";
import { useTitle } from "../../app/useTitle";
import { EmptyState, Notice, Row, Rows, Spinner, Tag } from "../../brand";
import dndMark from "voronin.app.brand/assets/projects/dnd/favicon-32.svg";
import { KINDS, kindOf } from "../kinds";

interface Item {
  id: string;
  category: Category;
  title: string;
  /** Made by the person (their drafts and published entries) or saved from someone else. */
  group: "created" | "saved";
  state: MineEntry["state"] | null;
  author: string | null;
  available: boolean;
  href: string | null;
}

/** `/mine` has every own entry, drafts too; `/library/me` has the published created ones and the saved. Own first. */
export function mergeItems(mine: MineEntry[], library: LibraryItem[]): Item[] {
  const own = new Set(mine.map((entry) => entry.id));
  const items: Item[] = mine.map((entry) => ({
    id: entry.id,
    category: entry.category,
    title: entry.name_uk.trim() || "Без назви",
    group: "created",
    state: entry.state,
    author: null,
    available: true,
    href: entry.state === "unpublished" ? `/e/${entry.id}/edit` : `/e/${entry.id}`,
  }));
  for (const item of library) {
    if (own.has(item.id)) continue;
    items.push({
      id: item.id,
      category: item.category,
      title: item.name_uk?.trim() || "Запис без назви",
      group: item.origin === "created" ? "created" : "saved",
      state: null,
      author: item.author_name,
      available: item.available,
      href: item.available ? `/e/${item.id}` : null,
    });
  }
  return items;
}

function ItemRow({ item, selected }: { item: Item; selected: boolean }) {
  const kind = kindOf(item.category);
  const text = (
    <>
      {kind ? <Tag tone={selected ? "accent" : undefined}>{kind.singular}</Tag> : null}
      {item.author ? <span className="app-row-author">{item.author}</span> : null}
    </>
  );
  let end = null;
  if (!item.available) {
    end = <span className="vo-status vo-status-off">Недоступний</span>;
  } else if (item.state === "unpublished") {
    end = <Tag tone="warn">Чернетка</Tag>;
  } else if (item.state) {
    end = (
      <>
        <span className="vo-status vo-status-ok">Опубліковано</span>
        {item.state === "changed" ? <Tag tone="warn">Є зміни</Tag> : null}
      </>
    );
  } else if (item.group === "saved") {
    end = <Tag tone="quiet">Збережене</Tag>;
  }
  return (
    <Row
      title={item.title}
      text={text}
      end={end}
      href={item.href ?? undefined}
      className={item.available ? undefined : "app-row-muted"}
    />
  );
}

/** «Моє homebrew»: what the person created (drafts too) and saved, by kind. */
export function LibraryPage() {
  useTitle("Моє homebrew");
  const { pathname, search } = useLocation();
  const mine = useQuery({ queryKey: ["mine"], queryFn: getMine, retry: false });
  const library = useQuery({ queryKey: ["library"], queryFn: getLibrary, retry: false });
  const [kind, setKind] = useState<Category>("spell");
  const [shown, setShown] = useState({ created: true, saved: true });

  const error = mine.error ?? library.error;
  const failed = mine.isError || library.isError;
  const signedOut = error instanceof ApiError && error.status === 401;

  function toggle(group: "created" | "saved") {
    const other = group === "created" ? "saved" : "created";
    // One filter stays on: with both off the list would be empty for no reason.
    if (shown[group] && !shown[other]) return;
    setShown({ ...shown, [group]: !shown[group] });
  }

  let body;
  if (signedOut) {
    body = (
      <EmptyState
        title="Увійдіть, щоб побачити свої записи"
        text="Створене й збережене лежить у вашій бібліотеці на id.voronin.app-акаунті."
        action={
          <a className="vo-btn vo-btn-primary" href={loginUrl(pathname + search)}>
            Увійти
          </a>
        }
      />
    );
  } else if (failed) {
    body = (
      <Notice tone="error" title="Не вдалося завантажити бібліотеку">
        Спробуйте оновити сторінку за хвилину.
      </Notice>
    );
  } else if (mine.isPending || library.isPending) {
    body = <Spinner label="Завантажуємо бібліотеку" />;
  } else {
    const visible = mergeItems(mine.data, library.data).filter((item) => shown[item.group]);
    const selected = KINDS.find((entry) => entry.id === kind) ?? KINDS[0];
    const here = visible.filter((item) => item.category === selected.id);
    const creating = selected.editable ? selected : KINDS[0];
    body = (
      <div className="vo-stack">
        <div className="vo-cluster" role="group" aria-label="Показати">
          <button className="vo-chip" type="button" aria-pressed={shown.created} onClick={() => toggle("created")}>
            Створені
          </button>
          <button className="vo-chip" type="button" aria-pressed={shown.saved} onClick={() => toggle("saved")}>
            Збережені
          </button>
        </div>
        <div>
          <div className="vo-tabs" role="tablist" aria-label="Тип запису">
            {KINDS.map((entry) => (
              <button
                key={entry.id}
                type="button"
                role="tab"
                className="vo-tab"
                aria-selected={entry.id === selected.id}
                tabIndex={entry.id === selected.id ? 0 : -1}
                onClick={() => setKind(entry.id)}
              >
                {entry.plural}
                <span className="vo-tab-count">{visible.filter((item) => item.category === entry.id).length}</span>
              </button>
            ))}
          </div>
          <div className="vo-tabpanel app-library-panel" role="tabpanel" tabIndex={0}>
            {here.length > 0 ? (
              <Rows label={selected.plural}>
                {here.map((item) => (
                  <ItemRow key={item.id} item={item} selected />
                ))}
              </Rows>
            ) : (
              <EmptyState
                title="Ще нічого не створено"
                text="Опишіть запис у редакторі: його картку можна буде опублікувати й передати за посиланням."
                action={
                  <Link className="vo-btn vo-btn-primary" to={`/new?kind=${creating.id}`}>
                    {creating.create}
                  </Link>
                }
              />
            )}
          </div>
        </div>
      </div>
    );
  }

  return (
    <main className="vo-page">
      <div className="vo-page-head">
        <h1 className="vo-h1">Моє homebrew</h1>
        <p className="vo-lead">Те, що ви створили, і те, що зберегли з посилань інших авторів.</p>
        <div className="vo-actions">
          <Link className="vo-btn vo-btn-primary" to="/new">
            Створити запис
          </Link>
          <a className="vo-link app-dnd-link" href="https://dnd.voronin.app">
            <img src={dndMark} width={20} height={20} alt="" />
            Відкрити в листі
          </a>
        </div>
      </div>
      {body}
    </main>
  );
}
