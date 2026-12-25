import type { CreateAgentRequest } from "@/api";
import { ApiError as NativeApiError } from "@/api/client";
import { agentApi } from "@/api/agent";
import { ApiError, request } from "../api/client";
import type { ExpertView } from "../api/types";
import type { ExpertMetadataValues } from "../lib/bindForm";

export const intentPath = "/expert-governance/create-intents";
export const path = (id: string) => "/experts/" + encodeURIComponent(id);
export type Meta = ReturnType<typeof metadata>;
export function metadata(v: ExpertMetadataValues) {
  return {
    name: v.name.trim(),
    description: v.description.trim(),
    category_id: v.categoryId,
    folder_id: v.folderId,
    tag_ids: v.tagIds,
  };
}
export type Intent = {
  op: string;
  meta: Meta;
  phase: "PREPARED" | "IDENTIFIED" | "DISPATCHED" | "BOUND" | "REJECTED";
  agent_id?: string;
  expert_id?: string;
  created_at: string;
};
export function post<T>(endpoint: string, body: unknown) {
  return request<T>(endpoint, { method: "POST", body });
}
export function bind(meta: Meta, agent_id: string, op?: string) {
  return post<ExpertView>("/expert-governance/bindings", {
    meta,
    agent_id,
    op,
  });
}
export function explain(e: unknown) {
  if (e instanceof ApiError && e.errorCode === "INVALID_INPUT") {
    const field = (e.detail as { field?: string }).field;
    return "请检查字段格式、权限范围或是否包含敏感内容 " + (field ?? "");
  }
  return e instanceof ApiError
    ? (e.errorCode ?? "HTTP " + e.status)
    : e instanceof Error
      ? e.message
      : "请求未完成";
}
// Never put the prompt or the complete form into an intent, location or browser storage.
export class RejectedCreate extends Error {}
export async function createOnce(
  op: string,
  meta: Meta,
  native: CreateAgentRequest,
  live: () => boolean,
) {
  if (
    /(?:bearer\s+[\w.-]+|(?:api[_-]?key|password|token|authorization|secret)\s*[:=]\s*\S+|:\/\/[^\s/]+@|-----BEGIN [A-Z ]*PRIVATE KEY-----|\bsk-[a-zA-Z0-9_-]{16,})/i.test(
      JSON.stringify(native),
    )
  )
    throw new Error("请移除配置中疑似凭据的内容。");
  const bytes = new TextEncoder().encode(JSON.stringify({ meta, native }));
  const intent_hash = Array.from(
    new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
    (n) => n.toString(16).padStart(2, "0"),
  ).join("");
  const intent = await post<Intent>(intentPath, { op, meta, intent_hash });
  const base = intentPath + "/" + op;
  if (intent.phase === "BOUND" && intent.expert_id) return intent.expert_id;
  if (intent.phase === "IDENTIFIED" && intent.agent_id)
    return (await bind(meta, intent.agent_id, op)).expert_id;
  if (
    !live() ||
    !(await post<{ dispatch: boolean }>(base + "/claim", { intent_hash }))
      .dispatch ||
    !live()
  )
    throw new Error("未获得创建权。请回专家列表核对待办，不要重新创建。");
  // A timeout, an unknown status and an empty response are all uncertain.
  let agent_id: string;
  try {
    const created = await agentApi.create(native, { silent: true });
    agent_id = created.agent_id;
    if (!agent_id) throw new Error();
  } catch (err) {
    if (live() && err instanceof NativeApiError && err.status === 422) {
      await post(base + "/result", { rejected_422: true });
      throw new RejectedCreate(
        "原生表单校验未通过，请检查上下文比例和邀请说明后重新提交。",
      );
    }
    throw new Error("原生创建结果待核对。请回到待办，查证后纳管已有 Agent。");
  }
  if (!live()) throw new Error("当前身份已变更，请核对待办。");
  await post(base + "/result", { agent_id });
  if (!live()) throw new Error("请从待办继续关联。");
  return (await bind(meta, agent_id, op)).expert_id;
}
