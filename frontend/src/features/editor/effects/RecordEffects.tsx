import type { ReactNode } from "react";

import type { Category, Draft } from "../../../api/client";
import { dataOf, type FormProps } from "../draft";
import { EffectsBlock } from "./EffectsBlock";
import { sourceLabel } from "../../effects/effectsPreview";
import { ItemBaseField } from "./ItemBaseField";
import { effectsOf, patchEffects, patchGrant } from "../../effects/model";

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

/** The item with «Потрібне налаштування» set. Turned on, the effects apply only while attuned (decision 8): a weaker
 * condition of the block or of a grant is taken out (the block's default is then «налаштовано»). */
export function withAttunement(draft: Draft, on: boolean): Draft {
  const effects = effectsOf(dataOf(draft).effects);
  if (!on || !effects) return withDataKeys(draft, { attunement: on });
  const weaker = (active: unknown) => active !== undefined && active !== "attuned";
  const grants = effects.grants.map((grant) => (weaker(grant.active) ? patchGrant(grant, { active: undefined }) : grant));
  const block = patchEffects(effects, { grants, active: weaker(effects.active) ? undefined : effects.active });
  return withDataKeys(draft, { attunement: on, effects: block });
}

/** `data.effects` of an item, feat, optional feature, background or species (its traits written as text, with no
 * feature of their own): what the entry grants the character. `takenIds` are the ids of the record's other blocks. */
export function RecordEffects({
  draft,
  onChange,
  errors,
  category,
  header,
  takenIds,
}: FormProps & { category: Category; header?: ReactNode; takenIds?: string[] }) {
  const data = dataOf(draft);
  return (
    <EffectsBlock
      value={effectsOf(data.effects)}
      onChange={(next) => onChange(withDataKeys(draft, { effects: next ?? undefined }))}
      path="data.effects"
      errors={errors}
      source={sourceLabel(category, draft.name_uk)}
      item={category === "item" ? { attunement: data.attunement === true } : null}
      takenIds={takenIds}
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
