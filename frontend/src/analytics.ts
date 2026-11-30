// Google Analytics 4, only after the visitor agrees (brand docs/guide/analytics.md, docs/components/Consent.md).
//
// The brand's consent.js owns the consent: the banner, the cookie `vo_consent`, loading gtag.js (nothing is requested
// from Google before «Дозволити аналітику»). The server puts it on the page only when `HOMEBREW_GA_ID` is set. This
// file never loads Google and never forks that logic: it reads `window.VoConsent` and talks to the `gtag` queue.
//
// What reaches Google, and why no private path or real entry id can:
//  - consent.js runs `gtag('config', id)`, and gtag.js then reports a page view of the page's own address. So before
//    that can happen the app records, with a `set` pushed to `dataLayer` (no request; `window.gtag` is not defined by the app), where the visitor is, as a
//    template: `page_location` / `page_path` have ids as `[id]` and no query, `page_title` is «homebrew» (a card's
//    title is its name), `page_referrer` is templated too. `set` is gtag's default for every later call, so the
//    events carry the same location. The app's script runs before consent.js (spa.py puts consent.js last), so this
//    holds for a visitor who agreed earlier as well as for one who agrees now.
//  - Later client-side moves update the same `set` and, only if the visitor agreed, send `page_view` by hand.
//    (The stream's «Page changes based on browser history events» must be off in GA4, else gtag.js reports them.)
//  - Events carry short property values from a list, never names, texts or ids.
//
// Event names are snake_case (GA4); a new event is a row of the brand's table in the same change as the code.

/** What is measured, and the question each answers: what is created, and does it get published. */
export type AnalyticsEvent = "entry_create" | "entry_publish" | "library_add";

type EventProps = Record<string, string | number | boolean>;

declare global {
  interface Window {
    dataLayer?: unknown[];
    gtag?: (...args: unknown[]) => void;
    /** The brand's consent.js: `get()` is the visitor's choice, `null` while they have not chosen. */
    VoConsent?: { get: () => "granted" | "denied" | null };
  }
}

/** The screens of the app, as they are reported. */
const KNOWN = new Set(["/", "/library", "/new", "/e/[id]", "/e/[id]/edit"]);
const OTHER = "/[other]";
const TITLE = "homebrew";
const ENTRY_PATH = /^\/e\/[^/]+(\/edit)?\/?$/;

/** The path as it may be reported: ids are `[id]`. Anything else is the path itself. */
export function template(pathname: string): string {
  const found = ENTRY_PATH.exec(pathname);
  if (!found) return pathname;
  return found[1] ? "/e/[id]/edit" : "/e/[id]";
}

/** What a screen is reported as: its template without a query, or `/[other]` for a path that is not a screen. */
export function reportable(pathname: string): string {
  const path = template(pathname.split(/[?#]/)[0]);
  return KNOWN.has(path) ? path : OTHER;
}

/** Queues a command for gtag.js (it reads `arguments` objects from `dataLayer`, not arrays). The app never defines
 * `window.gtag`: consent.js treats its presence as "Google is loaded" and would queue a consent update on a stale
 * refusal, which Consent Mode would then let win over a later grant. */
function queue(..._command: unknown[]): void {
  window.dataLayer = window.dataLayer ?? [];
  // eslint-disable-next-line prefer-rest-params
  window.dataLayer.push(arguments);
}

/** Calls consent.js's own `window.gtag`, which exists only once the visitor agreed. */
function gtag(...args: unknown[]): void {
  if (typeof window.gtag === "function") window.gtag(...args);
}

function granted(): boolean {
  return window.VoConsent?.get() === "granted";
}

/** `document.referrer` as it may be reported: this site's address as a template, another site's without its query. */
function referrerNow(): string {
  if (!document.referrer) return "";
  try {
    const url = new URL(document.referrer);
    const own = url.origin === window.location.origin;
    return `${url.origin}${own ? reportable(url.pathname) : url.pathname}`;
  } catch {
    return "";
  }
}

let shown: string | null = null;
let previous = "";

/** Records the screen as gtag's page defaults. Returns the params of a page view of it. */
function enter(pathname: string, referrer: string): Record<string, string> {
  const path = reportable(pathname);
  const params = {
    page_location: `${window.location.origin}${path}`,
    page_path: path,
    page_title: TITLE,
    page_referrer: referrer,
  };
  shown = pathname;
  previous = params.page_location;
  try {
    queue("set", params);
  } catch {
    // Analytics must never break the page.
  }
  return params;
}

/** Called once, before the app renders: the screen the visitor opened. The page view of it is consent.js's own
 * (`gtag('config')`), reported with the location recorded here. */
export function initAnalytics(): void {
  enter(window.location.pathname, referrerNow());
}

/** A client-side move to `pathname`: the new defaults, and a page view if the visitor agreed. */
export function pageView(pathname: string): void {
  if (pathname === shown) return; // StrictMode runs effects twice in development; the first screen is `initAnalytics`
  const params = enter(pathname, previous);
  if (!granted()) return;
  try {
    gtag("event", "page_view", params);
  } catch {
    // Analytics must never break the page.
  }
}

/** True when the page carries consent.js (the server adds it only with `HOMEBREW_GA_ID`). */
export function consentAvailable(): boolean {
  return document.querySelector("script[data-ga]") !== null;
}

export function track(event: AnalyticsEvent, props?: EventProps): void {
  if (!granted()) return;
  try {
    gtag("event", event, props);
  } catch {
    // Analytics must never break the page.
  }
}
