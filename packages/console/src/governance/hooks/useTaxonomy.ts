import { useQuery } from "@tanstack/react-query";

import { governanceApi } from "../api/client";

export const TAXONOMY_QUERY_KEY = ["governance", "taxonomy"] as const;

/**
 * Categories, folders and tags for every form and filter on this screen.
 * One cache entry, so editing the dictionary on the taxonomy page
 * refreshes the open forms instead of leaving them on stale options.
 */
export function useTaxonomy(enabled = true) {
  return useQuery({
    queryKey: TAXONOMY_QUERY_KEY,
    queryFn: ({ signal }) => governanceApi.taxonomy(signal),
    staleTime: 30_000,
    enabled,
  });
}
