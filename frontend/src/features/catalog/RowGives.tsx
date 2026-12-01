import type { CatalogGives } from "../../api/catalog";
import { Tag } from "../../brand";
import { itemBaseText } from "../card/gives";
import { chargesChip, chipText, type PreviewLabels } from "../effects/effectsPreview";
import type { Grant } from "../effects/model";

/** The chips of a result: the item's base and bonus, its charges, the first grants in the card's short words, «+N». */
export function giveChips(gives: CatalogGives, labels: PreviewLabels): string[] {
  const chips: string[] = [];
  const base = itemBaseText({ item_base: { kind: gives.base, key: gives.base_key }, magic_bonus: gives.magic_bonus }, labels.keys ?? null);
  if (base) chips.push(base);
  const charges = gives.charges ? chargesChip(gives.charges.max, gives.charges.on) : null;
  if (charges) chips.push(charges);
  for (const grant of gives.grants) chips.push(chipText(grant as Grant, labels));
  if (gives.more > 0) chips.push(`ще ${gives.more}`);
  return chips;
}

/** The badge: «Автоматично на листі» when the sheet applies all of it, «Частково» when some stays text. */
export function CoverageBadge({ gives }: { gives: CatalogGives }) {
  return gives.coverage === "full" ? <Tag tone="ok">Автоматично на листі</Tag> : <Tag tone="quiet">Частково</Tag>;
}

/** Under a result's name: its English name, then the chips (in a row link: spans only). */
export function RowDetail({ nameEn, gives, labels }: { nameEn: string | null; gives: CatalogGives | null | undefined; labels: PreviewLabels }) {
  const chips = gives ? giveChips(gives, labels) : [];
  if (chips.length === 0) return nameEn ? <>{nameEn}</> : null;
  return (
    <>
      {nameEn ? <span className="app-row-en">{nameEn}</span> : null}
      <span className="app-chips" aria-label="Що дає">
        {chips.map((chip, index) => (
          <span key={index} className="vo-tag app-chip">
            {chip}
          </span>
        ))}
      </span>
    </>
  );
}
