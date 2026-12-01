import { ITEM_TYPES, RARITIES } from "../../card/facts";
import type { FormProps } from "../draft";
import { ItemEffects, withAttunement } from "../effects/RecordEffects";
import { BoolField, dataBinding, NameFields, StrLowerField, TextBody, TextField } from "./common";

const TYPE_OPTIONS = Object.entries(ITEM_TYPES).map(([value, label]) => ({ value, label }));
// `none` and `common` are one word on the card; the author picks `common`.
const RARITY_OPTIONS = Object.entries(RARITIES)
  .filter(([value]) => value !== "none")
  .map(([value, label]) => ({ value, label }));

export function ItemForm(props: FormProps) {
  const data = dataBinding(props);
  return (
    <>
      <NameFields {...props} />
      <TextField label="Тип" required options={TYPE_OPTIONS} {...data.text("item_type")} />
      <StrLowerField label="Рідкість" options={RARITY_OPTIONS} {...data.text("rarity")} />
      <div className="vo-cluster app-flags">
        <BoolField label="Магічний" {...data.bool("magical")} />
        <BoolField
          label="Потрібне налаштування"
          {...data.bool("attunement")}
          onChange={(on) => props.onChange(withAttunement(props.draft, on))}
        />
      </div>
      <TextField label="Вага" hint="Наприклад: 0,5 кг." {...data.text("weight")} />
      <TextField label="Вартість" hint="Наприклад: 50 зм." {...data.text("cost")} />
      <TextBody {...props} hint="Що предмет робить і як виглядає." />
      <details className="app-more">
        <summary>Зброя й обладунки</summary>
        <div className="vo-stack">
          <TextField label="Шкода" hint="Наприклад: 1к8 січна." {...data.text("damage")} />
          <TextField label="Властивості" hint="Наприклад: універсальна, фехтувальна." {...data.text("properties")} />
          <TextField label="Клас захисту" {...data.text("armor_class")} />
          <TextField label="Вимога до сили" {...data.text("strength")} />
          <TextField label="Прихованість" {...data.text("stealth")} />
          <TextField label="Базовий предмет" hint="Зі звичайного предмета якого роду він зроблений." {...data.text("base_item")} />
          <TextField label="Група" {...data.text("group")} />
        </div>
      </details>
      <ItemEffects {...props} />
    </>
  );
}
