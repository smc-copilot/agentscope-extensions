/**
 * Mirrors `packages/python/.../experts/models.py` and the
 * `expert-api-v1.yaml` contract. Nullable fields stay nullable here: a
 * missing native record, a refused list and an empty list are three
 * different answers and the UI has to be able to tell them apart.
 */

export type ExpertStatus = "draft" | "active" | "archived";

export type BindingHealth = "HEALTHY" | "UNHEALTHY" | "UNKNOWN";

export type RelationState =
  | "unmanaged"
  | "managed"
  | "archived"
  | "restricted"
  | "not_visible"
  | "unverified"
  | "conflict";

export type SourceState =
  | "ok"
  | "unmapped"
  | "forbidden"
  | "unavailable"
  | "invalid"
  | "partial";

export interface SourceStatus {
  state: SourceState;
  complete: boolean;
  /** Null whenever the source is incomplete — never a guessed count. */
  visible_count?: number | null;
}

/** Disclosable projection of one native list record. Never prompts or tools. */
export interface NativeSummary {
  agent_id: string;
  name?: string | null;
  source?: string | null;
  user_id?: string | null;
  /** Native edit right only; never sufficient to bind. */
  editable?: boolean | null;
}

export interface ExpertSummary {
  expert_id: string;
  name: string;
  description: string;
  owner_id: string;
  status: ExpertStatus;
  category_id?: string | null;
  folder_id?: string | null;
  tag_ids: string[];
  updated_at: string;
}

export interface RowCapabilities {
  can_bind?: boolean;
  can_edit_native?: boolean;
  can_edit_metadata?: boolean;
  can_debug?: boolean;
  can_archive?: boolean;
  can_view_authorizations?: boolean;
  can_view_subscriptions?: boolean;
  can_view_resources?: boolean;
}

export interface GlobalCapabilities {
  can_create_expert?: boolean;
  can_bind_existing?: boolean;
  can_manage_taxonomy?: boolean;
}

export interface GovernanceItem {
  agent_id?: string | null;
  relation: RelationState;
  binding_health?: BindingHealth | null;
  /**
   * SHARED_READ_ONLY, OUT_OF_SCOPE_BINDING, BINDING_CONFLICT,
   * NATIVE_IDENTITY_UNMAPPED, NATIVE_FORBIDDEN, NATIVE_UNAVAILABLE,
   * NATIVE_INVALID, NATIVE_PARTIAL, NATIVE_NOT_VISIBLE.
   */
  reason_code?: string | null;
  native?: NativeSummary | null;
  expert?: ExpertSummary | null;
  capabilities: RowCapabilities;
}

export interface OverviewResponse {
  native: SourceStatus;
  governance: SourceStatus;
  items: GovernanceItem[];
  page: number;
  page_size: number;
  /** Null when either source is incomplete — never a guess. */
  total?: number | null;
  capabilities: GlobalCapabilities;
}

/**
 * `need_review` has no server-side counterpart: the backend answers with
 * `binding_health` / `reason_code` per row, so the flag is applied by the
 * client after the response arrives (see `lib/review.ts`). Every other key
 * maps one-to-one onto a documented query parameter.
 */
export interface OverviewQuery {
  q?: string;
  category_id?: string;
  folder_id?: string;
  tag_id?: string;
  owner_id?: string;
  status?: ExpertStatus;
  relation?: RelationState;
  include_archived?: boolean;
  has_workbench_draft?: boolean;
  need_review?: boolean;
  page?: number;
  page_size?: number;
}

export interface ExpertView {
  expert_id: string;
  agent_id: string;
  name: string;
  description: string;
  owner_id: string;
  status: ExpertStatus;
  category_id?: string | null;
  folder_id?: string | null;
  tag_ids: string[];
  created_at: string;
  updated_at: string;
  deleted_at?: string | null;
  native_owner_id?: string | null;
  binding_health?: BindingHealth | null;
  binding_healthy?: boolean | null;
  reason_code?: string | null;
  debug_url?: string | null;
}

export interface BindExistingRequest {
  name: string;
  description?: string;
  mode: "bind_existing";
  agent_id: string;
  status?: ExpertStatus;
  category_id?: string | null;
  folder_id?: string | null;
  tag_ids?: string[];
}

export interface UpdateExpertRequest {
  name?: string;
  description?: string;
  status?: ExpertStatus;
  category_id?: string | null;
  folder_id?: string | null;
  tag_ids?: string[];
}

export interface Category {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
}

export interface Folder {
  id: string;
  name: string;
  category_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface Tag {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
}

export interface TaxonomySnapshot {
  categories: Category[];
  folders: Folder[];
  tags: Tag[];
}

export type ActorContext = "admin" | "runtime" | "unknown";

export interface MeResponse {
  subject: string;
  roles: string[];
  display_name: string | null;
  dept_id?: string | null;
  actor_context: ActorContext;
  can_manage_experts: boolean;
  can_approve?: boolean;
  auth_source?: string;
  member_status?: string;
  platform_roles?: string[];
  mapping_status?: string;
  member_version?: number | null;
  member_gate?: "on" | "off";
  role_source?: string;
  username?: string | null;
  password_configured?: boolean;
  password_changed_at?: string | null;
  native_user_id?: string | null;
  native_mapping?: string;
}

/** Structured half of `ErrorResponse.detail`; strings are normalised into it. */
export interface ApiErrorDetail {
  message: string;
  error_code?: string;
  agent_id?: string;
  expert_id?: string;
  recovery?: string;
  orphan_record_id?: string;
  reference_count?: number;
}
