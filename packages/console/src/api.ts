const API_BASE = import.meta.env.VITE_API_BASE ?? "";

export type BindingHealth = "HEALTHY" | "UNHEALTHY" | "UNKNOWN" | null;

export type Expert = {
  expert_id: string;
  agent_id: string;
  name: string;
  description: string;
  owner_id: string;
  status: string;
  category_id: string | null;
  folder_id: string | null;
  tag_ids: string[];
  created_at: string;
  updated_at: string;
  deleted_at?: string | null;
  binding_health?: BindingHealth;
  binding_healthy?: boolean | null;
  debug_url?: string | null;
};

export type TaxonomyItem = {
  id: string;
  name: string;
  category_id?: string | null;
};

export type MeProfile = {
  subject: string;
  roles: string[];
  display_name: string | null;
  dept_id?: string | null;
  actor_context?: "admin" | "runtime" | "unknown";
  can_manage_experts: boolean;
  can_approve?: boolean;
  auth_source?: string;
};

export type Permission =
  | "expert:discover"
  | "expert:invoke"
  | "expert:manage"
  | "expert:admin";

export type SubjectType = "employee" | "department" | "role";

export type GrantStatus = "active" | "revoked" | "expired" | "denied";

export type Grant = {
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
};

export type SubscriptionStatus =
  | "PENDING"
  | "APPROVED"
  | "REJECTED"
  | "CANCELLED";

export type SubscriptionRequest = {
  request_id: string;
  employee_id: string;
  expert_id: string;
  dept_id: string | null;
  reason: string;
  status: SubscriptionStatus;
  created_at: string;
  updated_at: string;
};

export type DecisionResult =
  | "ALLOW"
  | "DENY"
  | "NOT_FOUND"
  | "EXPIRED"
  | "REVOKED"
  | "INDETERMINATE";

export type AuthDecision = {
  result: DecisionResult;
  permission: Permission;
  expert_id: string;
  subject: string;
  reasons: string[];
  sources: string[];
};

export type ResourceItemBody = {
  item_id?: string;
  kind: string;
  resource_ref: string;
  source?: string;
  version?: string;
  digest?: string;
  required?: boolean;
  depends_on?: string[];
  config?: Record<string, unknown>;
  sort_order?: number;
};

export type ResourcePlanView = {
  expert_id: string;
  active_revision: number | null;
  active_plan_id: string | null;
  draft_revision: number | null;
  draft_plan_id: string | null;
  plan_digest: string | null;
  items: ResourceItemBody[];
  runtime_profile?: Record<string, string> | null;
};

export type ValidationIssue = {
  item_id?: string | null;
  code: string;
  message: string;
  severity?: string;
};

export type ValidatePlanResult = {
  valid: boolean;
  issues: ValidationIssue[];
  plan_digest?: string | null;
};

export type SessionAssemblyView = {
  assembly_id: string;
  session_id: string;
  workspace_id: string;
  expert_id: string;
  agent_id: string;
  employee_id: string;
  revision: number;
  plan_digest: string;
  state: string;
  attempt: number;
  items: Array<{
    item_id: string;
    resolved_ref: string;
    observed_digest: string;
    state: string;
    reason_code: string;
  }>;
  created_at: string;
  updated_at: string;
};

export type ExpertAuthzSummary = {
  expert_id: string;
  discover: AuthDecision;
  invoke: AuthDecision;
};

export type ExpertCatalogEntry = {
  expert_id: string;
  name: string;
  description: string;
  status: string;
  requestable: boolean;
  callable: boolean;
};

export type SessionBinding = {
  session_id: string;
  employee_id: string;
  expert_id: string;
  agent_id: string;
  status: string;
  created_at: string;
  updated_at: string;
};

export type ExpertListParams = {
  q?: string;
  category_id?: string;
  folder_id?: string;
  tag_id?: string;
  status?: string;
  include_archived?: boolean;
};

export class ApiError extends Error {
  status: number;
  body: string;

