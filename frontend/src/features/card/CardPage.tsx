import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";

import { track } from "../../analytics";
import { ApiError, forkEntry, getEntry, getLibrary, getVersion, saveToLibrary, unsave } from "../../api/client";
import { loginUrl, nav } from "../../app/navigation";
import { useTitle } from "../../app/useTitle";
import { Button, Notice, Spinner, Tag } from "../../brand";
import { useMe } from "../../session";
import { visibilityLabel } from "../editor/SharingChoice";
import { kindOf } from "../kinds";
import { Card } from "./Card";
import { downloadCard } from "./downloadCard";
import { Gives } from "./GivesSection";
import { SharingSettings } from "./SharingSettings";
import { SourceBlock } from "./SourceBlock";
import { useLanguageLabels } from "./useLanguageLabels";

/** Where a spell or an item is added to a character: dnd's wizard takes `hb=<id>@<n>`. */
const ADD_URL = "https://dnd.voronin.app/add";
const ADDABLE = new Set(["spell", "item"]);

function Failure({ error }: { error: unknown }) {
  const known = error instanceof ApiError && (error.status === 404 || error.status === 410);
  const title = error instanceof ApiError ? error.title : "Не вдалося завантажити запис";
  const detail =
    error instanceof ApiError && error.detail
      ? error.detail
      : known
        ? "Такого запису немає або він недоступний. Перевірте посилання."
        : "Спробуйте оновити сторінку за хвилину.";
  return (
    <main className="vo-page">
      <Notice tone="error" title={title}>
        {detail}
      </Notice>
      <div className="vo-actions app-after-notice">
        <Link className="vo-btn vo-btn-secondary" to="/library">
          До бібліотеки
        </Link>
      </div>
    </main>
  );
}

