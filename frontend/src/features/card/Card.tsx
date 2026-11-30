import "./card.css";

import { facts, subtitle } from "./facts";

export interface CardProps {
  /** The published compendium record (or what the editor builds from a draft: `category`, `name_uk`, `data`, `text_uk`). */
  compendium: Record<string, unknown>;
  mechanics: Record<string, unknown> | null;
  /** The author's name when the entry shows it. */
  author: string | null;
  version: number | null;
  /** The title is the page's `h1` on the card page and an `h2` next to the form. */
  headingLevel?: 1 | 2;
}

const str = (value: unknown): string => (typeof value === "string" ? value : "");

/** The author's text as blocks: a blank line separates paragraphs, `#`-lines are headings (features of a class). */
function blocks(source: string): { heading: boolean; text: string }[] {
  return source
    .split(/\n\s*\n/)
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part) => {
      const heading = /^#{1,6}\s+/.test(part);
      return { heading, text: heading ? part.replace(/^#{1,6}\s+/, "") : part };
    });
}

/**
 * The card's own content: a frame with brass corner marks, the title in Alegreya, the facts as lines, the text.
 * One component for the screen, the editor's preview and (Task 13) the print sheet; the PNG is drawn by the server
 * with the same labels (`facts.ts` mirrors `cards/domain/facts.py`).
 */
export function Card({ compendium, mechanics, author, version, headingLevel = 2 }: CardProps) {
  const category = str(compendium.category);
  const data = (compendium.data && typeof compendium.data === "object" ? compendium.data : {}) as Record<string, unknown>;
  const input = { category, data, mechanics };
  const Title = headingLevel === 1 ? "h1" : "h2";
  const name = str(compendium.name_uk).trim();
  const english = str(compendium.name_en).trim();
  const footer = ["homebrew.voronin.app", author, version ? `v${version}` : null].filter(Boolean).join(" · ");

  return (
    <article className="hb-card" aria-label={name || "Картка"}>
      <span className="hb-card-corner hb-card-corner-tl" aria-hidden="true" />
      <span className="hb-card-corner hb-card-corner-tr" aria-hidden="true" />
      <span className="hb-card-corner hb-card-corner-bl" aria-hidden="true" />
      <span className="hb-card-corner hb-card-corner-br" aria-hidden="true" />
      <header className="hb-card-head">
        <p className="hb-card-kind">{subtitle(input)}</p>
        <Title className={name ? "hb-card-title" : "hb-card-title hb-card-title-empty"}>{name || "Без назви"}</Title>
        {english && english !== name ? <p className="hb-card-sub">{english}</p> : null}
      </header>
      {facts(input).length > 0 ? (
        <dl className="hb-card-facts">
          {facts(input).map((fact) => (
            <div key={fact.label} className="hb-card-fact">
              <dt>{fact.label}</dt>
              <dd>{fact.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      <div className="hb-card-text">
        {blocks(str(compendium.text_uk)).map((block, index) =>
          block.heading ? (
            <h3 key={index} className="hb-card-h3">
              {block.text}
            </h3>
          ) : (
            <p key={index}>{block.text}</p>
          ),
        )}
      </div>
      <footer className="hb-card-foot">{footer}</footer>
    </article>
  );
}
