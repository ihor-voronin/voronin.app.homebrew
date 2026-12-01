import { type CardProps, errorOf, KeySelect, ScalingField } from "./controls";
import { optionsOf } from "../../effects/useReferenceKeys";

/** `bonus`: +N (or a value that grows: the proficiency bonus, the level, a modifier) to a number of the sheet. */
export function BonusCard(props: CardProps) {
  const { grant, onPatch, keys } = props;
  return (
    <>
      <KeySelect
        label="До чого"
        options={optionsOf(keys?.bonus_targets)}
        value={grant.target}
        required
        error={errorOf(props, "target")}
        onChange={(target) => onPatch({ target })}
      />
      <ScalingField label="Бонус" min={-10} max={30} value={grant.value} error={errorOf(props, "value")} onChange={(value) => onPatch({ value })} />
    </>
  );
}
