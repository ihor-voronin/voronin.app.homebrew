import type { ComponentType } from "react";

import type { Category } from "../../../api/client";
import type { FormProps } from "../draft";
import { BackgroundForm } from "./background";
import { ClassForm } from "./class";
import { FeatForm } from "./feat";
import { ItemForm } from "./item";
import { OptionalFeatureForm } from "./optionalfeature";
import { SpeciesForm } from "./species";
import { SpellForm } from "./spell";
import { SubclassForm } from "./subclass";

/** The form of each kind. */
export const FORMS: Record<Category, ComponentType<FormProps>> = {
  spell: SpellForm,
  item: ItemForm,
  feat: FeatForm,
  optionalfeature: OptionalFeatureForm,
  background: BackgroundForm,
  class: ClassForm,
  subclass: SubclassForm,
  species: SpeciesForm,
};
