// The self-hosted Umami (brand docs/guide/analytics.md, stats guide docs/analytics.md). The script is on the page only
// when the server has HOMEBREW_UMAMI_WEBSITE_ID, so `window.umami` may not exist: then nothing happens.
//
// What reaches stats.voronin.app, and why no private path or real entry id can:
//  - The tag has `data-auto-track="false"`: Umami sends no page view by itself, neither on load nor on navigation.
//  - The app sends page views for `/` and `/e/[id]` only (`usePageViews`, `trackPageView`), with the url already
//    rewritten. `/library`, `/new`, `/print`, the editor and unknown paths send nothing.
//  - Events (`track`) carry the screen's path with ids replaced by `[id]`.
//  - `beforeSend` (the tag's `data-before-send`) is the safety net: it rewrites ids in `url` and `referrer`, drops
//    page views of anything but the public pages and everything that is not an event.
//
// Names are kebab-case; properties are short keys with values from a list, never free text or ids of people or
// entries. A new event is a row of the brand's table in the same change as the code that sends it.

/** What is measured, and the question each answers: what is created, and does it get published. */
export type AnalyticsEvent = "entry-create" | "entry-publish" | "library-add";

type EventProps = Record<string, string | number | boolean>;
type Payload = Record<string, unknown>;

interface Umami {
  track: (event: string | ((props: Payload) => Payload), props?: EventProps) => void;
}

/** The only urls that may be reported (events included); anything else is dropped. */
const KNOWN = new Set(["/", "/library", "/new", "/print", "/e/[id]", "/e/[id]/edit"]);
const LANDING_TITLE = "homebrew.voronin.app — конструктор homebrew для D&D 5e";

/** The title that is reported: the landing's own, «homebrew» for everything else (a card's title is its name). */
function titleFor(url: string): string {
  return url === "/" ? LANDING_TITLE : "homebrew";
}

const ENTRY_PATH = /^\/e\/[^/]+(\/edit)?\/?$/;

/** The path as it may be reported: ids are `[id]`. Anything else is the path itself (they are fixed screen names). */
function template(pathname: string): string {
  const found = ENTRY_PATH.exec(pathname);
  if (!found) return pathname;
  return found[1] ? "/e/[id]/edit" : "/e/[id]";
}

/** What a page view of `pathname` is reported as, or `null` when the page is private and must send nothing. */
export function pageTemplate(pathname: string): string | null {
  if (pathname === "/") return "/";
  const found = ENTRY_PATH.exec(pathname);
  return found && !found[1] ? "/e/[id]" : null;
}

function umami(): Umami | undefined {
  return (window as { umami?: Umami }).umami;
}

let currentPath = "/";

/** The router's path, kept here so that an event is reported against the screen it came from (Umami's own notion of
 * the current url is off: it does not follow client-side navigation while `data-auto-track="false"`). */
export function setCurrentPath(pathname: string): void {
  currentPath = pathname;
}

export function trackPageView(pathname: string): void {
  const url = pageTemplate(pathname);
  const tracker = umami();
  if (url === null || !tracker) return;
  try {
    // `title` is the card's name on a card page: not reported.
    tracker.track((props) => ({ ...props, url, title: titleFor(url) }));
  } catch {
    // Analytics must never break the page.
  }
}

export function track(event: AnalyticsEvent, props?: EventProps): void {
  const tracker = umami();
  if (!tracker) return;
  const url = template(currentPath);
  try {
    tracker.track((base) => ({ ...base, url, name: event, data: props, title: titleFor(url) }));
  } catch {
    // Analytics must never break the page.
  }
}

function pathOf(url: string): string | null {
  try {
    return new URL(url, window.location.origin).pathname;
  } catch {
    return null;
  }
}

const OWN_HOSTS = new Set(["homebrew.voronin.app"]);

/** An address of this site reduced to its template path (Umami sends the page's own url whole, the referrer as a
 * path when it is ours); an external referrer is left as it is. */
function clean(url: unknown, external = false): unknown {
  if (typeof url !== "string" || url === "") return url;
  if (url.startsWith("/")) return template(url.split(/[?#]/)[0]);
  try {
    const parsed = new URL(url);
    const ours = parsed.host === window.location.host || OWN_HOSTS.has(parsed.hostname);
    return ours || !external ? template(parsed.pathname) : url;
  } catch {
    return external ? url : "/";
  }
}

/** The hook Umami calls before every send (`data-before-send`); `undefined` cancels the send. */
export function beforeSend(type: string, payload: Payload): Payload | undefined {
  if (type !== "event") return undefined;
  const url = clean(payload.url);
  const path = typeof url === "string" ? (pathOf(url) ?? "") : "";
  if (!KNOWN.has(path)) return undefined;
  const named = typeof payload.name === "string" && payload.name !== "";
  if (!named && pageTemplate(path) === null) return undefined;
  return { ...payload, url: path, title: titleFor(path), referrer: clean(payload.referrer, true) };
}

declare global {
  interface Window {
    homebrewBeforeSend?: typeof beforeSend;
  }
}

window.homebrewBeforeSend = beforeSend;
