import type { Category } from "../../api/client";

/**
 * The catalog's kind icons. The brand kit has no icon set yet; its book asks for Lucide-like line icons: a 24 grid
 * drawn at 20 px, stroke 1.75, square ends, `currentColor` (so a pressed chip's colour carries over). Drawn here.
 */
const PATHS: Record<Category, string[]> = {
  // A four-point spark and a small one.
  spell: ["M10 4 11.8 9.2 17 11 11.8 12.8 10 18 8.2 12.8 3 11 8.2 9.2Z", "M18 3v4", "M16 5h4"],
  // A cut gem.
  item: ["M7 4h10l4 5-9 11L3 9Z", "M3 9h18", "M9.5 9 12 20l2.5-11"],
  // A medal on its ribbons.
  feat: ["M12 3a5 5 0 1 1 0 10 5 5 0 0 1 0-10Z", "M8.5 12 7 21l5-2.5 5 2.5-1.5-9"],
  // An add-on: a square with a plus.
  optionalfeature: ["M4 4h16v16H4Z", "M12 8v8", "M8 12h8"],
  // An open book.
  background: ["M12 6C10 4.5 7 4 3 4v14c4 0 7 .5 9 2 2-1.5 5-2 9-2V4c-4 0-7 .5-9 2Z", "M12 6v14"],
  // A shield.
  class: ["M12 3 19 6v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6Z"],
  // Layers: a path within a class.
  subclass: ["M12 3 21 8 12 13 3 8Z", "M3 13.5 12 18.5 21 13.5"],
  // A person.
  species: ["M12 4a4 4 0 1 1 0 8 4 4 0 0 1 0-8Z", "M4 21c0-4.5 3.5-7 8-7s8 2.5 8 7"],
};

export function KindIcon({ kind }: { kind: Category }) {
  return (
    <svg
      className="app-kind-icon"
      width="20"
      height="20"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="square"
      strokeLinejoin="miter"
      aria-hidden="true"
      focusable="false"
    >
      {PATHS[kind].map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}
