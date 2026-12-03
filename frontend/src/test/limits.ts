/** The text a field is described by (its error, hint and counter), as a screen reader reads it. */
export function description(field: HTMLElement): string {
  return describedBy(field)
    .map((element) => element.textContent ?? "")
    .join(" ");
}

/** The counter of a limited field (`fields/Limit.tsx`), found through the field's `aria-describedby`. */
export function counterOf(field: HTMLElement): HTMLElement {
  const counter = describedBy(field)
    .map((element) => element.querySelector<HTMLElement>(".app-counter"))
    .find(Boolean);
  if (!counter) throw new Error(`the field «${field.getAttribute("id")}» has no counter`);
  return counter;
}

function describedBy(field: HTMLElement): HTMLElement[] {
  const ids = (field.getAttribute("aria-describedby") ?? "").split(" ").filter(Boolean);
  return ids.map((id) => document.getElementById(id)).filter((element): element is HTMLElement => element !== null);
}
