// Google Analytics 4, only after the visitor agrees (brand docs/guide/analytics.md, docs/components/Consent.md).
//
// The brand's consent.js owns the consent: the banner, the cookie `vo_consent`, loading gtag.js (nothing is requested
// from Google before «Дозволити аналітику»). The server puts it on the page only when `HOMEBREW_GA_ID` is set, with
// `data-pageview="manual"`: consent.js sends no page view. This file never loads Google and never forks that logic: it
// reads `window.VoConsent` and calls consent.js's own `window.gtag`. The app never defines `window.gtag` itself:
// consent.js treats its presence as "Google is loaded" and would queue a consent update on a stale refusal, which
// Consent Mode would then let win over a later grant.
//
// What reaches Google, and why no private path or real entry id can:
//  - A page view is sent by hand on every route (the first render and each client-side move) and again right after the
//    visitor agrees (`vo:consent`), for the current route. Its `page_location` is origin + a path template (`/e/:id`),
//    never the real path, query or hash; its `page_title` is a generic name of the screen, never a card's title.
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

export interface Screen {
  template: string;
  title: string;
}

const GENERIC: Screen = { template: "/:other", title: "homebrew" };
const SCREENS: Record<string, Screen> = {
  "/": { template: "/", title: "homebrew" },
  "/library": { template: "/library", title: "Бібліотека" },
  "/new": { template: "/new", title: "Новий запис" },
};
const CARD: Screen = { template: "/e/:id", title: "Картка" };
const EDITOR: Screen = { template: "/e/:id/edit", title: "Редактор" };
const ENTRY_PATH = /^\/e\/[^/]+(\/edit)?\/?$/;

/** What a route is reported as: its template and generic title. Query and hash are dropped, a real id never survives,
 * and a path that is not one of the app's screens is `/:other`. */
export function screenOf(pathname: string): Screen {
  const path = pathname.split(/[?#]/)[0];
  const entry = ENTRY_PATH.exec(path);
  if (entry) return entry[1] ? EDITOR : CARD;
  const bare = path.length > 1 ? path.replace(/\/$/, "") : path;
  return Object.hasOwn(SCREENS, bare) ? SCREENS[bare] : GENERIC;
}

/** Calls consent.js's own `window.gtag`, which exists only once the visitor agreed. */
function gtag(...args: unknown[]): void {
  if (typeof window.gtag === "function") window.gtag(...args);
}

function granted(): boolean {
  return window.VoConsent?.get() === "granted";
}

/** The route the visitor is on, and the one already reported (StrictMode runs effects twice; a grant for a route that
 * was already reported must not repeat it). */
let current: string = window.location.pathname;
let sent: string | null = null;

function send(pathname: string): void {
  sent = pathname;
  const { template, title } = screenOf(pathname);
  try {
    gtag("event", "page_view", { page_location: `${window.location.origin}${template}`, page_title: title });
  } catch {
    // Analytics must never break the page.
  }
}

function onConsent(): void {
  if (!granted()) {
    sent = null; // a later grant reports the route again
    return;
  }
  if (current !== sent) send(current);
}

/** Called once, before the app renders: starts listening for the visitor's choice. The first page view is the
 * router's (`pageView` on the first render), or the grant's if the visitor has not agreed yet. */
export function initAnalytics(): void {
  current = window.location.pathname;
  sent = null;
  document.removeEventListener("vo:consent", onConsent);
  document.addEventListener("vo:consent", onConsent);
}

/** The visitor is on `pathname` (the first render and every client-side move): one page view, if they agreed. */
export function pageView(pathname: string): void {
  current = pathname;
  if (!granted() || pathname === sent) return;
  send(pathname);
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
