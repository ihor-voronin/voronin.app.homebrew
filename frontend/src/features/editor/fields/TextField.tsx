import { Field } from "../../../brand";
import { limited } from "./Limit";
import { requiredProps } from "./required";

export interface TextFieldProps {
  label: string;
  /** `str` of the contract: a string, or `null` for «не вказано» (an empty field is saved as `null`). */
  value: string | null;
  onChange: (value: string | null) => void;
  error?: string;
  hint?: string;
  note?: string;
  multiline?: boolean;
  /** A fixed list: the field is a select; the values are what is saved. */
  options?: { value: string; label: string }[];
  placeholder?: string;
  /** How long the value may be to publish (`limits.ts`, or an effect's limit in the contract): a counter under the
   * field. Nothing is cut and there is no `maxlength`: past it the field is invalid and the publish refuses it. */
  limit?: number;
  /** How the server counts the value against `limit`: code points (`lengthOf`) unless it says otherwise (an own
   * language's text is counted without the spaces at its ends: `trimmedLength`). */
  count?: (text: string) => number;
  /** Must be filled before publishing: marked with an asterisk and `aria-required`. */
  required?: boolean;
}

/** `str`: one line or several, or a select of fixed values. Blank is `null`, as the contract says. A text field with a
 * `limit` shows how full it is (`Counter`); a select has no counter. */
export function TextField({ label, value, onChange, options, multiline, required, hint, error, limit, count, ...rest }: TextFieldProps) {
  const shown = value ?? "";
  const set = (next: string) => onChange(next.trim() === "" ? null : next);
  if (options) {
    const known = options.some((option) => option.value === shown);
    const list = [
      { value: "", label: "Не обрано" },
      ...(shown && !known ? [{ value: shown, label: shown }] : []),
      ...options,
    ];
    return (
      <Field
        as="select"
        label={label}
        options={list}
        value={shown}
        onChange={(event) => set(event.target.value)}
        hint={hint}
        error={error}
        {...requiredProps(required)}
        {...rest}
      />
    );
  }
  return (
    <Field
      as={multiline ? "textarea" : "input"}
      label={label}
      value={shown}
      rows={multiline ? 4 : undefined}
      onChange={(event) => set(event.target.value)}
      {...limited(shown, limit, hint, error, count)}
      {...requiredProps(required)}
      {...rest}
    />
  );
}
