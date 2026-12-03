/**
 * The author's text (`text_uk`) as blocks of a small markdown subset: paragraphs, `#` headings, bullet and numbered
 * lists, pipe tables, block quotes, rules; inside them bold, italic and bold italic. Links and images are their text
 * (Open5e's point at its JSON API), inline code is plain text. The result holds only strings: the card renders them
 * as React text, so markup in a text is never HTML. A marker without its pair stays as typed.
 */

export type Inline = string | { kind: "strong" | "em"; children: Inline[] };

export type Block =
  | { kind: "heading"; content: Inline[] }
  | { kind: "paragraph"; content: Inline[] }
  | { kind: "list"; ordered: boolean; start: number; items: Inline[][] }
  | { kind: "table"; header: Inline[][]; rows: Inline[][][] }
  | { kind: "quote"; blocks: Block[] }
  | { kind: "rule" };

const HEADING = /^\s{0,3}#{1,6}\s+(.*?)(?:\s+#+)?\s*$/;
const RULE = /^\s{0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/;
const QUOTE = /^\s{0,3}>\s?/;
const ITEM = /^\s*(?:[-*+]|(\d{1,9})[.)])\s+(.*)$/;
const SEPARATOR = /^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$/;

function isSeparator(line: string): boolean {
  return line.includes("|") && SEPARATOR.test(line);
}

/** A table row's cells: the outer pipes are optional, `\|` is a pipe inside a cell. */
function cells(row: string): string[] {
  let text = row.trim();
  if (text.startsWith("|")) text = text.slice(1);
  if (text.endsWith("|") && !text.endsWith("\\|")) text = text.slice(0, -1);
  const found: string[] = [];
  let current = "";
  for (let at = 0; at < text.length; at++) {
    if (text[at] === "\\" && text[at + 1] === "|") {
      current += "|";
      at++;
    } else if (text[at] === "|") {
      found.push(current.trim());
      current = "";
    } else {
      current += text[at];
    }
  }
  found.push(current.trim());
  return found;
}

/**
 * Where a header glued to the text before it starts (the ` |` before it), or -1: the first ` |` after which the
 * rest has as many cells as the separator row under it. Some imported texts glue the header to the paragraph.
 */
function gluedHeaderAt(line: string, count: number): number {
  for (const match of line.matchAll(/ \|/g)) {
    const at = match.index;
    if (line.slice(0, at).trim() && cells(line.slice(at + 1)).length === count) return at;
  }
  return -1;
}

/** The lines with every glued table header put on a line of its own. */
function unglued(lines: string[]): string[] {
  const result: string[] = [];
  lines.forEach((line, index) => {
    const next = lines[index + 1];
    if (next !== undefined && isSeparator(next) && !isSeparator(line) && line.includes("|")) {
      const count = cells(next).length;
      const at = cells(line).length === count ? -1 : gluedHeaderAt(line, count);
      if (at >= 0) {
        result.push(line.slice(0, at), line.slice(at + 1));
        return;
      }
    }
    result.push(line);
  });
  return result;
}

function tableStartsAt(lines: string[], index: number): boolean {
  const line = lines[index];
  const next = lines[index + 1];
  return (
    next !== undefined &&
    line.includes("|") &&
    !isSeparator(line) &&
    isSeparator(next) &&
    cells(line).length === cells(next).length
  );
}

/** Whether a line starts a block of its own (and so ends a paragraph or a list item). */
function startsBlock(lines: string[], index: number): boolean {
  const line = lines[index];
  return HEADING.test(line) || RULE.test(line) || QUOTE.test(line) || ITEM.test(line) || tableStartsAt(lines, index);
}

export function parseMarkdown(source: string): Block[] {
  const lines = unglued(source.replace(/\r\n?/g, "\n").split("\n"));
  const result: Block[] = [];
  let paragraph: string[] = [];
  const flush = () => {
    const text = paragraph.join("\n").trim();
    if (text) result.push({ kind: "paragraph", content: parseInline(text) });
    paragraph = [];
  };
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      flush();
      index++;
      continue;
    }
    if (!startsBlock(lines, index)) {
      paragraph.push(line);
      index++;
      continue;
    }
    flush();
    const heading = HEADING.exec(line);
    if (heading) {
      result.push({ kind: "heading", content: parseInline(heading[1]) });
      index++;
    } else if (RULE.test(line)) {
      result.push({ kind: "rule" });
      index++;
    } else if (QUOTE.test(line)) {
      const inner: string[] = [];
      while (index < lines.length && QUOTE.test(lines[index])) inner.push(lines[index++].replace(QUOTE, ""));
      result.push({ kind: "quote", blocks: parseMarkdown(inner.join("\n")) });
    } else if (tableStartsAt(lines, index)) {
      index = readTable(lines, index, result);
    } else {
      index = readList(lines, index, result);
    }
  }
  flush();
  return result;
}

function readTable(lines: string[], start: number, result: Block[]): number {
  const header = cells(lines[start]);
  const rows: Inline[][][] = [];
  let index = start + 2;
  while (index < lines.length && lines[index].trim() && lines[index].includes("|") && !tableStartsAt(lines, index)) {
    const row = cells(lines[index]);
    while (row.length < header.length) row.push("");
    rows.push(row.map(parseInline));
    index++;
  }
  result.push({ kind: "table", header: header.map(parseInline), rows });
  return index;
}

