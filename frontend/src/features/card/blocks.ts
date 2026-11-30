/** The author's text as blocks: a blank line separates paragraphs, `#`-lines are headings (features of a class). */
export function blocks(source: string): { heading: boolean; text: string }[] {
  return source
    .split(/\n\s*\n/)
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part) => {
      const heading = /^#{1,6}\s+/.test(part);
      return { heading, text: heading ? part.replace(/^#{1,6}\s+/, "") : part };
    });
}
