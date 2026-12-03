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
  /** A hard cap the contract sets (an effect's field): typing stops there, counted in characters (code points) as the
   * contract and the counter count them, not as the browser's `maxlength` (UTF-16: an emoji is 2). It gets the
   * counter too. */
  maxLength?: number;
  /** How long the value may be to publish (`limits.ts`): a counter under the field, nothing is cut. */
  limit?: number;
  /** Must be filled before publishing: marked with an asterisk and `aria-required`. */
  required?: boolean;
}

/** `str`: one line or several, or a select of fixed values. Blank is `null`, as the contract says. A text field with a
 * `limit` (or a `maxLength`) shows how full it is (`Counter`); a select has no counter. */
export function TextField({ label, value, onChange, options, multiline, required, hint, error, limit, maxLength, ...rest }: TextFieldProps) {
  const shown = value ?? "";
  const set = (typed: string) => {
    const next = maxLength !== undefined ? Array.from(typed).slice(0, maxLength).join("") : typed;
    onChange(next.trim() === "" ? null : next);
  };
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
      {...limited(shown, limit ?? maxLength, hint, error)}
      {...requiredProps(required)}
      {...rest}
    />
  );
}
