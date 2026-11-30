import { useEffect } from "react";
import { useLocation } from "react-router-dom";

import { pageView } from "../analytics";

/** One page view per route, the first render included (see analytics.ts: path template, generic title, only after consent). */
export function usePageViews(): void {
  const { pathname } = useLocation();
  useEffect(() => {
    pageView(pathname);
  }, [pathname]);
}
