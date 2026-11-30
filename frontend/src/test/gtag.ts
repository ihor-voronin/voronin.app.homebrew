// Stands in for the brand's consent.js (brand ba9340a, `data-pageview="manual"`) and gtag.js in tests, with the same
// observable behaviour: `window.VoConsent` answers with the visitor's choice; `window.gtag` and the `consent` / `js` /
// `config` commands appear only when the visitor agrees (`loadGa`); `config` has `send_page_view: false` (manual
// mode: consent.js sends no page view, the app does); a refusal queues `consent update denied` only if gtag exists
// (`apply`); `vo:consent` is dispatched after every choice.

/** Returns `choose(value)`, which acts like a click on the banner. */
export function grantConsent(initial: "granted" | "denied" | null = "granted") {
  let value: "granted" | "denied" | null = null;
  const w = window as unknown as Record<string, unknown>;
  function loadGa() {
    if (typeof w.gtag === "function") return;
    w.dataLayer = w.dataLayer ?? [];
    w.gtag = function () {
      // eslint-disable-next-line prefer-rest-params
      (w.dataLayer as unknown[]).push(arguments);
    };
    const gtag = w.gtag as (...args: unknown[]) => void;
    gtag("consent", "default", { analytics_storage: "granted" });
    gtag("js", new Date());
    gtag("config", "G-TEST123", { send_page_view: false });
  }
  function choose(next: "granted" | "denied") {
    value = next;
    if (next === "granted") loadGa();
    else if (typeof w.gtag === "function") (w.gtag as (...args: unknown[]) => void)("consent", "update", { analytics_storage: "denied" });
    document.dispatchEvent(new CustomEvent("vo:consent", { detail: next }));
  }
  w.VoConsent = { get: () => value };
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
