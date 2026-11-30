// Stands in for the brand's consent.js and gtag.js in tests: `window.VoConsent` answers with the visitor's choice,
// and what the app pushes to `window.dataLayer` can be read back as plain arrays.

export function grantConsent(choice: "granted" | "denied" | null = "granted"): void {
  (window as { VoConsent?: unknown }).VoConsent = { get: () => choice };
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
