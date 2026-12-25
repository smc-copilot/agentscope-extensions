import type { ExpertStatus, OverviewQuery, RelationState } from "../api/types";
import type { OverviewTab } from "./relation";

/**
 * Filters live in the URL so a refresh, a back-navigation from the detail
 * page and a shared link all restore the same view. Nothing is mirrored
 * into component state that the URL does not already hold.
 */

const TABS: OverviewTab[] = ["all", "unmanaged", "managed", "archived"];

const STATUSES: ExpertStatus[] = ["draft", "active", "archived"];

export interface OverviewFilters extends OverviewQuery {
  tab: OverviewTab;
}

function one(params: URLSearchParams, key: string): string | undefined {
  return params.get(key)?.trim() || undefined;
}

export function parseFilters(params: URLSearchParams): OverviewFilters {
  const rawTab = params.get("tab") as OverviewTab | null;
  const tab = rawTab && TABS.includes(rawTab) ? rawTab : "all";
  const rawStatus = params.get("status") as ExpertStatus | null;
  const page = Number.parseInt(params.get("page") ?? "1", 10);

  return {
    tab,
    q: one(params, "q"),
    category_id: one(params, "category_id"),
    folder_id: one(params, "folder_id"),
    tag_id: one(params, "tag_id"),
    owner_id: one(params, "owner_id"),
    status: rawStatus && STATUSES.includes(rawStatus) ? rawStatus : undefined,
    need_review: params.get("need_review") === "1",
    has_workbench_draft: params.get("has_workbench_draft") === "1",
    page: Number.isFinite(page) && page > 0 ? page : 1,
  };
}

export function writeFilters(filters: OverviewFilters): URLSearchParams {
  const params = new URLSearchParams();
  if (filters.tab !== "all") params.set("tab", filters.tab);
  if (filters.q) params.set("q", filters.q);
  if (filters.category_id) params.set("category_id", filters.category_id);
  if (filters.folder_id) params.set("folder_id", filters.folder_id);
  if (filters.tag_id) params.set("tag_id", filters.tag_id);
  if (filters.owner_id) params.set("owner_id", filters.owner_id);
  if (filters.status) params.set("status", filters.status);
  if (filters.need_review) params.set("need_review", "1");
  if (filters.has_workbench_draft) params.set("has_workbench_draft", "1");
  if (filters.page && filters.page > 1) params.set("page", String(filters.page));
  return params;
}

export function hasActiveFilters(filters: OverviewFilters): boolean {
  return !!(
    filters.q ||
    filters.category_id ||
    filters.folder_id ||
    filters.tag_id ||
    filters.owner_id ||
    filters.status ||
    filters.need_review ||
    filters.has_workbench_draft ||
    filters.tab !== "all"
  );
}

/**
 * The archived tab is the only view that asks the server for archived
 * relations; everywhere else they stay out so a previously archived agent
 * is never offered as a first-time bind candidate.
 */
export function toQuery(filters: OverviewFilters): OverviewQuery {
  const relation: RelationState | undefined =
    filters.tab === "all" ? undefined : (filters.tab as RelationState);
  return {
    q: filters.q,
    category_id: filters.category_id,
    folder_id: filters.folder_id,
    tag_id: filters.tag_id,
    owner_id: filters.owner_id,
    status: filters.status,
    relation,
    include_archived: filters.tab === "archived",
    has_workbench_draft: filters.has_workbench_draft || undefined,
    page: filters.page,
  };
}
