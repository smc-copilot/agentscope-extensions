import type {
  GlobalCapabilities,
  GovernanceItem,
  OverviewResponse,
  RowCapabilities,
} from "../api/types";

/**
 * The server decides; this module only reads its answer. Nothing here
 * infers a right from a relation, a role name or `editable` — an absent
 * capability is a denial, and the server re-checks on every write anyway.
 */

export type RowAction =
  | "bind"
  | "edit_native"
  | "edit_metadata"
  | "debug"
  | "archive"
  | "view_authorizations"
  | "view_subscriptions"
  | "view_resources";

const CAPABILITY_FOR_ACTION: Record<RowAction, keyof RowCapabilities> = {
  bind: "can_bind",
  edit_native: "can_edit_native",
  edit_metadata: "can_edit_metadata",
  debug: "can_debug",
  archive: "can_archive",
  view_authorizations: "can_view_authorizations",
  view_subscriptions: "can_view_subscriptions",
  view_resources: "can_view_resources",
};

export function allows(
  capabilities: RowCapabilities | undefined,
  action: RowAction,
): boolean {
  return capabilities?.[CAPABILITY_FOR_ACTION[action]] === true;
}

/**
 * Binding additionally needs a native agent id to bind *to*. A row whose
 * native side was not returned (governance-only, not currently visible)
 * can never be bound from this screen, whatever the capability says.
 */
export function canBindRow(item: GovernanceItem): boolean {
  return allows(item.capabilities, "bind") && !!item.native?.agent_id;
}

/** Detail navigation needs an expert record, not just a visible agent. */
export function canOpenDetail(item: GovernanceItem): boolean {
  return !!item.expert?.expert_id;
}

export function canDebugRow(item: GovernanceItem): boolean {
  return allows(item.capabilities, "debug") && !!item.agent_id;
}

export function visibleRowActions(item: GovernanceItem): RowAction[] {
  const actions: RowAction[] = [];
  if (canBindRow(item)) actions.push("bind");
  if (allows(item.capabilities, "edit_native")) actions.push("edit_native");
  if (allows(item.capabilities, "edit_metadata")) actions.push("edit_metadata");
  if (canDebugRow(item)) actions.push("debug");
  if (allows(item.capabilities, "archive")) actions.push("archive");
  if (allows(item.capabilities, "view_resources")) actions.push("view_resources");
  if (allows(item.capabilities, "view_authorizations")) actions.push("view_authorizations");
  if (allows(item.capabilities, "view_subscriptions")) actions.push("view_subscriptions");
  return actions;
}

export const EMPTY_GLOBAL_CAPABILITIES: GlobalCapabilities = {
  can_create_expert: false,
  can_bind_existing: false,
  can_manage_taxonomy: false,
};

/**
 * Candidates offered by the bind picker. The native agent list and the
 * governance answer are intersected rather than concatenated: a native
 * agent the server did not mark bindable is not a candidate, and a
 * governance row without a visible native record cannot be picked.
 */
export function bindableAgentIds(overview: OverviewResponse | null | undefined): Set<string> {
  const ids = new Set<string>();
  for (const item of overview?.items ?? []) {
    if (canBindRow(item) && item.native?.agent_id) ids.add(item.native.agent_id);
  }
  return ids;
}
