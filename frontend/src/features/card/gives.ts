// What an entry gives a character, for the card page: the same rows and words as the editor's preview
// (`editor/effects/effectsPreview.ts`), read from the published record (`data.effects`, `data.homebrew.features[].effects`,
// `data.item_base`, `data.magic_bonus`).

import type { ReferenceKeys } from "../../api/client";
import { effectsPreview, chargesWord, sourceLabel, type PreviewLabels } from "../effects/effectsPreview";
import { diceText, effectsOf, type Effects, isObject, RECHARGE_OPTIONS } from "../effects/model";

export interface GiveGroup {
  /** The feature's name and level for a class, a subclass or a species; none for the record's own block. */
  title: string | null;
  rows: string[];
}

export interface Gives {
  /** «Латна броня +1» */
  base: string | null;
  /** «7 зарядів · відновлюються на світанку: 1к6+1» */
  charges: string | null;
  groups: GiveGroup[];
  coverage: "full" | "partial";
}

const KIND_WORDS: Record<string, string> = { armor: "Обладунок", shield: "Щит", weapon: "Зброя", ammunition: "Боєприпаси" };
const FEATURE_CATEGORIES = new Set(["class", "subclass", "species"]);

const int = (value: unknown): number | null => (typeof value === "number" && Number.isInteger(value) ? value : null);

/** «Латна броня +1»: the book item the item is made from and its magic bonus. */
export function itemBaseText(data: Record<string, unknown>, keys: ReferenceKeys | null): string | null {
  const base = isObject(data.item_base) ? data.item_base : null;
  const kind = base && typeof base.kind === "string" && base.kind !== "other" ? base.kind : null;
  if (!kind || !(kind in KIND_WORDS)) return null;
  const key = typeof base?.key === "string" ? base.key : null;
  const list = keys?.item_base[kind as keyof ReferenceKeys["item_base"]];
  const name = (key ? list?.find((item) => item.key === key)?.label : null) ?? KIND_WORDS[kind];
  const bonus = int(data.magic_bonus);
  return bonus !== null && bonus > 0 ? `${name} +${bonus}` : name;
}

/** «7 зарядів · відновлюються на світанку: 1к6+1». */
export function chargesLine(charges: unknown): string | null {
  if (!isObject(charges)) return null;
  const max = int(charges.max);
  if (max === null) return null;
  const recharge = isObject(charges.recharge) ? charges.recharge : {};
  if (recharge.on === "never") return `${chargesWord(max)} · витратні, не відновлюються`;
  const on = RECHARGE_OPTIONS.find((option) => option.value === recharge.on)?.label;
  if (!on) return chargesWord(max);
  const amount = recharge.amount;
  const howMany =
    amount === "all" ? "усі" : typeof amount === "number" ? String(amount) : typeof amount === "string" ? diceText(amount) : null;
  return `${chargesWord(max)} · відновлюються ${on}${howMany ? `: ${howMany}` : ""}`;
}

function featureGroups(data: Record<string, unknown>, source: string, labels: PreviewLabels): { groups: GiveGroup[]; blocks: Effects[] } {
  const homebrew = isObject(data.homebrew) ? data.homebrew : {};
  const features = Array.isArray(homebrew.features) ? homebrew.features : [];
  const groups: GiveGroup[] = [];
  const blocks: Effects[] = [];
  for (const feature of features) {
    if (!isObject(feature)) continue;
    const block = effectsOf(feature.effects);
    if (!block) continue;
    const rows = effectsPreview(block, source, labels);
    if (rows.length === 0) continue;
    const name = typeof feature.name === "string" && feature.name.trim() ? feature.name.trim() : "Уміння";
    const level = int(feature.level);
    groups.push({ title: level !== null ? `${name} · ${level}-й рівень` : name, rows });
    blocks.push(block);
  }
  return { groups, blocks };
}

/** A class, subclass or species with a feature whose text is not blank and that has no block: that text stays text,
 * so the entry is «частково» (owner's ruling; the catalog's `effect_facets` says the same). */
function textLeft(data: Record<string, unknown>): boolean {
  const homebrew = isObject(data.homebrew) ? data.homebrew : {};
  const features = Array.isArray(homebrew.features) ? homebrew.features : [];
  return features.some(
    (feature) => isObject(feature) && !isObject(feature.effects) && typeof feature.text === "string" && feature.text.trim() !== "",
  );
}

/** What the record gives on the sheet, or `null` for an entry with nothing the sheet applies. */
export function givesOf(
  compendium: Record<string, unknown>,
  keys: ReferenceKeys | null,
  spellName?: (ref: unknown) => string,
): Gives | null {
  const category = typeof compendium.category === "string" ? compendium.category : "";
  const data = isObject(compendium.data) ? compendium.data : {};
  const source = sourceLabel(category as Parameters<typeof sourceLabel>[0], compendium.name_uk);
  const labels: PreviewLabels = { keys, spellName };

  let groups: GiveGroup[] = [];
  let blocks: Effects[] = [];
  let charges: string | null = null;
  let base: string | null = null;
  if (FEATURE_CATEGORIES.has(category)) {
    ({ groups, blocks } = featureGroups(data, source, labels));
  } else {
    const block = effectsOf(data.effects);
    if (block) {
      charges = chargesLine(block.charges);
      const { charges: _charges, ...withoutCharges } = block;
      const rows = effectsPreview(withoutCharges as Effects, source, labels);
      if (rows.length > 0) groups = [{ title: null, rows }];
      blocks = [block];
    }
    if (category === "item") base = itemBaseText(data, keys);
  }
  if (groups.length === 0 && !charges && !base) return null;
  const partial = blocks.some((block) => block.coverage !== "full") || (FEATURE_CATEGORIES.has(category) && textLeft(data));
  return { base, charges, groups, coverage: partial ? "partial" : "full" };
}
