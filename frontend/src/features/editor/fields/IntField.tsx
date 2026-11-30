import { Field } from "../../../brand";
import { requiredProps } from "./required";

export interface IntFieldProps {
  label: string;
  /** `int` of the contract: a whole number, or `null` when it is empty. */
  value: number | null;
  onChange: (value: number | null) => void;
  error?: string;
  hint?: string;
  note?: string;
  min?: number;
  max?: number;
  /** Must be filled before publishing: marked with an asterisk and `aria-required`. */
  required?: boolean;
}

export function IntField({ label, value, onChange, required, ...rest }: IntFieldProps) {
  return (
    <Field
      type="number"
      inputMode="numeric"
      step={1}
      label={label}
      value={value ?? ""}
      onChange={(event) => {
        const raw = event.target.value.trim();
        const number = Number(raw);
        onChange(raw === "" || !Number.isFinite(number) ? null : Math.trunc(number));
      }}
      {...requiredProps(required)}
      {...rest}
    />
  );
}
