import { type ReactNode, useId } from "react";

import { Button } from "../../../brand";
import type { Errors } from "../draft";
import { BoundedIntField, TextField } from "../fields";
import { trimmedLength } from "../limits";

type Row = Record<string, unknown>;

/** dnd's bounds of an own language (`compendium-format.json` → `homebrew.languages`, dnd 528a87b): a name or a hint
 * of at most 60 characters without the spaces at its ends (counted so: `trimmedLength`), a pick of 1 to 10 languages. */
export const MAX_LANGUAGE_TEXT = 60;
const MAX_PICKS = 10;

const isRow = (value: unknown): value is Row => typeof value === "object" && value !== null && !Array.isArray(value);
const textOf = (value: unknown): string | null => (typeof value === "string" ? value : null);

export interface LanguageRowsProps {
  value: unknown[];
  /** The new list; `undefined` once the last row is taken out (the field leaves the draft). */
  onChange: (value: unknown[] | undefined) => void;
  /** The form's problems by the server's paths; the list shows the ones under `path`, a row's named «Рядок N». */
  errors?: Errors;
  /** Where the list is in the draft (`mechanics.languages_custom`; `<path>.<i>…` is row i); `null`: the rows only. */
  path?: string | null;
  /** Where each row is, when the rows are not `<path>.<i>` (an effect's own languages among dnd's keys). */
  rowPaths?: string[];
  /** Why no row can be added (a limit reached): the add button is off and this is said in place of the hint. */
  full?: string;
}

const under = (key: string, path: string) => key === path || key.startsWith(`${path}.`);

/** The problems under `path` (or only the rows' when `path` is `null`), one line: a problem under a row (`rowPaths[i]`)
 * is named «Рядок i+1: …», as the starting equipment does. */
export function rowMessages(errors: Errors, path: string | null, rowPaths: string[]): string | undefined {
  const found = Object.keys(errors).flatMap((key) => {
    const row = rowPaths.findIndex((rowPath) => under(key, rowPath));
    if (row >= 0) return [`Рядок ${row + 1}: ${errors[key]}`];
    return path !== null && under(key, path) ? [errors[key]] : [];
  });
  return found.length > 0 ? found.join(" ") : undefined;
}

/** The problems but the ones under the given paths (shown elsewhere: an own language's under its row). */
export function errorsOutside(errors: Errors, paths: string[]): Errors {
  return Object.fromEntries(Object.entries(errors).filter(([key]) => !paths.some((path) => under(key, path))));
}

/** A list of rows in a fieldset: each row a group of its own, «Прибрати» on each, «Додати …» under them, the server's
 * problem (or the hint) at the end. */
function Rows({
  legend,
  hint,
  value,
  onChange,
  errors = {},
  path = null,
  rowPaths,
  full,
  rowLegend,
  removeLabel,
  addLabel,
  blank,
  renderRow,
}: LanguageRowsProps & {
  legend: string;
  hint: string;
  rowLegend: string;
  removeLabel: string;
  addLabel: string;
  blank: Row;
  renderRow: (row: Row, change: (patch: Row) => void) => ReactNode;
}) {
  const id = useId();
  const rows = value.map((row) => (isRow(row) ? row : {}));
  const save = (next: Row[]) => onChange(next.length > 0 ? next : undefined);
  const error = rowMessages(errors, path, rowPaths ?? (path === null ? [] : rows.map((_, index) => `${path}.${index}`)));
  return (
    <fieldset className="vo-fieldset vo-field">
      <legend className="vo-label">{legend}</legend>
      {rows.length > 0 ? (
        <ul className="app-language-rows">
          {rows.map((row, index) => (
            <li key={index}>
              <fieldset className="vo-fieldset app-subform app-language-row">
                <legend className="vo-label">{`${rowLegend} ${index + 1}`}</legend>
                {renderRow(row, (patch) => save(rows.map((other, at) => (at === index ? { ...other, ...patch } : other))))}
                <Button
                  type="button"
                  variant="ghost"
                  className="vo-btn-sm"
                  aria-label={`${removeLabel} ${index + 1}`}
                  onClick={() => save(rows.filter((_, at) => at !== index))}
                >
                  Прибрати
                </Button>
              </fieldset>
            </li>
          ))}
        </ul>
      ) : null}
      <div className="vo-actions">
        <Button
          type="button"
          variant="secondary"
          className="vo-btn-sm"
          disabled={full !== undefined}
          aria-describedby={full !== undefined ? `${id}-full` : undefined}
          onClick={() => save([...rows, { ...blank }])}
        >
          {addLabel}
        </Button>
      </div>
      {error ? (
        <p className="vo-error" id={`${id}-err`}>
          {error}
        </p>
      ) : null}
      {full !== undefined ? (
        <p className="vo-hint" id={`${id}-full`}>
          {full}
        </p>
      ) : error ? null : (
        <p className="vo-hint">{hint}</p>
      )}
    </fieldset>
  );
}

/** The two names of an own language (`{name_uk, name_en}`): the Ukrainian is what the sheet shows. */
export function LanguageNames({ row, onChange }: { row: Row; onChange: (patch: Row) => void }) {
  return (
    <>
      <TextField
        label="Назва українською"
        hint="Як її покаже лист: машинна мова."
        limit={MAX_LANGUAGE_TEXT}
        count={trimmedLength}
        value={textOf(row.name_uk)}
        onChange={(next) => onChange({ name_uk: next ?? "" })}
      />
      <TextField
        label="Назва англійською"
        hint="Як у книзі: Machine Speech."
        limit={MAX_LANGUAGE_TEXT}
        count={trimmedLength}
        value={textOf(row.name_en)}
        onChange={(next) => onChange({ name_en: next ?? "" })}
      />
    </>
  );
}

/** «Свої мови» (`languages_custom`): languages dnd does not have that the record gives as they are. */
export function OwnLanguages(props: LanguageRowsProps & { hint?: string }) {
  return (
    <Rows
      {...props}
      legend="Свої мови"
      hint={props.hint ?? "Мова, якої немає серед мов dnd: лист покаже її українську назву."}
      rowLegend="Своя мова"
      removeLabel="Прибрати свою мову"
      addLabel="Додати свою мову"
      blank={{ name_uk: "", name_en: "" }}
      renderRow={(row, change) => <LanguageNames row={row} onChange={change} />}
    />
  );
}

/** «Мови на вибір із підказкою» (`languages_custom_any`): how many more languages the player picks or writes, with the
 * book's hint shown above the field. An English hint (`text_en`, from an import) is kept as it is. */
export function HintedLanguagePicks(props: LanguageRowsProps) {
  return (
    <Rows
      {...props}
      legend="Мови на вибір із підказкою"
      hint="Скільки ще мов обирає гравець і що про них каже книга: «мертві мови», «рідна мова духа». Гравець обере зі списку або впише свою."
      rowLegend="Мови на вибір"
      removeLabel="Прибрати мови на вибір"
      addLabel="Додати мови на вибір"
      blank={{ count: 1, text_uk: "" }}
      renderRow={(row, change) => (
        <>
          <BoundedIntField
            label="Скільки мов"
            min={1}
            max={MAX_PICKS}
            nullable={false}
            value={typeof row.count === "number" ? row.count : 1}
            onChange={(count) => count !== null && change({ count })}
          />
          <TextField
            label="Підказка"
            hint="Лист покаже її над полем вибору."
            limit={MAX_LANGUAGE_TEXT}
            count={trimmedLength}
            value={textOf(row.text_uk)}
            onChange={(next) => change({ text_uk: next ?? "" })}
          />
        </>
      )}
    />
  );
}
