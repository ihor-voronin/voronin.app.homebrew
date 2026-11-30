import { useEffect } from "react";

const SITE = "homebrew.voronin.app";

/** The tab's title after a move inside the app (the server wrote the first one into the page). */
export function useTitle(title: string): void {
  useEffect(() => {
    document.title = `${title} · ${SITE}`;
  }, [title]);
}
