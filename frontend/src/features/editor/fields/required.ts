/** What marks a field the author must fill before publishing (R19): `aria-required` for the reader of the page, the
 * class for the asterisk after the label (`.app-required`, drawn by CSS so the label's own text stays the name). */
export function requiredProps(required: boolean | undefined) {
  return required ? { "aria-required": true as const, className: "app-required" } : {};
}
