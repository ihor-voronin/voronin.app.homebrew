import { Field } from "../../../brand";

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
  maxLength?: number;
}

/** `str`: one line or several, or a select of fixed values. Blank is `null`, as the contract says. */
export function TextField({ label, value, onChange, options, multiline, ...rest }: TextFieldProps) {
  const shown = value ?? "";
  const set = (next: string) => onChange(next.trim() === "" ? null : next);
  if (options) {
    const known = options.some((option) => option.value === shown);
    const list = [
      { value: "", label: "Не обрано" },
      ...(shown && !known ? [{ value: shown, label: shown }] : []),
      ...options,
    ];
    return <Field as="select" label={label} options={list} value={shown} onChange={(event) => set(event.target.value)} {...rest} />;
  }
  return (
    <Field
      as={multiline ? "textarea" : "input"}
      label={label}
      value={shown}
      rows={multiline ? 4 : undefined}
      onChange={(event) => set(event.target.value)}
      {...rest}
    />
  );
}
