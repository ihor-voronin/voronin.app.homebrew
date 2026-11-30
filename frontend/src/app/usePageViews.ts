import { useEffect, useRef } from "react";
import { useLocation } from "react-router-dom";

import { setCurrentPath, trackPageView } from "../analytics";

/** One page view per client-side navigation, for the public pages only (`/`, `/e/[id]`; see analytics.ts). */
export function usePageViews(): void {
  const { pathname } = useLocation();
  const last = useRef<string | null>(null);
  setCurrentPath(pathname);
  useEffect(() => {
    if (last.current === pathname) return; // StrictMode runs effects twice in development
    last.current = pathname;
    trackPageView(pathname);
  }, [pathname]);
}
