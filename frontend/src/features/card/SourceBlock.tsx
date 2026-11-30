import { Link } from "react-router-dom";

import type { SourceInfo } from "../../api/client";
import { Tag } from "../../brand";
import { systemMarker } from "../systems";

/** Only http(s) addresses become links: the server checks it too, and a stored address is never trusted blindly. */
const WEB_URL = /^https?:\/\/[^\s/?#]+\S*$/;

interface Props {
  source: SourceInfo;
  /** `source`: the card is the open material itself («Джерело»); `based_on`: a copy of one («На основі»). */
  kind: "source" | "based_on";
}

/** The credit open licenses ask for, under the card: the book, publisher, authors, the license (its text on
 * `/licenses`), the original, and that this is a translation. The original is an escaped attribute on a link that
 * opens in a new tab; its address is the Open5e page (no entry id). */
export function SourceBlock({ source, kind }: Props) {
  const marker = systemMarker(source.game_system);
  const book = [source.document_title, source.publisher.trim()].filter(Boolean).join(", ");
  return (
    <section className="app-source" aria-label="Джерело">
      <p className="app-source-line">
        {kind === "source" ? "Джерело" : "На основі"}: {book}
        {source.authors.trim() ? ` · Автори: ${source.authors.trim()}` : ""}
        {" · Ліцензія: "}
        <Link className="vo-link" to={`/licenses#${encodeURIComponent(source.document_key)}`}>
          {source.license}
        </Link>
        {WEB_URL.test(source.url) ? (
          <>
            {" · "}
            <a
              className="vo-link"
              href={source.url}
              target="_blank"
              rel="noopener noreferrer"
              aria-label="Оригінал (нове вікно)"
            >
              Оригінал ↗
            </a>
          </>
        ) : null}
      </p>
      <p className="app-source-line">Переклад українською: homebrew.voronin.app (перекладено й адаптовано)</p>
      {marker ? <Tag tone="warn">{marker}</Tag> : null}
    </section>
  );
}