function readList(lines: string[], start: number, result: Block[]): number {
  const first = ITEM.exec(lines[start]);
  const ordered = first?.[1] !== undefined;
  const items: string[] = [];
  let index = start;
  while (index < lines.length) {
    const item = ITEM.exec(lines[index]);
    if (item && !RULE.test(lines[index]) && (item[1] !== undefined) === ordered) {
      items.push(item[2].trim());
      index++;
    } else if (item || !lines[index].trim() || startsBlock(lines, index)) {
      if (lines[index].trim()) break;
      let next = index;
      while (next < lines.length && !lines[next].trim()) next++;
      const after = next < lines.length ? ITEM.exec(lines[next]) : null;
      if (!after || RULE.test(lines[next]) || (after[1] !== undefined) !== ordered) break;
      index = next; // a blank line between the items of one list
    } else if (/^\s/.test(lines[index])) {
      items[items.length - 1] += `\n${lines[index].trim()}`; // an indented line: the item's text goes on
      index++;
    } else {
      break; // not indented: in the imported texts that is a new paragraph after the list
    }
  }
  result.push({
    kind: "list",
    ordered,
    start: ordered ? Number(first?.[1]) : 1,
    items: items.map(parseInline),
  });
  return index;
}

// --- inline ------------------------------------------------------------------------------------

type Delimiter = { marker: "*" | "_"; count: number; length: number; open: boolean; close: boolean };
type Piece = Inline | Delimiter;

const PUNCTUATION = /[\p{P}\p{S}]/u;
const SPACE = /\s/u;
const ESCAPABLE = /[!-/:-@[-`{-~]/;
const LINK = /!?\[([^[\]\n]*)\]\(\s*<?((?:[^()\s<>]|\([^()\s]*\))*)>?(?:\s+(?:"[^"\n]*"|'[^'\n]*'))?\s*\)/y;

function isDelimiter(piece: Piece | undefined): piece is Delimiter {
  return typeof piece === "object" && "marker" in piece;
}

/** A run of `*` or `_` and whether it may open or close emphasis (CommonMark's flanking rules). */
function delimiter(marker: "*" | "_", length: number, before: string, after: string): Delimiter {
  const spaceBefore = !before || SPACE.test(before);
  const spaceAfter = !after || SPACE.test(after);
  const punctBefore = !!before && PUNCTUATION.test(before);
  const punctAfter = !!after && PUNCTUATION.test(after);
  const left = !spaceAfter && (!punctAfter || spaceBefore || punctBefore);
  const right = !spaceBefore && (!punctBefore || spaceAfter || punctAfter);
  const open = marker === "*" ? left : left && (!right || punctBefore);
  const close = marker === "*" ? right : right && (!left || punctAfter);
  return { marker, count: length, length, open, close };
}

function literal(piece: Piece): Inline {
  return isDelimiter(piece) ? piece.marker.repeat(piece.count) : piece;
}

function merged(pieces: Inline[]): Inline[] {
  const result: Inline[] = [];
  for (const piece of pieces) {
    if (piece === "") continue;
    const last = result.length - 1;
    if (typeof piece === "string" && typeof result[last] === "string") result[last] += piece;
    else result.push(piece);
  }
  return result;
}

/** The text of a paragraph, heading, item or cell as strings and `strong` / `em` nodes. */
export function parseInline(text: string): Inline[] {
  const pieces: Piece[] = [];
  let plain = "";
  const push = (piece: Piece) => {
    if (plain) pieces.push(plain);
    plain = "";
    pieces.push(piece);
  };
  let at = 0;
  while (at < text.length) {
    const char = text[at];
    if (char === "\\" && ESCAPABLE.test(text[at + 1] ?? "")) {
      plain += text[at + 1];
      at += 2;
    } else if (char === "`") {
      let end = at;
      while (text[end] === "`") end++;
      const fence = text.slice(at, end);
      const close = text.indexOf(fence, end);
      if (close >= 0 && text[close + fence.length] !== "`") {
        plain += text.slice(end, close);
        at = close + fence.length;
      } else {
        plain += fence;
        at = end;
      }
    } else if (char === "[" || (char === "!" && text[at + 1] === "[")) {
      LINK.lastIndex = at;
      const link = LINK.exec(text);
      if (link) {
        for (const inner of parseInline(link[1])) push(inner);
        at = LINK.lastIndex;
      } else {
        plain += char;
        at++;
      }
    } else if (char === "*" || char === "_") {
      let end = at;
      while (text[end] === char) end++;
      push(delimiter(char, end - at, text[at - 1] ?? "", text[end] ?? ""));
      at = end;
    } else {
      plain += char;
      at++;
    }
  }
  if (plain) pieces.push(plain);
  return merged(emphasis(pieces).map(literal));
}

/** CommonMark's matching of the delimiter runs: each closer takes the nearest opener of its marker. */
function emphasis(pieces: Piece[]): Piece[] {
  let index = 0;
  while (index < pieces.length) {
    const closer = pieces[index];
    if (!isDelimiter(closer) || !closer.close) {
      index++;
      continue;
    }
    let found = -1;
    for (let back = index - 1; back >= 0; back--) {
      const opener = pieces[back];
      if (!isDelimiter(opener) || opener.marker !== closer.marker || !opener.open) continue;
      const both = opener.close || closer.open;
      const ofThree = (opener.length + closer.length) % 3 === 0 && !(opener.length % 3 === 0 && closer.length % 3 === 0);
      if (both && ofThree) continue;
      found = back;
      break;
    }
    if (found < 0) {
      index++;
      continue;
    }
    const opener = pieces[found] as Delimiter;
    const use = opener.count >= 2 && closer.count >= 2 ? 2 : 1;
    const node: Inline = { kind: use === 2 ? "strong" : "em", children: merged(pieces.slice(found + 1, index).map(literal)) };
    opener.count -= use;
    closer.count -= use;
    const kept = [...(opener.count > 0 ? [opener] : []), node, ...(closer.count > 0 ? [closer] : [])];
    pieces.splice(found, index - found + 1, ...kept);
    index = found + (opener.count > 0 ? 1 : 0) + 1;
  }
  return pieces;
}
