// Error reporting to Sentry (EU; the DSNs come from stats).
// The browser SDK only: no Replay (a recording shows the text on the page), no tracing.
//
// The SDK starts only when the server put a JSON block `<script type="application/json" id="homebrew-errors">` in the page (it does when
// HOMEBREW_SENTRY_WEB_DSN is set; never on a status page). The DSN is a public send-only key, not in the repository.
//
// What leaves the browser, whatever the SDK attaches (`scrubEvent`, the SDK's `beforeSend`):
//  - no user, no `extra`; of `contexts` only the SDK's own browser, os, device and trace;
//  - of the request only the url, reduced to templates (`/`, `/library`, `/new`, `/e/[id]`,
//    `/e/[id]/edit`; `/api/...` with ids replaced; anything else `/[other]`): no headers, cookies, body, query;
//  - breadcrumbs: typed input (`ui.input`) and console output are dropped (they can hold the draft); the rest keep
//    their type and category, and of their `data` only urls (templated), the method and the status; in `ui.*`
//    messages the values of aria-label, title, alt, name, placeholder and value are blanked (names live there);
//  - entry ids (`hb-` and ten letters) are `[id]` in every string.
// The app never attaches state, drafts, names or the signed-in person (no `setUser`, `setContext`, `setExtra`).

import * as Sentry from "@sentry/react";

import { entryRoute } from "./analytics";

interface InjectedConfig {
  dsn: string;
  release?: string | null;
  environment?: string;
}

type Crumb = Sentry.Breadcrumb;
type SentryEvent = Sentry.ErrorEvent;

/** An entry path with its id as `[id]`; any other path as it is (page views report `:id`, Sentry `[id]`). */
function template(pathname: string): string {
  const entry = entryRoute(pathname);
  if (!entry) return pathname;
  return entry.kind === "edit" ? "/e/[id]/edit" : "/e/[id]";
}

const KNOWN = new Set(["/", "/catalog", "/library", "/new", "/e/[id]", "/e/[id]/edit"]);
const ENTRY_ID = /hb-[a-z2-7]{10}/g;
const ID = "[id]";
/** Breadcrumbs that can hold what a person typed. */
const DROPPED_CRUMBS = new Set(["console", "ui.input"]);
const KEPT_CRUMB_DATA = ["url", "method", "status_code", "reason", "from", "to"];
/** Longest exception message that is sent. */
const MAX_TEXT = 200;
const URL_KEYS = new Set(["url", "from", "to"]);
const KEPT_CONTEXTS = new Set(["browser", "os", "device", "trace"]);
/** In a `ui.*` breadcrumb's message (the SDK's `htmlTreeAsString` of the clicked element and its ancestors), the
 * attributes that carry page text: entry and feature names (`aria-label`), the signed-in person's name (the avatar),
 * what a field holds. Their values are blanked, `[aria-label="Вогняна куля"]` becomes `[aria-label]`; an
 * unterminated value (a `"` inside it) is cut to the end of the message. */
const TEXT_ATTRS = /\[(aria-label|title|alt|name|placeholder|value)="[\s\S]*?(?:"\](?=\[| > |$)|$)/g;

let started = false;

function injected(): InjectedConfig | null {
  let config: unknown;
  try {
    config = JSON.parse(document.getElementById("homebrew-errors")?.textContent ?? "");
  } catch {
    return null;
  }
  if (typeof config !== "object" || config === null) return null;
  const { dsn, release, environment } = config as Record<string, unknown>;
  if (typeof dsn !== "string" || dsn === "") return null;
  return {
    dsn,
    release: typeof release === "string" ? release : null,
    environment: typeof environment === "string" ? environment : undefined,
  };
}

/** A url as it may be reported: the analytics template for the app's screens, the `/api` path with ids replaced,
 * `/[other]` for anything else (a typed or foreign address). Never a query or a fragment. */
function scrubUrl(url: string): string {
  let path: string;
  try {
    path = new URL(url, window.location.origin).pathname;
  } catch {
    return "/[other]";
  }
  const templated = template(path);
  if (KNOWN.has(templated)) return templated;
  return path.startsWith("/api/") ? path.replace(ENTRY_ID, ID) : "/[other]";
}

/** Entry ids replaced in every string of a JSON-like value. */
function walk<T>(value: T): T {
  if (typeof value === "string") return value.replace(ENTRY_ID, ID) as T;
  if (Array.isArray(value)) return value.map(walk) as T;
  if (typeof value === "object" && value !== null) {
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, walk(item)])) as T;
  }
  return value;
}

/** A `ui.*` breadcrumb with the text attributes of its message blanked; any other breadcrumb as it is. */
function blankUiText(crumb: Crumb): Crumb {
  if (!crumb.category?.startsWith("ui.") || typeof crumb.message !== "string") return crumb;
  return { ...crumb, message: crumb.message.replace(TEXT_ATTRS, "[$1]") };
}

function scrubCrumb(raw: Crumb): Crumb {
  const crumb = blankUiText(raw);
  if (typeof crumb.data !== "object" || crumb.data === null) return crumb;
  const kept: Record<string, unknown> = {};
  for (const key of KEPT_CRUMB_DATA) {
    const value = (crumb.data as Record<string, unknown>)[key];
    if (value === undefined) continue;
    kept[key] = typeof value === "string" && URL_KEYS.has(key) ? scrubUrl(value) : value;
  }
  return { ...crumb, data: kept };
}

/** The SDK's `beforeSend`: the event with everything private taken out. */
export function scrubEvent(event: SentryEvent): SentryEvent {
  const scrubbed: SentryEvent = { ...event };
  delete scrubbed.user;
  delete scrubbed.extra;
  if (scrubbed.request) {
    const { url, method } = scrubbed.request;
    scrubbed.request = { ...(url === undefined ? {} : { url: scrubUrl(url) }), ...(method === undefined ? {} : { method }) };
  }
  if (scrubbed.contexts) {
    scrubbed.contexts = Object.fromEntries(Object.entries(scrubbed.contexts).filter(([key]) => KEPT_CONTEXTS.has(key)));
  }
  if (scrubbed.breadcrumbs) {
    scrubbed.breadcrumbs = scrubbed.breadcrumbs.filter((crumb) => !DROPPED_CRUMBS.has(crumb.category ?? "")).map(scrubCrumb);
  }
  const result = walk(scrubbed);
  for (const value of result.exception?.values ?? []) {
    if (typeof value.value === "string") value.value = value.value.slice(0, MAX_TEXT);
  }
  return result;
}

/** Starts reporting when the server injected a DSN; returns whether it did. Call once, before the app renders. */
export function initErrors(): boolean {
  const config = injected();
  if (!config) return false;
  Sentry.init({
    dsn: config.dsn,
    release: config.release ?? undefined,
    environment: config.environment,
    // @sentry/react 11's types have no `sendDefaultPii` (replaced by `dataCollection`): all of it is off instead.
    dataCollection: { userInfo: false, cookies: false, httpHeaders: false, httpBodies: [], urlQueryParams: false, stackFrameVariables: false },
    tracesSampleRate: 0,
    // No Replay and no tracing integration: the browser SDK's defaults hold neither.
    beforeSend: scrubEvent,
    beforeBreadcrumb: (crumb) => (DROPPED_CRUMBS.has(crumb.category ?? "") ? null : blankUiText(crumb)),
  });
  started = true;
  return true;
}

/** Reports a caught error (the ErrorBoundary's); nothing while reporting is off. */
export function reportError(error: unknown): void {
  if (started) Sentry.captureException(error);
}
