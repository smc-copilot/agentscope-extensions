import { useQuery } from "@tanstack/react-query";

import { ApiError, governanceApi } from "../api/client";
import type { OverviewQuery, OverviewResponse } from "../api/types";

export const OVERVIEW_QUERY_KEY = ["governance", "overview"] as const;

/**
 * First-screen summary. Reads only — no retry on 401/403, because a
 * refusal is an answer, not a transient failure, and hammering the
 * endpoint would not change it.
 */
export function useOverview(query: OverviewQuery, enabled = true) {
  return useQuery<OverviewResponse>({
    queryKey: [...OVERVIEW_QUERY_KEY, query],
    queryFn: ({ signal }) => governanceApi.overview(query, signal),
    enabled,
    retry: (count, error) =>
      !(error instanceof ApiError && (error.isUnauthenticated || error.isForbidden)) &&
      count < 2,
    placeholderData: (previous) => previous,
  });
}
