// Events of the self-hosted Umami (brand docs/guide/analytics.md). The script is on the page only when the server
// has HOMEBREW_UMAMI_WEBSITE_ID, so `window.umami` may not exist: then nothing happens.
//
// Names are kebab-case; properties are short keys with values from a list, never free text or ids of people or
// entries. A new event is a row of the brand's table in the same change as the code that sends it.

/** What is measured, and the question each answers: what is created, and does it get published. */
export type AnalyticsEvent = "entry-create" | "entry-publish" | "library-add";

type EventProps = Record<string, string | number | boolean>;

interface Umami {
  track: (event: string, props?: EventProps) => void;
}

export function track(event: AnalyticsEvent, props?: EventProps): void {
  const umami = (window as { umami?: Umami }).umami;
  if (!umami) return;
  try {
    umami.track(event, props);
  } catch {
    // Analytics must never break the page.
  }
}
