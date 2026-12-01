import type { ReactNode } from "react";

import type { Category, Draft } from "../../../api/client";
import { dataOf, type FormProps } from "../draft";
import { EffectsBlock } from "./EffectsBlock";
import { sourceLabel } from "./effectsPreview";
import { ItemBaseField } from "./ItemBaseField";
import { effectsOf } from "./model";

/** The draft with `data`'s keys set, a key given `undefined` taken out (the effects keys are optional: an entry
 * without them is «лише текст», never `null`). */
export function withDataKeys(draft: Draft, patch: Record<string, unknown>): Draft {
  const data: Record<string, unknown> = { ...dataOf(draft) };
  for (const [key, value] of Object.entries(patch)) {
    if (value === undefined) delete data[key];
    else data[key] = value;
  }
  return { ...draft, data };
}

/** `data.effects` of an item, feat, optional feature or background: what the entry grants the character. */
export function RecordEffects({ draft, onChange, errors, category, header }: FormProps & { category: Category; header?: ReactNode }) {
  const data = dataOf(draft);
  return (
    <EffectsBlock
      value={effectsOf(data.effects)}
      onChange={(next) => onChange(withDataKeys(draft, { effects: next ?? undefined }))}
      path="data.effects"
      errors={errors}
      source={sourceLabel(category, draft.name_uk)}
      item={category === "item" ? { attunement: data.attunement === true } : null}
      header={header}
    />
  );
}

/** An item's effects with its base item and magic bonus above them. */
export function ItemEffects(props: FormProps) {
  const { draft, onChange, errors } = props;
  const data = dataOf(draft);
  return (
    <RecordEffects
      {...props}
      category="item"
      header={
        <ItemBaseField
          base={data.item_base}
          magicBonus={data.magic_bonus}
          errors={errors}
          onChange={(base, magicBonus) => onChange(withDataKeys(draft, { item_base: base, magic_bonus: magicBonus }))}
        />
      }
    />
  );
}
