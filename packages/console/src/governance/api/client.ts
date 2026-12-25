import type {
  ApiErrorDetail,
  BindExistingRequest,
  Category,
  ExpertView,
  Folder,
  MeResponse,
  OverviewQuery,
  OverviewResponse,
  Tag,
  TaxonomySnapshot,
  UpdateExpertRequest,
} from "./types";

/**
 * Same-origin calls to the Extension API. Identity comes from the session
 * the trusted management entry already established: the gateway verifies it
 * and forwards the proof, so the browser never holds or sends a bearer
 * token. The only header we add is the actor-context discriminator, which
 * selects the Console management chain over the runtime employee chain —
 * it is a routing hint, not a credential.
 */

const API_PREFIX = "/api/v1";

/** Console is always the Admin Actor chain (PRD-02 V1.1). */
const ACTOR_CONTEXT_HEADER = "X-AS-Actor-Context";

export class ApiError extends Error {
  readonly status: number;
  readonly detail: ApiErrorDetail;

  constructor(status: number, detail: ApiErrorDetail) {
    super(detail.message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }

  get errorCode(): string | undefined {
    return this.detail.error_code;
  }

  get isUnauthenticated(): boolean {
    return this.status === 401;
  }

  get isForbidden(): boolean {
    return this.status === 403;
  }

  get isConflict(): boolean {
    return this.status === 409;
  }
}

/** `ErrorResponse.detail` is either a bare string or the structured object. */
function parseDetail(status: number, raw: string): ApiErrorDetail {
  try {
    const parsed = JSON.parse(raw) as { detail?: unknown };
    const detail = parsed.detail;
    if (typeof detail === "string" && detail) {
      return { message: detail };
    }
    if (detail && typeof detail === "object") {
      const record = detail as Record<string, unknown>;
      return {
        ...record,
        message:
          typeof record.message === "string" && record.message
            ? record.message
            : `HTTP ${status}`,
      } as ApiErrorDetail;
    }
  } catch {
    /* not JSON — fall through to the raw body */
  }
  return { message: raw || `HTTP ${status}` };
}

export interface RequestOptions {
  idempotencyKey?: string;
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers = new Headers({ [ACTOR_CONTEXT_HEADER]: "admin" });
  if (options.idempotencyKey) headers.set("Idempotency-Key", options.idempotencyKey);
  const hasBody = options.body !== undefined;
  if (hasBody) headers.set("Content-Type", "application/json");

  const response = await fetch(`${API_PREFIX}${path}`, {
    method: options.method ?? "GET",
    credentials: "include",
    headers,
    body: hasBody ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
  });

  if (!response.ok) {
    throw new ApiError(response.status, parseDetail(response.status, await response.text()));
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function overviewSearch(query: OverviewQuery): string {
  const params = new URLSearchParams();
  const put = (key: string, value: string | undefined) => {
    if (value) params.set(key, value);
  };
  put("q", query.q);
  put("category_id", query.category_id);
  put("folder_id", query.folder_id);
  put("tag_id", query.tag_id);
  put("owner_id", query.owner_id);
  put("status", query.status);
  put("relation", query.relation);
  if (query.include_archived) params.set("include_archived", "true");
  if (query.has_workbench_draft !== undefined) {
    params.set("has_workbench_draft", query.has_workbench_draft ? "true" : "false");
  }
  if (query.page && query.page > 1) params.set("page", String(query.page));
  if (query.page_size) params.set("page_size", String(query.page_size));
  const text = params.toString();
  return text ? `?${text}` : "";
}

const encode = encodeURIComponent;

export const governanceApi = {
  me: (signal?: AbortSignal) => request<MeResponse>("/auth/me", { signal }),

  /** `need_review` is filtered client-side — the server has no such param. */
  overview: (query: OverviewQuery, signal?: AbortSignal) =>
    request<OverviewResponse>(
      `/expert-governance/overview${overviewSearch(query)}`,
      { signal },
    ),

  getExpert: (expertId: string, includeArchived = false, signal?: AbortSignal) =>
    request<ExpertView>(
      `/experts/${encode(expertId)}${includeArchived ? "?include_archived=true" : ""}`,
      { signal },
    ),

  bindExisting: (body: BindExistingRequest, signal?: AbortSignal) =>
    request<ExpertView>("/experts", { method: "POST", body, signal }),

  updateExpert: (expertId: string, body: UpdateExpertRequest, signal?: AbortSignal) =>
    request<ExpertView>(`/experts/${encode(expertId)}`, {
      method: "PATCH",
      body,
      signal,
    }),

  /** Soft archive: the governance relation only, never the native Agent. */
  archiveExpert: (expertId: string, signal?: AbortSignal) =>
    request<ExpertView>(`/experts/${encode(expertId)}`, { method: "DELETE", signal }),

  taxonomy: async (signal?: AbortSignal): Promise<TaxonomySnapshot> => {
    const [categories, folders, tags] = await Promise.all([
      request<Category[]>("/taxonomies/categories", { signal }),
      request<Folder[]>("/taxonomies/folders", { signal }),
      request<Tag[]>("/taxonomies/tags", { signal }),
    ]);
    return { categories, folders, tags };
  },

  createCategory: (name: string) =>
    request<Category>("/taxonomies/categories", { method: "POST", body: { name } }),
  deleteCategory: (id: string) =>
    request<void>(`/taxonomies/categories/${encode(id)}`, { method: "DELETE" }),

  createFolder: (name: string, categoryId: string | null) =>
    request<Folder>("/taxonomies/folders", {
      method: "POST",
      body: { name, category_id: categoryId },
    }),
  deleteFolder: (id: string) =>
    request<void>(`/taxonomies/folders/${encode(id)}`, { method: "DELETE" }),

  createTag: (name: string) =>
    request<Tag>("/taxonomies/tags", { method: "POST", body: { name } }),
  deleteTag: (id: string) =>
    request<void>(`/taxonomies/tags/${encode(id)}`, { method: "DELETE" }),
};

export { request as governanceRequest };