/** The latest published version of an entry: the card, who made it, and what can be done with it. */
export function CardPage() {
  const { id = "" } = useParams();
  const { pathname, search } = useLocation();
  const me = useMe();
  const client = useQueryClient();
  const entry = useQuery({ queryKey: ["entry", id], queryFn: () => getEntry(id), retry: false });
  const latest = entry.data?.latest_version ?? 0;
  const version = useQuery({
    queryKey: ["version", id, latest],
    queryFn: () => getVersion(id, latest),
    enabled: latest > 0,
    retry: false,
  });
  const library = useQuery({ queryKey: ["library"], queryFn: getLibrary, enabled: Boolean(me.data), retry: false });
  const saved = library.data?.some((item) => item.id === id) ?? false;
  const toggle = useMutation({
    mutationFn: () => (saved ? unsave(id) : saveToLibrary(id)),
    onSuccess: () => {
      if (!saved) track("library_add");
      void client.invalidateQueries({ queryKey: ["library"] });
    },
  });

  const navigate = useNavigate();
  const fork = useMutation({
    mutationFn: () => forkEntry(id),
    onSuccess: (copy) => {
      void client.invalidateQueries({ queryKey: ["mine"] });
      navigate(`/e/${encodeURIComponent(copy.id)}/edit`);
    },
  });

  const [pngFailed, setPngFailed] = useState(false);
  const [pngBusy, setPngBusy] = useState(false);

  const name = String(version.data?.compendium.name_uk ?? "");
  const kind = kindOf(entry.data?.category ?? "");
  const languageLabels = useLanguageLabels(entry.data?.category ?? "");
  useTitle(name && kind ? `${name} — homebrew ${kind.singular.toLowerCase()} для D&D 5e` : "Картка запису");

  if (entry.isError) return <Failure error={entry.error} />;
  if (version.isError) return <Failure error={version.error} />;
  if (entry.isPending || (latest > 0 && version.isPending)) {
    return (
      <main className="vo-page">
        <Spinner label="Завантажуємо картку" />
      </main>
    );
  }

  // `show_author` is in the answer only for the author, so it also says whose entry this is.
  const own = entry.data.show_author !== undefined;

  if (latest === 0 || !version.data) {
    return (
      <main className="vo-page">
        <Notice tone="info" title="Запис ще не опубліковано">
          Картка з&apos;явиться, коли ви опублікуєте запис у редакторі.
        </Notice>
        {own ? (
          <div className="vo-actions app-after-notice">
            <Link className="vo-btn vo-btn-primary" to={`/e/${encodeURIComponent(entry.data.id)}/edit`}>
              Редагувати
            </Link>
          </div>
        ) : null}
      </main>
    );
  }

  const info = entry.data;
  const credit = info.source ?? info.based_on ?? null;
  // The links are built from the server's id (P11.1): the address may carry anything the reader typed.
  const entryId = encodeURIComponent(info.id);
  return (
    <main className="vo-page app-card-page">
      <p>
        <Link className="vo-link" to="/library">
          Моє homebrew
        </Link>
      </p>
      <Card
        compendium={version.data.compendium}
        mechanics={version.data.mechanics}
        languageLabels={languageLabels}
        author={info.author?.name ?? null}
        version={latest}
        headingLevel={1}
      />
      <div className="app-card-meta vo-cluster">
        {kind ? <Tag tone="accent">{kind.singular}</Tag> : null}
        <span className="app-muted">Версія {latest}</span>
        {info.author ? <span className="app-muted">Автор: {info.author.name}</span> : null}
        {info.visibility === "public" ? <Tag tone="ok">{visibilityLabel("public")}</Tag> : null}
        {info.visibility === "private" ? <Tag tone="quiet">Приватний</Tag> : null}
      </div>
      <Gives compendium={version.data.compendium} />
      {credit ? <SourceBlock source={credit} kind={info.source ? "source" : "based_on"} /> : null}
      {pngFailed ? (
        <Notice tone="error" title="Не вдалося завантажити PNG">
          Спробуйте ще раз за хвилину.
        </Notice>
      ) : null}
      {fork.isError ? (
        // The server says why (a 429 for the entry limit names the limit), as `Failure` shows a load error.
        <Notice
          tone="error"
          title={fork.error instanceof ApiError ? fork.error.title : "Не вдалося створити копію"}
        >
          {fork.error instanceof ApiError && fork.error.detail ? fork.error.detail : "Спробуйте ще раз за хвилину."}
        </Notice>
      ) : null}
      {toggle.isError ? (
        <Notice tone="error" title="Не вдалося зберегти">
          Спробуйте ще раз за хвилину.
        </Notice>
      ) : null}
      <div className="vo-actions app-card-actions">
        {own ? (
          <Link className="vo-btn vo-btn-primary" to={`/e/${entryId}/edit`}>
            Редагувати
          </Link>
        ) : (
          // A button even for a guest: an <a href> with the entry's address in `return_to` is what GA4 would record.
          <Button
            variant="primary"
            onClick={() => (me.data ? toggle.mutate() : nav.goto(loginUrl(pathname + search)))}
            disabled={me.isPending}
            aria-busy={toggle.isPending || undefined}
          >
            {saved ? "Прибрати зі збереженого" : "Зберегти в бібліотеку"}
          </Button>
        )}
        {info.source && !own ? (
          // A button for the same reason as «Зберегти»: no <a href> with the entry's address (and no tracked link).
          <Button
            variant="secondary"
            onClick={() => (me.data ? fork.mutate() : nav.goto(loginUrl(pathname + search)))}
            disabled={me.isPending || fork.isPending}
            aria-busy={fork.isPending || undefined}
          >
            Створити копію
          </Button>
        ) : null}
        {ADDABLE.has(info.category) ? (
          // A button, not an <a href>: GA4 records clicks on links to other sites with their address, which has the id.
          <Button variant="secondary" onClick={() => window.location.assign(`${ADD_URL}?hb=${entryId}@${latest}`)}>
            Додати до персонажа
          </Button>
        ) : null}
        <Button
          variant="secondary"
          aria-busy={pngBusy || undefined}
          disabled={pngBusy}
          onClick={() => {
            setPngFailed(false);
            setPngBusy(true);
            downloadCard(info.id, latest)
              .catch(() => setPngFailed(true))
              .finally(() => setPngBusy(false));
          }}
        >
          PNG
        </Button>
      </div>
      {own ? <SharingSettings id={info.id} visibility={info.visibility} showAuthor={info.show_author ?? true} /> : null}
    </main>
  );
}
