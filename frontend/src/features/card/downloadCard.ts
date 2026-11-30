/** Saves a version's PNG as `card.png`. Not an `<a href>` to the API: GA4's enhanced measurement records every click on
 * a link to a file with its `file_name` and `link_url`, and that address carries the entry's id. The bytes are fetched
 * here and handed to the browser through a blob: address on a link that is never in the document, so its click never
 * reaches the page (GA4 listens on the document) and the file name is a fixed `card.png`, not the entry's name. */
export async function downloadCard(id: string, version: number): Promise<void> {
  const response = await fetch(`/api/v1/entries/${encodeURIComponent(id)}/versions/${version}/card.png`);
  if (!response.ok) throw new Error(`card.png: ${response.status}`);
  const href = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = href;
  link.download = "card.png";
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 30_000);
}
