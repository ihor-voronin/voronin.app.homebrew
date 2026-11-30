import { useQuery } from "@tanstack/react-query";

import { getMe } from "./api/client";

/** Who is signed in: `data` is the user, `null` for a guest, `undefined` while loading or when the server failed. */
export function useMe() {
  return useQuery({ queryKey: ["me"], queryFn: getMe, staleTime: 60_000 });
}