  constructor(status: number, body: string) {
    super(formatErrorMessage(status, body));
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

function formatErrorMessage(status: number, body: string): string {
  try {
    const parsed = JSON.parse(body) as {
      detail?: string | { message?: string; error_code?: string; reference_count?: number };
    };
    const detail = parsed.detail;
    if (typeof detail === "string") return detail;
    if (detail && typeof detail === "object") {
      const parts = [detail.message || body];
      if (detail.error_code) parts.push(`[${detail.error_code}]`);
      if (detail.reference_count != null) {
        parts.push(`引用数 ${detail.reference_count}`);
      }
      return parts.join(" ");
    }
  } catch {
    /* raw text */
  }
  return body || `HTTP ${status}`;
}

type UnauthorizedHandler = () => void;
let onUnauthorized: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null) {
  onUnauthorized = handler;
}

async function request<T>(
  path: string,
  token: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  // Console is always the Admin Actor chain (PRD-02 V1.1).
  headers.set("X-AS-Actor-Context", "admin");
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (response.status === 401 || response.status === 403) {
    onUnauthorized?.();
    const detail = await response.text();
    throw new ApiError(response.status, detail);
  }
  if (!response.ok) {
    const detail = await response.text();
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

function expertsQuery(params: ExpertListParams = {}): string {
  const qs = new URLSearchParams();
  if (params.q) qs.set("q", params.q);
  if (params.category_id) qs.set("category_id", params.category_id);
  if (params.folder_id) qs.set("folder_id", params.folder_id);
  if (params.tag_id) qs.set("tag_id", params.tag_id);
  if (params.status) qs.set("status", params.status);
  if (params.include_archived) qs.set("include_archived", "true");
  const text = qs.toString();
  return text ? `?${text}` : "";
}

export const api = {
  me: (token: string) => request<MeProfile>("/api/v1/auth/me", token),

  listCatalog: (token: string) =>
    request<ExpertCatalogEntry[]>("/api/v1/experts/catalog", token),

  getAuthzDecision: (token: string, expertId: string) =>
    request<ExpertAuthzSummary>(
      `/api/v1/authz/experts/${encodeURIComponent(expertId)}`,
      token,
    ),

  checkAuthz: (
    token: string,
    body: { expert_id: string; permission: Permission },
  ) =>
    request<AuthDecision>("/api/v1/authz/check", token, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  listGrants: (token: string, expertId: string) =>
    request<Grant[]>(
      `/api/v1/experts/${encodeURIComponent(expertId)}/grants`,
      token,
    ),

  createGrant: (
    token: string,
    expertId: string,
    body: {
      subject_type: SubjectType;
      subject_id: string;
      permission: Permission;
      reason?: string | null;
      valid_from?: string | null;
      valid_until?: string | null;
    },
  ) =>
    request<Grant>(
      `/api/v1/experts/${encodeURIComponent(expertId)}/grants`,
      token,
      { method: "POST", body: JSON.stringify(body) },
    ),

  revokeGrant: (token: string, grantId: string) =>
    request<void>(`/api/v1/grants/${encodeURIComponent(grantId)}`, token, {
      method: "DELETE",
    }),

  listSubscriptionRequests: (
    token: string,
    params?: { expert_id?: string; status?: SubscriptionStatus },
  ) => {
    const qs = new URLSearchParams();
    if (params?.expert_id) qs.set("expert_id", params.expert_id);
    if (params?.status) qs.set("status", params.status);
    const text = qs.toString();
    return request<SubscriptionRequest[]>(
      `/api/v1/subscription-requests${text ? `?${text}` : ""}`,
      token,
    );
  },

  createSubscriptionRequest: (
    token: string,
    body: { expert_id: string; reason?: string },
  ) =>
    request<SubscriptionRequest>("/api/v1/subscription-requests", token, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  approveSubscription: (
    token: string,
    requestId: string,
    comment = "",
  ) =>
    request<SubscriptionRequest>(
      `/api/v1/subscription-requests/${encodeURIComponent(requestId)}/approve`,
      token,
      { method: "POST", body: JSON.stringify({ comment }) },
    ),

  rejectSubscription: (token: string, requestId: string, comment = "") =>
    request<SubscriptionRequest>(
      `/api/v1/subscription-requests/${encodeURIComponent(requestId)}/reject`,
      token,
      { method: "POST", body: JSON.stringify({ comment }) },
    ),

  cancelSubscription: (token: string, requestId: string) =>
    request<SubscriptionRequest>(
      `/api/v1/subscription-requests/${encodeURIComponent(requestId)}/cancel`,
      token,
      { method: "POST" },
    ),

  createSessionBinding: (
    token: string,
    body: { expert_id: string; agent_id: string },
  ) =>
    request<SessionBinding>("/api/v1/sessions/bindings", token, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  authorizeSession: (token: string, sessionId: string) =>
    request<SessionBinding>(
      `/api/v1/sessions/${encodeURIComponent(sessionId)}/authorize`,
      token,
      { method: "POST" },
    ),
  listExperts: (token: string, params: ExpertListParams = {}) =>
    request<Expert[]>(`/api/v1/experts${expertsQuery(params)}`, token),
  getExpert: (token: string, id: string, includeArchived = false) => {
    const qs = includeArchived ? "?include_archived=true" : "";
    return request<Expert>(`/api/v1/experts/${id}${qs}`, token);
  },
  createExpert: (
    token: string,
    body: {
      name: string;
      description?: string;
      mode: "create_agent" | "bind_existing";
      agent_id?: string;
      category_id?: string;
      folder_id?: string;
      tag_ids?: string[];
      system_prompt?: string;
    },
  ) =>
    request<Expert>("/api/v1/experts", token, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateExpert: (
    token: string,
    id: string,
    body: {
      name?: string;
      description?: string;
      status?: string;
      category_id?: string | null;
      folder_id?: string | null;
      tag_ids?: string[];
    },
  ) =>
    request<Expert>(`/api/v1/experts/${id}`, token, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  archiveExpert: (token: string, id: string) =>
    request<Expert>(`/api/v1/experts/${id}`, token, { method: "DELETE" }),
  listCategories: (token: string) =>
    request<TaxonomyItem[]>("/api/v1/taxonomies/categories", token),
  createCategory: (token: string, name: string) =>
    request<TaxonomyItem>("/api/v1/taxonomies/categories", token, {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  deleteCategory: (token: string, id: string) =>
    request<void>(`/api/v1/taxonomies/categories/${id}`, token, {
      method: "DELETE",
    }),
  listFolders: (token: string) =>
    request<TaxonomyItem[]>("/api/v1/taxonomies/folders", token),
  createFolder: (token: string, name: string, category_id?: string) =>
    request<TaxonomyItem>("/api/v1/taxonomies/folders", token, {
      method: "POST",
      body: JSON.stringify({ name, category_id }),
    }),
  deleteFolder: (token: string, id: string) =>
    request<void>(`/api/v1/taxonomies/folders/${id}`, token, {
      method: "DELETE",
    }),
  listTags: (token: string) =>
    request<TaxonomyItem[]>("/api/v1/taxonomies/tags", token),
  createTag: (token: string, name: string) =>
    request<TaxonomyItem>("/api/v1/taxonomies/tags", token, {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  deleteTag: (token: string, id: string) =>
    request<void>(`/api/v1/taxonomies/tags/${id}`, token, { method: "DELETE" }),
  getExpertResources: (token: string, expertId: string) =>
    request<ResourcePlanView>(`/api/v1/experts/${expertId}/resources`, token),
  saveResourceDraft: (
    token: string,
    expertId: string,
    body: { base_revision: number; items: unknown[]; runtime_profile?: unknown },
  ) =>
    request<ResourcePlanView>(`/api/v1/experts/${expertId}/resources/draft`, token, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  validateResourcePlan: (token: string, expertId: string) =>
    request<ValidatePlanResult>(
      `/api/v1/experts/${expertId}/resources/validate`,
      token,
      { method: "POST", body: "{}" },
    ),
  activateResourcePlan: (token: string, expertId: string, planDigest: string) =>
    request<ResourcePlanView>(
      `/api/v1/experts/${expertId}/resources/activate`,
      token,
      { method: "POST", body: JSON.stringify({ plan_digest: planDigest }) },
    ),
  listExpertAssemblies: (token: string, expertId: string) =>
    request<SessionAssemblyView[]>(`/api/v1/experts/${expertId}/assemblies`, token),
};
