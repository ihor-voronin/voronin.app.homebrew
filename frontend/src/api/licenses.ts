// `GET /api/v1/licenses`: the texts of translation/licenses/*.md (one per open-licensed document, and the full Open
// Game License 1.0a), as markdown. Anyone may read them; the page shows them as text.

import { request } from "./client";

export interface LicenseText {
  /** The document key a card links (`/licenses#<key>`), or `OGL-1.0a`. */
  key: string;
  title: string;
  markdown: string;
}

export interface Licenses {
  documents: LicenseText[];
  ogl: LicenseText | null;
}

export function getLicenses(): Promise<Licenses> {
  return request("GET", "/licenses");
}
