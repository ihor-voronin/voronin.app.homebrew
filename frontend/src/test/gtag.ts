// Stands in for the brand's consent.js (brand 701ef46, `data-pageview="manual"`) and gtag.js in tests, with the same
// observable behaviour: `window.VoConsent` is `{ get, open, set, page, event }`; `window.gtag` and the `consent` / `js` /
// `config` commands appear only when the visitor agrees (`loadGa`); that first `config` has `send_page_view: false` and
// the generic defaults («/», no referrer); `page(path, title)` re-sets the defaults with the template and sends
// `page_view`, `event(name, params)` sends the event, both do nothing before consent; a refusal queues
// `consent update denied` only if gtag exists (`apply`); `vo:consent` is dispatched after every choice.

const ORIGIN = () => window.location.origin;

/** Returns `choose(value)`, which acts like a click on the banner. */
export function grantConsent(initial: "granted" | "denied" | null = "granted") {
  let value: "granted" | "denied" | null = null;
  const w = window as unknown as Record<string, unknown>;
  const send = (...args: unknown[]) => (w.gtag as (...args: unknown[]) => void)(...args);
  function loadGa() {
    if (typeof w.gtag === "function") return;
    w.dataLayer = w.dataLayer ?? [];
    w.gtag = function () {
      // eslint-disable-next-line prefer-rest-params
      (w.dataLayer as unknown[]).push(arguments);
    };
    send("consent", "default", { analytics_storage: "granted" });
    send("js", new Date());
    send("config", "G-TEST123", {
      send_page_view: false,
      page_location: `${ORIGIN()}/`,
      page_title: window.location.hostname,
      page_referrer: "",
    });
  }
  function choose(next: "granted" | "denied") {
    value = next;
    if (next === "granted") loadGa();
    else if (typeof w.gtag === "function") send("consent", "update", { analytics_storage: "denied" });
    document.dispatchEvent(new CustomEvent("vo:consent", { detail: next }));
  }
  w.VoConsent = {
    get: () => value,
    open: () => undefined,
    set: choose,
    page(path: string, title?: string) {
      if (value !== "granted" || typeof w.gtag !== "function") return;
      send("config", "G-TEST123", {
        send_page_view: false,
        page_location: ORIGIN() + path,
        page_title: title || window.location.hostname,
        page_referrer: "",
      });
      send("event", "page_view");
    },
    event(name: string, params?: Record<string, unknown>) {
      if (value !== "granted" || typeof w.gtag !== "function") return;
      send("event", name, params || {});
    },
  };
  if (initial) choose(initial);
  return choose;
}

export function queue(): unknown[][] {
  return ((window as { dataLayer?: unknown[] }).dataLayer ?? []).map((item) => Array.from(item as ArrayLike<unknown>));
}

/** The `gtag('event', …)` calls: `[name, params]`. */
export function gtagEvents(): [string, Record<string, unknown> | undefined][] {
  return queue()
    .filter((command) => command[0] === "event")
    .map((command) => [command[1] as string, command[2] as Record<string, unknown> | undefined]);
}

/** What each `VoConsent.page` set: the `config` (always followed by its `page_view`) as `[page_location, page_title]`,
 * the defaults every later event inherits. consent.js's own load-time `config` is not one of them. */
export function pageConfigs(): [string, string][] {
  const commands = queue();
  return commands.flatMap((command, index) => {
    if (command[0] !== "config" || commands[index + 1]?.[1] !== "page_view") return [];
    const params = command[2] as { page_location: string; page_title: string };
    return [[params.page_location, params.page_title] as [string, string]];
  });
}
