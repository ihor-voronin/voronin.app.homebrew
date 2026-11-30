import type { ComponentType } from "react";

import type { Category } from "../../../api/client";
import type { FormProps } from "../draft";
import { BackgroundForm } from "./background";
import { FeatForm } from "./feat";
import { ItemForm } from "./item";
import { OptionalFeatureForm } from "./optionalfeature";
import { SpellForm } from "./spell";

/** The form of each kind the editor can edit now (class, subclass and species come with the next task). */
export const FORMS: Partial<Record<Category, ComponentType<FormProps>>> = {
  spell: SpellForm,
  item: ItemForm,
  feat: FeatForm,
  optionalfeature: OptionalFeatureForm,
  background: BackgroundForm,
};
