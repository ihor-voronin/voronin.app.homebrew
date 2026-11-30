// Leaving the SPA for a real page (sign-in at id.voronin.app, the server's own pages) goes through `nav`, so a test
// can watch it: jsdom cannot navigate.

export const nav = {
  goto(url: string): void {
    window.location.assign(url);
  },
  reload(): void {
    window.location.reload();
  },
};

/** The server starts sign-in here and brings the browser back to `returnTo` (a path of this site). */
export function loginUrl(returnTo: string): string {
  return `/api/v1/auth/login?return_to=${encodeURIComponent(returnTo)}`;
}

/** Where the browser is now, as a path with its query: what `?return_to=` wants. */
export function currentPath(): string {
  return window.location.pathname + window.location.search;
}
