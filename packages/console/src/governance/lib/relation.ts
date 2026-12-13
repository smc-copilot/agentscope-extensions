import type {
  BindingHealth,
  GovernanceItem,
  RelationState,
  SourceStatus,
} from "../api/types";

/**
 * Display mapping for the two independent axes the overview reports:
 * `relation` (what the governance store knows) and `binding_health` (what
 * the *current viewer* can see natively). They are never collapsed — an
 * unverified relation must not render as "not yet managed", and an unknown
 * health must not render as unhealthy.
 */

export type RelationTone = "neutral" | "positive" | "muted" | "warning" | "danger";

export interface RelationDisplay {
  /** i18n key under `governance.relation.*`. */
  labelKey: string;
  tone: RelationTone;
  /** Badge variant accepted by the native `Badge` component. */
  variant: "default" | "secondary" | "outline" | "destructive";
}

const RELATION_DISPLAY: Record<RelationState, RelationDisplay> = {
  unmanaged: { labelKey: "governance.relation.unmanaged", tone: "neutral", variant: "outline" },
  managed: { labelKey: "governance.relation.managed", tone: "positive", variant: "default" },
  archived: { labelKey: "governance.relation.archived", tone: "muted", variant: "secondary" },
  restricted: { labelKey: "governance.relation.restricted", tone: "warning", variant: "secondary" },
  not_visible: { labelKey: "governance.relation.not_visible", tone: "warning", variant: "outline" },
  unverified: { labelKey: "governance.relation.unverified", tone: "warning", variant: "outline" },
  conflict: { labelKey: "governance.relation.conflict", tone: "danger", variant: "destructive" },
};

export function relationDisplay(relation: RelationState): RelationDisplay {
  return RELATION_DISPLAY[relation];
}

export interface HealthDisplay {
  labelKey: string;
  tone: RelationTone;
}

const HEALTH_DISPLAY: Record<BindingHealth, HealthDisplay> = {
  HEALTHY: { labelKey: "governance.health.healthy", tone: "positive" },
  UNHEALTHY: { labelKey: "governance.health.unhealthy", tone: "warning" },
  UNKNOWN: { labelKey: "governance.health.unknown", tone: "muted" },
};

export function healthDisplay(health: BindingHealth | null | undefined): HealthDisplay | null {
  if (!health) return null;
  return HEALTH_DISPLAY[health];
}

/**
 * `reason_code` is an open vocabulary: translate the ones we know and fall
 * back to the raw code rather than inventing a friendlier wrong story.
 */
export function reasonKey(reasonCode: string | null | undefined): string | null {
  if (!reasonCode) return null;
  return `governance.reason.${reasonCode}`;
}

/** The tab a row belongs to. `all` is not produced here — it matches everything. */
export type OverviewTab = "all" | "unmanaged" | "managed" | "archived";

export function tabForRelation(relation: RelationState): Exclude<OverviewTab, "all"> | null {
  switch (relation) {
    case "unmanaged":
      return "unmanaged";
    case "managed":
      return "managed";
    case "archived":
      return "archived";
    default:
      // restricted / not_visible / unverified / conflict are shown under
      // "all" only: calling any of them "not yet managed" would invite a
      // duplicate binding attempt.
      return null;
  }
}

export function matchesTab(relation: RelationState, tab: OverviewTab): boolean {
  return tab === "all" || tabForRelation(relation) === tab;
}

/**
 * Rows the operator has to look at before trusting the screen: an
 * unresolved duplicate, a relation whose native side could not be
 * confirmed, or a binding the viewer can no longer see.
 */
export function needsReview(item: GovernanceItem): boolean {
  if (item.relation === "conflict" || item.relation === "unverified") return true;
  if (item.relation === "not_visible") return true;
  return item.binding_health === "UNHEALTHY" || item.binding_health === "UNKNOWN";
}

/** Primary name for a row: both names are shown when they disagree. */
export function rowNames(item: GovernanceItem): {
  governanceName: string | null;
  nativeName: string | null;
  differs: boolean;
} {
  const governanceName = item.expert?.name ?? null;
  const nativeName = item.native?.name ?? null;
  return {
    governanceName,
    nativeName,
    differs: !!governanceName && !!nativeName && governanceName !== nativeName,
  };
}

/**
 * Counts stay separated per source and are never summed. An incomplete
 * source has no count at all — the caller renders "unverified" instead of
 * a number that would read as a total.
 */
export interface SourceCount {
  labelKey: string;
  count: number | null;
  complete: boolean;
  /** i18n key explaining *why* the count is missing, when it is. */
  reasonKey: string | null;
}

export function sourceCount(labelKey: string, status: SourceStatus): SourceCount {
  const complete = status.complete;
  return {
    labelKey,
    count: complete ? (status.visible_count ?? null) : null,
    complete,
    reasonKey: complete ? null : `governance.source.${status.state}`,
  };
}
