import type { Visibility } from "../../api/client";
import { Radio } from "../../brand";

/** The three levels, in the order they are offered; «Публічний» is the catalog's. */
export const VISIBILITIES: readonly { value: Visibility; label: string; hint: string }[] = [
  {
    value: "public",
    label: "Публічний (у каталозі)",
    hint: "Запис у каталозі: його знайде й відкриє кожен, а картку можуть показувати пошукові системи.",
  },
  { value: "link", label: "За посиланням", hint: "Картку відкриє й збереже кожен, у кого є посилання." },
  { value: "private", label: "Приватний", hint: "Бачите лише ви; інші не зможуть його зберегти." },
];

export function visibilityLabel(visibility: Visibility): string {
  return VISIBILITIES.find((entry) => entry.value === visibility)?.label ?? visibility;
}

/** «Хто бачить»: three radios, shared by the publish dialog and the card page's settings. */
export function SharingChoice({ value, onChange }: { value: Visibility; onChange: (value: Visibility) => void }) {
  return (
    <fieldset className="vo-fieldset">
      <legend className="vo-label">Хто бачить</legend>
      {VISIBILITIES.map((entry) => (
        <Radio
          key={entry.value}
          name="visibility"
          label={entry.label}
          hint={entry.hint}
          checked={value === entry.value}
          onChange={() => onChange(entry.value)}
        />
      ))}
    </fieldset>
  );
}
