import { useEffect } from "react";
import { useLocation } from "react-router-dom";

import { pageView } from "../analytics";

/** One page view per client-side navigation (see analytics.ts: templated location, only after consent). */
export function usePageViews(): void {
  const { pathname } = useLocation();
  useEffect(() => {
    pageView(pathname);
  }, [pathname]);
}
