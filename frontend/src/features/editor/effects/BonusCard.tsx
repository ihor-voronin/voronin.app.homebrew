import { type CardProps, ChooseToggle, EMPTY_CHOICE, errorOf, KeyList, KeySelect, ScalingField } from "./controls";
import { isObject } from "../../effects/model";
import { optionsOf } from "../../effects/useReferenceKeys";

/** `bonus`: +N (or a value that grows: the proficiency bonus, the level, a modifier) to a number of the sheet, or to
 * one of several the player picks («На вибір гравця», dnd e78fb62: `choose` of bonus targets in place of `target`). */
export function BonusCard(props: CardProps) {
  const { grant, onPatch, keys } = props;
  const options = optionsOf(keys?.bonus_targets);
  const choose = isObject(grant.choose) ? grant.choose : null;
  const from = Array.isArray(choose?.from) ? choose.from.filter((key): key is string => typeof key === "string") : [];
  const count = typeof choose?.count === "number" ? choose.count : 1;
  return (
    <>
      <ChooseToggle
        label="На вибір гравця"
        on={grant.choose !== undefined}
        onToggle={(on) =>
          on
            ? onPatch({ target: undefined, choose: { count: 1, from: typeof grant.target === "string" ? [grant.target] : [] } })
            : onPatch({ choose: undefined, target: from[0] })
        }
      />
      {grant.choose !== undefined ? (
        <KeyList
          label="До чого (гравець обирає одне)"
          options={options}
          value={from}
          required
          error={[from.length === 0 ? EMPTY_CHOICE : undefined, errorOf(props, "choose")].filter(Boolean).join(" ") || undefined}
          onChange={(next) => onPatch({ choose: { count: Math.min(count, Math.max(1, next.length)), from: next } })}
        />
      ) : (
        <KeySelect
          label="До чого"
          options={options}
          value={grant.target}
          required
          error={errorOf(props, "target")}
          onChange={(target) => onPatch({ target })}
        />
      )}
      <ScalingField label="Бонус" min={-10} max={30} value={grant.value} error={errorOf(props, "value")} onChange={(value) => onPatch({ value })} />
    </>
  );
}
