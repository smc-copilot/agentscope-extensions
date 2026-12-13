import { governanceRequest } from "./client";

/**
 * Authorization, subscription and runtime-resource reads for the expert
 * detail sub-pages. These modules already exist server-side; the governance
 * pages only preselect the expert and show what the server answers for it.
 */

export type Permission =
  | "expert:discover"
  | "expert:invoke"
  | "expert:manage"
  | "expert:admin";

export type SubjectType = "employee" | "department" | "role";

export type GrantStatus = "active" | "revoked" | "expired" | "denied";

export interface Grant {
  grant_id: string;
  subject_type: SubjectType;
  subject_id: string;
  expert_id: string;
  permission: Permission;
  status: GrantStatus;
  valid_from: string | null;
  valid_until: string | null;
  created_by: string | null;
  reason: string | null;
  created_at: string;
  updated_at: string;
}

export type SubscriptionStatus = "PENDING" | "APPROVED" | "REJECTED" | "CANCELLED";

export interface SubscriptionRequest {
  request_id: string;
  employee_id: string;
  expert_id: string;
  dept_id: string | null;
  reason: string;
  status: SubscriptionStatus;
  requested_permissions?: Permission[];
  approved_permissions?: Permission[] | null;
  expires_at?: string | null;
  valid_until?: string | null;
  created_at: string;
  updated_at: string;
}

export interface SubjectCandidate {
  subject_type: SubjectType | string;
  subject_id: string;
  display_name: string | null;
  status: string | null;
  selectable: boolean;
  dept_id: string | null;
  member_status?: string | null;
  mapping_status?: string | null;
  already_member?: boolean;
}

export interface SubjectPage {
  items: SubjectCandidate[];
  page: number;
  page_size: number;
  total: number;
}

export interface EffectivePermission {
  permission: string;
  result: string;
  sources: string[];
  valid_until: string | null;
  reason: string | null;
}

export interface EffectiveAccess {
  expert_id: string;
  employee_id: string;
  discover: EffectivePermission;
  invoke: EffectivePermission;
}

export interface RevokePreview {
  grant_id: string;
  expert_id: string;
  discover: { would_allow: boolean; result: string; sources: string[]; reason: string | null };
  invoke: { would_allow: boolean; result: string; sources: string[]; reason: string | null };
}

export interface ResourceItem {
  item_id?: string;
  kind: string;
  resource_ref: string;
  source?: string;
  version?: string;
  required?: boolean;
  sort_order?: number;
}

export interface ResourcePlanView {
  expert_id: string;
  active_revision: number | null;
  active_plan_id: string | null;
  draft_revision: number | null;
  draft_plan_id: string | null;
  plan_digest: string | null;
  items: ResourceItem[];
}

export interface SessionAssemblyView {
  assembly_id: string;
  session_id: string;
  expert_id: string;
  agent_id: string;
  revision: number;
  plan_digest: string;
  state: string;
  created_at: string;
}

const encode = encodeURIComponent;

export const downstreamApi = {
  listGrants: (expertId: string, signal?: AbortSignal) =>
    governanceRequest<Grant[]>(`/experts/${encode(expertId)}/grants`, { signal }),

  revokeGrant: (grantId: string) =>
    governanceRequest<void>(`/grants/${encode(grantId)}`, { method: "DELETE" }),

  createGrant: (
    expertId: string,
    body: {
      subject_type: SubjectType;
      subject_id: string;
      permission: Permission;
      reason?: string;
      valid_from?: string;
      valid_until?: string;
      effect?: "allow" | "deny";
    },
  ) =>
    governanceRequest<Grant>(`/experts/${encode(expertId)}/grants`, {
      method: "POST",
      body,
    }),

  searchSubjects: (
    query: {
      expertId?: string;
      subjectType?: SubjectType;
      q?: string;
      page?: number;
      purpose?: string;
    },
    signal?: AbortSignal,
  ) => {
    const params = new URLSearchParams();
    if (query.expertId) params.set("expert_id", query.expertId);
    if (query.subjectType) params.set("subject_type", query.subjectType);
    if (query.q) params.set("q", query.q);
    if (query.purpose) params.set("purpose", query.purpose);
    if (query.page) params.set("page", String(query.page));
    return governanceRequest<SubjectPage>(
      `/expert-governance/subjects?${params.toString()}`,
      { signal },
    );
  },

  effectiveAccess: (expertId: string, employeeId: string, signal?: AbortSignal) =>
    governanceRequest<EffectiveAccess>(
      `/expert-governance/experts/${encode(expertId)}/effective-access?employee_id=${encode(employeeId)}`,
      { signal },
    ),

  revokePreview: (grantId: string, signal?: AbortSignal) =>
    governanceRequest<RevokePreview>(`/grants/${encode(grantId)}/revoke-preview`, {
      signal,
    }),

  listSubscriptionRequests: (expertId: string, signal?: AbortSignal) =>
    governanceRequest<SubscriptionRequest[]>(
      `/subscription-requests?expert_id=${encode(expertId)}`,
      { signal },
    ),

  listApprovalQueue: (signal?: AbortSignal) =>
    governanceRequest<SubscriptionRequest[]>("/subscription-requests", { signal }),

  approveSubscription: (
    requestId: string,
    body: { comment?: string; permissions?: Permission[]; valid_until?: string } = {},
  ) =>
    governanceRequest<SubscriptionRequest>(
      `/subscription-requests/${encode(requestId)}/approve`,
      { method: "POST", body },
    ),

  rejectSubscription: (requestId: string, comment = "") =>
    governanceRequest<SubscriptionRequest>(
      `/subscription-requests/${encode(requestId)}/reject`,
      { method: "POST", body: { comment } },
    ),

  getResourcePlan: (expertId: string, signal?: AbortSignal) =>
    governanceRequest<ResourcePlanView>(`/experts/${encode(expertId)}/resources`, {
      signal,
    }),

  listAssemblies: (expertId: string, signal?: AbortSignal) =>
    governanceRequest<SessionAssemblyView[]>(
      `/experts/${encode(expertId)}/assemblies`,
      { signal },
    ),
};
