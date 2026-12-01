import { useQuery } from "@tanstack/react-query";

import { getReferenceKeys, type ReferenceKey, type ReferenceKeys } from "../../api/client";

/** The keys an effect may name with dnd's labels (`GET /reference/keys`), and whether they could not be loaded; asked
 * for only while `enabled`. */
export function useReferenceKeys(enabled = true): { keys: ReferenceKeys | null; failed: boolean } {
  const keys = useQuery({ queryKey: ["reference-keys"], queryFn: getReferenceKeys, staleTime: Infinity, retry: 1, enabled });
  return { keys: keys.data ?? null, failed: keys.isError };
}

/** A list of keys as select options. */
export const optionsOf = (list: ReferenceKey[] | undefined): { value: string; label: string }[] =>
  (list ?? []).map(({ key, label }) => ({ value: key, label }));

/** The label of `key` in `list`, or the key itself when the list does not have it (or is not loaded). */
export function labelIn(list: ReferenceKey[] | undefined, key: string): string {
  return list?.find((item) => item.key === key)?.label ?? key;
}
