import { Field } from "../../../brand";
import { dataOf, errorAt, type FormProps, mechanicsOf, withData, withMechanics, withTop } from "../draft";
import { BoolField, IntField, limited, LowerField, requiredProps, StrLowerField, TextField } from "../fields";
import { dataLimit, MAX_NAME, MAX_TEXT } from "../limits";

export { BoolField, IntField, LowerField, StrLowerField, TextField };

const str = (value: unknown): string => (typeof value === "string" ? value : "");

/** «Мови» of a species or background: dnd's keys only (the contract refuses any other); the rest are own languages. */
export const LANGUAGES_HINT =
  "Лише мови dnd англійською: common, elvish, deep speech, thieves' cant. Кілька через кому. Мову, якої в dnd немає, додайте у «Свої мови».";

/** The name in Ukrainian and, if the author wants, in English (the sheet searches by it). */
export function NameFields({ draft, onChange, errors }: FormProps) {
  return (
    <>
      <Field
        label="Назва українською"
        {...requiredProps(true)}
        value={str(draft.name_uk)}
        {...limited(str(draft.name_uk), MAX_NAME, undefined, errorAt(errors, "name_uk"))}
        onChange={(event) => onChange(withTop(draft, "name_uk", event.target.value))}
      />
      <TextField
        label="Назва англійською"
        note="необов'язково"
        hint="Якщо порожньо, на картці й у листі буде українська назва."
        value={typeof draft.name_en === "string" ? draft.name_en : null}
        limit={MAX_NAME}
        error={errorAt(errors, "name_en")}
        onChange={(value) => onChange(withTop(draft, "name_en", value))}
      />
    </>
  );
}

/** The text of the entry: what the card prints under the facts. */
export function TextBody({ draft, onChange, errors, label = "Текст", hint }: FormProps & { label?: string; hint?: string }) {
  return (
    <Field
      as="textarea"
      rows={8}
      label={label}
      value={str(draft.text_uk)}
      {...limited(str(draft.text_uk), MAX_TEXT, hint, errorAt(errors, "text_uk"))}
      onChange={(event) => onChange(withTop(draft, "text_uk", event.target.value))}
    />
  );
}

/** Bindings of the `data` of a draft to the fields: `useData(props).text("range")` and so on. A text has its limit
 * (`dataLimit`: a long text's or a one-line value's), shown by a text field and ignored by a select. */
export function dataBinding({ draft, onChange, errors }: FormProps) {
  const data = dataOf(draft);
  const set = (key: string) => (value: unknown) => onChange(withData(draft, key, value));
  const err = (key: string) => errorAt(errors, `data.${key}`);
  return {
    text: (key: string) => ({
      value: typeof data[key] === "string" ? (data[key] as string) : null,
      onChange: set(key),
      error: err(key),
      limit: dataLimit(key),
    }),
    int: (key: string) => ({
      value: typeof data[key] === "number" ? (data[key] as number) : null,
      onChange: set(key),
      error: err(key),
    }),
    bool: (key: string) => ({ value: data[key] === true, onChange: set(key), error: err(key) }),
    list: (key: string) => ({
      value: Array.isArray(data[key]) ? (data[key] as string[]) : null,
      onChange: set(key),
      error: err(key),
    }),
  };
}

/** The same for the `mechanics` of a draft. */
export function mechanicsBinding({ draft, onChange, errors }: FormProps) {
  const mechanics = mechanicsOf(draft);
  const set = (key: string) => (value: unknown) => onChange(withMechanics(draft, key, value));
  const err = (key: string) => errorAt(errors, `mechanics.${key}`);
  return {
    int: (key: string) => ({
      value: typeof mechanics[key] === "number" ? (mechanics[key] as number) : null,
      onChange: set(key),
      error: err(key),
    }),
    list: (key: string) => (Array.isArray(mechanics[key]) ? (mechanics[key] as unknown[]) : []),
    /** A `LowerField` over a mechanics list: the sheet wants a list, never `null` (an empty one is `[]`). */
    lower: (key: string) => {
      const words = Array.isArray(mechanics[key]) ? (mechanics[key] as string[]) : [];
      return {
        value: words.length > 0 ? words : null,
        onChange: (value: string[] | null) => set(key)(value ?? []),
        error: err(key),
      };
    },
    /** Several mechanics fields at once. */
    patch: (fields: Record<string, unknown>) => onChange({ ...draft, mechanics: { ...mechanics, ...fields } }),
    set,
    err,
  };
}
