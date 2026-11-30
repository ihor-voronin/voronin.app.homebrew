import { Checkbox } from "../../../brand";

export interface BoolFieldProps {
  label: string;
  /** `bool` of the contract: `true` or `false`, never `null`. */
  value: boolean;
  onChange: (value: boolean) => void;
  hint?: string;
  error?: string;
}

export function BoolField({ label, value, onChange, hint, error }: BoolFieldProps) {
  return (
    <div className="vo-field">
      <Checkbox label={label} hint={hint} checked={value} onChange={(event) => onChange(event.target.checked)} />
      {error ? <p className="vo-error">{error}</p> : null}
    </div>
  );
}
