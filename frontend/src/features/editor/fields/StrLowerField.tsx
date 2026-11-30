import { TextField, type TextFieldProps } from "./TextField";

/** `str_lower`: like `str`, in lowercase (the contract refuses capitals: `medium`, `very rare`). */
export function StrLowerField({ onChange, ...props }: TextFieldProps) {
  return <TextField {...props} onChange={(value) => onChange(value === null ? null : value.toLowerCase())} />;
}
