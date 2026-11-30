import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { useLocation } from "react-router-dom";

import { getLicenses, type LicenseText } from "../../api/licenses";
import { useTitle } from "../../app/useTitle";
import { EmptyState, Notice, Spinner } from "../../brand";
import { blocks } from "../card/blocks";

type Piece = { kind: "heading"; text: string } | { kind: "list"; items: string[] } | { kind: "text"; text: string };

/** Inline code (`` `vom` ``) shown as plain words: the files use it for keys and file names. */
function plain(text: string): string {
  return text.replace(/`([^`\n]*)`/g, "$1");
}

/** The license's markdown as pieces, through the card's own block splitter: headings, `- ` lists (a line that goes
 * on indented belongs to the item above) and paragraphs. A paragraph's single line breaks are the files' hard wraps
 * (every separate notice is a paragraph of its own), so its lines join into one flowing paragraph. Everything stays
 * a string: React renders it as text, so markup and links in a license are never HTML. */
function pieces(markdown: string, title: string): Piece[] {
  const result: Piece[] = [];
  for (const block of blocks(markdown)) {
    if (block.heading) {
      if (result.length === 0 && block.text === title) continue; // the document's own title is the section's `h2`
      result.push({ kind: "heading", text: plain(block.text) });
      continue;
    }
    const lines = block.text.split("\n");
    if (lines.every((line, index) => line.startsWith("- ") || (index > 0 && /^\s/.test(line)))) {
      const items: string[] = [];
      for (const line of lines) {
        if (line.startsWith("- ")) items.push(line.slice(2).trim());
        else items[items.length - 1] += ` ${line.trim()}`;
      }
      result.push({ kind: "list", items: items.map(plain) });
    } else {
      result.push({ kind: "text", text: plain(lines.map((line) => line.trim()).join(" ")) });
    }
  }
  return result;
}

/** The address's `#<key>` as an element id: a fragment that is not valid percent-encoding is used as it is. */
function fragmentId(hash: string): string {
  try {
    return decodeURIComponent(hash.slice(1));
  } catch {
    return hash.slice(1);
  }
}

function Document({ license }: { license: LicenseText }) {
  const headingId = `license-${license.key}`;
  return (
    <section id={license.key} className="app-licenses-doc" aria-labelledby={headingId}>
      <h2 id={headingId} className="vo-h2">
        {license.title}
      </h2>
      <div className="app-licenses-text">
        {pieces(license.markdown, license.title).map((piece, index) =>
          piece.kind === "heading" ? (
            <h3 key={index} className="vo-h3">
              {piece.text}
            </h3>
          ) : piece.kind === "list" ? (
            <ul key={index}>
              {piece.items.map((item, at) => (
                <li key={at}>{item}</li>
              ))}
            </ul>
          ) : (
            <p key={index}>{piece.text}</p>
          ),
        )}
      </div>
    </section>
  );
}

/** «Ліцензії»: the credit of every open-licensed book on the site (its OGL Section 15 notice or CC-BY attribution),
 * then the full text of the Open Game License 1.0a. A card links the book it comes from: `/licenses#<document key>`. */
export function LicensesPage() {
  useTitle("Ліцензії");
  const { hash } = useLocation();
  const licenses = useQuery({ queryKey: ["licenses"], queryFn: getLicenses, retry: false, staleTime: 60 * 60 * 1000 });

  // The sections arrive after the page: the address's `#<key>` is followed once they are there.
  const loaded = licenses.isSuccess;
  useEffect(() => {
    if (!loaded || !hash) return;
    document.getElementById(fragmentId(hash))?.scrollIntoView();
  }, [loaded, hash]);

  let body;
  if (licenses.isError) {
    body = (
      <Notice tone="error" title="Не вдалося завантажити ліцензії">
        Спробуйте оновити сторінку за хвилину.
      </Notice>
    );
  } else if (!licenses.data) {
    body = <Spinner label="Завантажуємо ліцензії" />;
  } else if (licenses.data.documents.length === 0 && !licenses.data.ogl) {
    body = <EmptyState title="Текстів ліцензій поки немає" text="Вони з'являться разом з першими відкритими матеріалами." />;
  } else {
    body = (
      <>
        {licenses.data.documents.map((license) => (
          <Document key={license.key} license={license} />
        ))}
        {licenses.data.ogl ? <Document license={licenses.data.ogl} /> : null}
      </>
    );
  }

  return (
    <main className="vo-page">
      <div className="vo-page-head">
        <h1 className="vo-h1">Ліцензії</h1>
        <p className="vo-lead">
          Відкриті матеріали на сайті переведено з книг, що виходять за відкритими ліцензіями: нижче повідомлення про
          авторські права кожної книги й повний текст Open Game License 1.0a. Переклад українською: homebrew.voronin.app
          (перекладено й адаптовано).
        </p>
      </div>
      {body}
    </main>
  );
}
