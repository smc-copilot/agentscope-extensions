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
  created_at: string;
  updated_at: string;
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

  listSubscriptionRequests: (expertId: string, signal?: AbortSignal) =>
    governanceRequest<SubscriptionRequest[]>(
      `/subscription-requests?expert_id=${encode(expertId)}`,
      { signal },
    ),

  approveSubscription: (requestId: string, comment = "") =>
    governanceRequest<SubscriptionRequest>(
      `/subscription-requests/${encode(requestId)}/approve`,
      { method: "POST", body: { comment } },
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
