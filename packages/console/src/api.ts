const API_BASE = import.meta.env.VITE_API_BASE ?? "";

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
  binding_healthy?: boolean | null;
  debug_url?: string | null;
};

export type TaxonomyItem = {
  id: string;
  name: string;
  category_id?: string | null;
};

async function request<T>(
  path: string,
  token: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || response.statusText);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export const api = {
  me: (token: string) =>
    request<{
      subject: string;
      roles: string[];
      display_name: string | null;
      can_manage_experts: boolean;
      auth_source?: string;
    }>("/api/v1/auth/me", token),
  listExperts: (token: string, q?: string) => {
    const qs = q ? `?q=${encodeURIComponent(q)}` : "";
    return request<Expert[]>(`/api/v1/experts${qs}`, token);
  },
  getExpert: (token: string, id: string) =>
    request<Expert>(`/api/v1/experts/${id}`, token),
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
};
