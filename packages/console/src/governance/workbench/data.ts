import type { AgentFormValues } from "@/components/form/AgentFormFields";
import type { ExpertView } from "../api/types";
import type { Meta } from "./entry";

export const kinds = {
  SKILL: "技能",
  READONLY_ASSET: "只读资产",
  KNOWLEDGE: "知识库",
  MCP: "MCP",
  RUNTIME: "运行环境",
};
export type Kind = keyof typeof kinds;
export const labels = {
  audience: "服务对象",
  task: "首项任务",
  input: "输入材料",
  deliverable: "交付物",
  limits: "业务限制",
  scenario_ref: "场景编号",
  case_ref: "评测用例",
  reviewer_ref: "复核人",
};
export type Business = Record<keyof typeof labels, string>;
export interface Selection {
  kind: Kind;
  resource_ref: string;
  source: string;
  version: string;
  digest: string;
}
export type Entry = Selection & {
  runtime_profile?: Profile;
  name: string;
  description: string;
  tools: string[];
  allow_full: boolean;
  dependencies: string[];
};
export type Item = Selection & {
  item_id: string;
  required: boolean;
  depends_on: string[];
  sort_order: number;
  config: {
    tools?: string[];
    identity_mode?: "employee";
    scope?: "passages" | "full";
    access?: "read";
    purpose?: string;
    read_only?: true;
  };
};
export type Profile = {
  image_digest: string;
  dependency_lock_ref: string;
  mount_policy_ref: string;
  egress_policy_ref: string;
};
export type Body = Meta & {
  items: Item[];
  business: Business;
  runtime_profile: Profile | null;
  native: {
    system_prompt: string;
    chat_config: Omit<AgentFormValues, "identity">;
  };
};
export type Draft = {
  schema_version: 1;
  edit_version: number;
  source_token: string;
  body: Body;
  rebase_from?: string;
};
export type Model = { label: string; state: string };
export type View = {
  expert: ExpertView;
  owners?: { governance: string; native: string | null };
  capabilities?: Record<string, boolean>;
  native?: { agent_id: string; name?: string | null } | null;
  model: Model;
  source: Body;
  base_source?: Body;
  source_token: string;
  draft?: Draft;
  legacy_warning: boolean;
  actions: {
    edit: { allowed: boolean; reason_code?: string };
    debug_source?: { allowed: boolean; reason_code?: string | null };
  };
};
export type Check = {
  status: string;
  issues: {
    code: string;
    impact: string;
    path: string;
    next_action: string;
    item_id: string | null;
  }[];
};
export const keyOf = (s: Selection) =>
  JSON.stringify([s.kind, s.resource_ref, s.source, s.version, s.digest]);
export function defaultItem(e: Entry, order: number): Item {
  const { kind, version, resource_ref, source, digest } = e;
  return {
    kind,
    version,
    resource_ref,
    source,
    digest,
    item_id: crypto.randomUUID(),
    sort_order: order,
    required: true,
    depends_on: [],
    config:
      kind === "KNOWLEDGE"
        ? {
            purpose: "",
            scope: "passages",
            identity_mode: "employee",
            access: "read",
          }
        : kind === "MCP"
          ? { identity_mode: "employee", tools: [] }
          : kind === "READONLY_ASSET"
            ? { read_only: true }
            : {},
  };
}
export const allKinds = Object.keys(kinds) as Kind[];
export const businessKeys = Object.keys(labels) as (keyof Business)[];
export function emptyBody(): Body {
  return {
    name: "",
    category_id: null,
    folder_id: null,
    tag_ids: [],
    description: "",
    items: [],
    runtime_profile: null,
    business: Object.fromEntries(businessKeys.map((k) => [k, ""])) as Business,
    native: {
      system_prompt: "",
      chat_config: { context_config: {}, react_config: {}, invite_config: {} },
    },
  };
}
