import type { FieldProblem } from "../../api/client";
import { Button, Notice } from "../../brand";
import type { SaveStatus } from "./useAutosave";

/** What the status line says; «Збережено» only after the server confirmed. */
export const STATUS_TEXT: Record<SaveStatus, string> = {
  idle: "",
  dirty: "Є зміни…",
  saving: "Зберігаємо…",
  saved: "Збережено",
  error: "Не збережено",
  stale: "Не збережено",
};

interface Props {
  status: SaveStatus;
  restorable: boolean;
  /** The server's word on a draft too big to save (`too_large`: «Чернетка займає … КБ, а можна не більше … КБ»). */
  tooLarge?: string | null;
  problems: FieldProblem[];
  /** Whether a field of the form shows this path, so the summary lists only what no field shows. */
  shownPaths: (path: string) => boolean;
  onRestore: () => void;
  onDiscard: () => void;
  onRetry: () => void;
  onReload: () => void;
}

/** The Notices above the form: a draft to restore, a save that failed, another tab, the publish problems. */
export function EditorNotices({ status, restorable, tooLarge, problems, shownPaths, onRestore, onDiscard, onRetry, onReload }: Props) {
  const loose = problems.filter((problem) => !shownPaths(problem.path));
  return (
    <div className="vo-stack app-editor-notices">
      {restorable ? (
        <Notice tone="warn" title="Є незбережені зміни з цього браузера">
          Попередня правка не дійшла до сервера. Відновити її чи лишити те, що є на сервері?
          <span className="vo-actions app-notice-actions">
            <Button variant="secondary" className="vo-btn-sm" type="button" onClick={onRestore}>
              Відновити
            </Button>
            <Button variant="ghost" className="vo-btn-sm" type="button" onClick={onDiscard}>
              Відкинути
            </Button>
          </span>
        </Notice>
      ) : null}
      {status === "stale" ? (
        <Notice tone="error" title="Запис змінено в іншій вкладці">
          Збереження зупинено, щоб не затерти ту правку. Ваш текст лишається тут і в цьому браузері: перезавантажте
          сторінку й відновіть його.
          <span className="vo-actions app-notice-actions">
            <Button variant="secondary" className="vo-btn-sm" type="button" onClick={onReload}>
              Перезавантажити
            </Button>
          </span>
        </Notice>
      ) : null}
      {status === "error" && tooLarge ? (
        <Notice tone="error" title="Чернетка завелика">
          {tooLarge} Сервер її не збереже, доки вона не стане меншою: скоротіть найдовші тексти (текст запису, тексти
          вмінь). Зміни лишилися в цьому браузері.
          <span className="vo-actions app-notice-actions">
            <Button variant="secondary" className="vo-btn-sm" type="button" onClick={onRetry}>
              Зберегти ще раз
            </Button>
          </span>
        </Notice>
      ) : status === "error" ? (
        <Notice tone="warn" title="Не вдалося зберегти">
          Зміни лишилися в цьому браузері. Спробуємо ще раз при наступній правці.
          <span className="vo-actions app-notice-actions">
            <Button variant="secondary" className="vo-btn-sm" type="button" onClick={onRetry}>
              Зберегти ще раз
            </Button>
          </span>
        </Notice>
      ) : null}
      {problems.length > 0 ? (
        <Notice tone="error" title="Запис ще не можна опублікувати">
          Виправте відмічені поля й опублікуйте ще раз.
          {loose.length > 0 ? (
            <ul className="app-problems">
              {loose.map((problem) => (
                <li key={`${problem.path}:${problem.message}`}>{problem.message}</li>
              ))}
            </ul>
          ) : null}
        </Notice>
      ) : null}
    </div>
  );
}
