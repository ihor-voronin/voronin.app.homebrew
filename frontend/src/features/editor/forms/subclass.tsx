import { CLASSES } from "../../card/facts";
import { dataOf, type FormProps } from "../draft";
import { sourceLabel } from "../../effects/effectsPreview";
import { featuresOf, FeatureList } from "../FeatureList";
import { BoundedIntField } from "../fields";
import { compendiumId, useOwnPublished } from "../ownEntries";
import { RefField } from "../RefField";
import { RULES } from "../rules";
import { subclassSpellsOf, SubclassSpells } from "../SubclassSpells";
import { dataBinding, NameFields, TextBody } from "./common";

const BOOK_CLASSES = Object.entries(CLASSES).map(([value, label]) => ({ value, label }));

/** A subclass: whose class (a book class by its key, or one of the author's published classes), from what level, its
 * features and the spells it gives (`data.subclass_spells`, left out of the draft when it gives none). */
export function SubclassForm(props: FormProps) {
  const { draft, onChange, errors } = props;
  const data = dataBinding(props);
  const own = useOwnPublished("class");
  const options = [
    ...BOOK_CLASSES,
    ...own.map((entry) => ({ value: compendiumId(entry), label: `${entry.name_uk} (ваш клас)` })),
  ];
  const describe = (value: string) => {
    const mine = own.find((entry) => compendiumId(entry) === value);
    if (mine) return `Ваш клас «${mine.name_uk}».`;
    if (CLASSES[value]) return `Книжковий клас «${CLASSES[value]}».`;
    return value.startsWith("homebrew/class/")
      ? "Цього класу немає серед ваших опублікованих."
      : "Такого класу немає в книзі гравця: перевірте англійську назву.";
  };
  const level = data.int("level");

  return (
    <>
      <NameFields {...props} />
      <TextBody {...props} label="Опис підкласу" hint="Хто вони. Вміння додайте нижче: вони стануть розділами картки." />
      <RefField
        label="Клас"
        required
        hint="Англійська назва класу з книги (fighter) або ваш опублікований клас зі списку."
        options={options}
        describe={describe}
        {...data.text("class")}
      />
      <BoundedIntField label="Рівень" bound="Рівень підкласу" hint="З якого рівня класу." required min={1} max={RULES.levels} {...level} />
      <FeatureList
        value={featuresOf(draft)}
        firstLevel={level.value}
        onChange={(next) => onChange({ ...draft, features: next })}
        errors={props.errors}
        source={sourceLabel("subclass", draft.name_uk)}
        hint="Що підклас дає і на якому рівні класу."
      />
      <SubclassSpells
        value={subclassSpellsOf(dataOf(draft).subclass_spells)}
        firstLevel={level.value}
        errors={errors}
        onChange={(next) => {
          const { subclass_spells: _old, ...rest } = dataOf(draft);
          onChange({ ...draft, data: next === null ? rest : { ...rest, subclass_spells: next } });
        }}
      />
    </>
  );
}
