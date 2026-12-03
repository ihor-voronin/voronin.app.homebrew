import { useQuery, useQueryClient } from "@tanstack/react-query";
import { type KeyboardEvent, useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";

import { ApiError, type Draft, type DraftState, type FieldProblem, getDraft } from "../../api/client";
import { loginUrl, nav } from "../../app/navigation";
import { useTitle } from "../../app/useTitle";
import { Button, EmptyState, Notice, Spinner, Tag } from "../../brand";
import { Card } from "../card/Card";
import { useLanguageLabels } from "../card/useLanguageLabels";
import { kindOf } from "../kinds";
import { dataOf, errorsOf, mechanicsOf } from "./draft";
import { inDraftPaths, shownInFeatures } from "./effects/problems";
import { EditorNotices, STATUS_TEXT } from "./EditorNotices";
import { FORM_ACTION } from "./formAction";
import { FORMS } from "./forms";
import { clearMirror, readMirror, sameDraft } from "./mirror";
import { draftToPreview } from "./preview";
import { PublishDialog } from "./PublishDialog";
import { follow } from "./stale";
import { useAutosave } from "./useAutosave";

/** The phone layout's two tabs (on a wide screen both panes show side by side and the tabs are hidden). */
const PANES = [
  ["edit", "Редагувати"],
  ["preview", "Перегляд"],
] as const;

/** The paths a form's fields show a problem under (the rest go into the summary): a feature's name, text and effects
 * show theirs. */
function shownBy(draft: Draft): (path: string) => boolean {
  return (path) => {
    if (path === "name_uk" || path === "name_en" || path === "text_uk") return true;
    if (shownInFeatures(draft, path)) return true;
    const feature = /^features\.(\d+)\.(name|text_uk)$/.exec(path);
    if (feature) return Array.isArray(draft.features) && Number(feature[1]) < draft.features.length;
    const [root, key] = path.split(".");
    if (root === "data") return key in dataOf(draft);
    if (root === "mechanics") return key in mechanicsOf(draft);
    return false;
  };
}

function Editor({ id, state }: { id: string; state: DraftState }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const kind = kindOf(state.category);
  const Form = FORMS[state.category];
  const languageLabels = useLanguageLabels(state.category);
  const [draft, setDraft] = useState<Draft>(state.draft);
  // The publish's problems as they stand for the draft they were last carried to: every edit carries them on
  // (`follow`), so each stays with its item as items are taken out or put in.
  const [shown, setShown] = useState<{ problems: FieldProblem[]; draft: Draft }>({ problems: [], draft: state.draft });
  const [pane, setPane] = useState<"edit" | "preview">("edit");
  const [publishing, setPublishing] = useState(false);
  // A copy in this browser that the server does not have (a failed save, a closed tab): offered, never applied silently.
  const [restorable, setRestorable] = useState(() => {
    const mirror = readMirror(id);
    if (mirror && sameDraft(mirror.draft, state.draft)) {
      clearMirror(id);
      return null;
    }
    return mirror;
  });
  const autosave = useAutosave(id, state.draft_rev);
  const problems = shown.problems;
  const errors = useMemo(() => errorsOf(problems), [problems]);
  const name = typeof draft.name_uk === "string" ? draft.name_uk.trim() : "";
  useTitle(name ? `Редактор: ${name}` : "Редактор запису");

  /** The draft's next state, the problems carried to it. */
  function change(next: Draft) {
    setDraft(next);
    setShown((was) => (was.problems.length === 0 ? was : { problems: follow(was.problems, was.draft, next), draft: next }));
  }
  function edit(next: Draft) {
    change(next);
    setRestorable(null);
    autosave.edit(next);
  }
  function restore() {
    if (!restorable) return;
    // A whole other draft (it shares no item with this one): the publish's problems were found in this one, and at
    // their indexes they would name other items there. They go; the next publish finds the local copy's own.
    setDraft(restorable.draft);
    setShown({ problems: [], draft: restorable.draft });
    autosave.edit(restorable.draft);
    setRestorable(null);
  }
  function discard() {
    clearMirror(id);
    setRestorable(null);
  }
  /** WAI-ARIA tabs: the arrow keys, Home and End move the selection and the focus (roving tabindex). */
  function onTabKey(event: KeyboardEvent<HTMLDivElement>) {
    const at = PANES.findIndex(([value]) => value === pane);
    const keys: Record<string, number> = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: PANES.length - 1 };
    if (!(event.key in keys)) return;
    event.preventDefault();
    const [next] = PANES[(keys[event.key] + PANES.length) % PANES.length];
    setPane(next);
    document.getElementById(`editor-tab-${next}`)?.focus();
  }

  if (!Form || !kind) {
    return (
      <main className="vo-page">
        <Notice tone="info" title="Такого типу запису немає">
          Відкрийте запис зі своєї бібліотеки.
        </Notice>
        <div className="vo-actions app-after-notice">
          <Link className="vo-btn vo-btn-secondary" to="/library">
            До бібліотеки
          </Link>
        </div>
      </main>
    );
  }

  const preview = draftToPreview(state.category, draft);
  const status = STATUS_TEXT[autosave.status];
  return (
    <main className="vo-page app-editor-page">
      <div className="vo-page-head">
        <div className="vo-cluster">
          <Tag tone="accent">{kind.singular}</Tag>
          <span className="app-save-status" role="status">
            {status}
          </span>
        </div>
        <h1 className="vo-h1">{name || "Новий запис"}</h1>
        <div className="vo-actions">
          <Button variant="primary" type="button" onClick={() => setPublishing(true)}>
            Опублікувати
          </Button>
          {state.latest_version > 0 ? (
            <Link className="vo-btn vo-btn-secondary" to={`/e/${id}`}>
              Відкрити картку
            </Link>
          ) : null}
        </div>
      </div>
      <EditorNotices
        status={autosave.status}
        restorable={restorable !== null}
        tooLarge={autosave.failure?.code === "too_large" ? autosave.failure.detail || autosave.failure.title : null}
        problems={problems}
        shownPaths={shownBy(draft)}
        onRestore={restore}
        onDiscard={discard}
        onRetry={() => void autosave.flush()}
        onReload={() => nav.reload()}
      />
      <div className="vo-tabs app-editor-tabs" role="tablist" aria-label="Редактор" onKeyDown={onTabKey}>
        {PANES.map(([value, label]) => (
          <button
            key={value}
            id={`editor-tab-${value}`}
            type="button"
            role="tab"
            className="vo-tab"
            aria-selected={pane === value}
            aria-controls="editor-panes"
            tabIndex={pane === value ? 0 : -1}
            onClick={() => setPane(value)}
          >
            {label}
          </button>
        ))}
      </div>
      <div id="editor-panes" className="app-editor" data-pane={pane}>
        <form
          id="entry-editor"
          name="entry-editor"
          action={FORM_ACTION}
          className="vo-form app-editor-form"
          onSubmit={(event) => event.preventDefault()}
          noValidate
        >
          <Form draft={draft} onChange={edit} errors={errors} />
        </form>
        <aside className="app-editor-preview" aria-label="Перегляд картки">
          <Card
            compendium={preview.compendium}
            mechanics={preview.mechanics}
            languageLabels={languageLabels}
            author={null}
            version={null}
          />
        </aside>
      </div>
      <PublishDialog
        open={publishing}
        id={id}
        kind={state.category}
        name={name}
        initial={{ visibility: state.visibility, showAuthor: state.show_author }}
        latestVersion={state.latest_version}
        prepare={autosave.flush}
        onClose={() => setPublishing(false)}
        onPublished={(n, stay) => {
          clearMirror(id);
          // The card must not show the previous version from the cache: drop it (refetched on the card page);
          // the lists' states («Опубліковано», «Є зміни») are stale too.
          void queryClient.resetQueries({ queryKey: ["entry", id], exact: true });
          void queryClient.invalidateQueries({ queryKey: ["mine"] });
          void queryClient.invalidateQueries({ queryKey: ["library"] });
          if (stay) {
            // Published, but not made public: the editor stays (to fix what the dialog names) with the new version.
            queryClient.setQueryData<DraftState>(["draft", id], (old) => (old ? { ...old, latest_version: n } : old));
            return;
          }
          navigate(`/e/${id}`);
        }}
        onProblems={(found) => setShown({ problems: inDraftPaths(found, draft), draft })}
      />
    </main>
  );
}

/** `/e/:id/edit`: the author's draft in a form with the card beside it. */
export function EditorPage() {
  const { id = "" } = useParams();
  const { pathname, search } = useLocation();
  const draft = useQuery({
    queryKey: ["draft", id],
    queryFn: () => getDraft(id),
    retry: false,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });

  if (draft.isPending) {
    return (
      <main className="vo-page">
        <Spinner label="Завантажуємо чернетку" />
      </main>
    );
  }
  if (draft.isError) {
    const error = draft.error;
    if (error instanceof ApiError && error.status === 401) {
      return (
        <main className="vo-page">
          <EmptyState
            title="Увійдіть, щоб редагувати"
            text="Чернетки бачить лише їхній автор."
            action={
              <a className="vo-btn vo-btn-primary" href={loginUrl(pathname + search)}>
                Увійти
              </a>
            }
          />
        </main>
      );
    }
    const title = error instanceof ApiError ? error.title : "Не вдалося завантажити чернетку";
    const detail = error instanceof ApiError && error.detail ? error.detail : "Спробуйте оновити сторінку за хвилину.";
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
  return <Editor key={id} id={id} state={draft.data} />;
}
