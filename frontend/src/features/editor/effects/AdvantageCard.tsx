import { BoolField, TextField } from "../fields";
import { type CardProps, errorOf, KeySelect } from "./controls";
import { optionsOf } from "../../effects/useReferenceKeys";

/** `advantage` (or, flagged, disadvantage) on rolls of one kind; a conditional one says against what. */
export function AdvantageCard(props: CardProps) {
  const { grant, onPatch, keys } = props;
  return (
    <>
      <KeySelect
        label="На що"
        options={optionsOf(keys?.advantage_targets)}
        value={grant.on}
        required
        error={errorOf(props, "on")}
        onChange={(on) => onPatch({ on })}
      />
      <TextField
        label="Проти чого чи коли"
        note="необов'язково"
        hint="Якщо перевага умовна, напишіть умову: «проти отрути», «у темряві». Лист покаже її приміткою біля кидка."
        maxLength={200}
        value={typeof grant.against === "string" ? grant.against : null}
        error={errorOf(props, "against")}
        onChange={(against) => onPatch({ against: against ?? undefined })}
      />
      <BoolField
        label="Це завада, не перевага"
        value={grant.disadvantage === true}
        error={errorOf(props, "disadvantage")}
        onChange={(on) => onPatch({ disadvantage: on ? true : undefined })}
      />
    </>
  );
}
