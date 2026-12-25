import { useQueryClient } from "@tanstack/react-query";
import { Textarea } from "@/components/ui/textarea";
import { Resources } from "./Resources";
import {
  businessKeys,
  labels,
  emptyBody,
  type Body,
  type Model,
  type Check,
  type View,
  type Draft,
} from "./data";
import { RejectedCreate, post } from "./entry";
import { useRef, useState, useEffect } from "react";
import {
  useNavigate,
  useParams,
  useLocation,
  useBlocker,
} from "react-router-dom";
import type { ChatConfigInput } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  AgentFormFields,
  defaultAgentFormValues,
} from "@/components/form/AgentFormFields";
import { useAgentSchema } from "@/hooks/useAgentSchema";
import { useAdminSession } from "../session/AdminSession";
import { useTaxonomy } from "../hooks/useTaxonomy";
import { useOverview } from "../hooks/useOverview";
import { bindableAgentIds } from "../lib/capabilities";
import { ExpertMetadataForm } from "../components/ExpertMetadataForm";
import { emptyMetadata, validateMetadata, hasErrors } from "../lib/bindForm";
import { ApiError, request } from "../api/client";

import {
  bind,
  metadata,
  createOnce,
  path,
  explain,
  type Intent,
} from "./entry";

type Mode = "new" | "adopt" | "edit";
export function WorkbenchPage({ mode }: { mode: Mode }) {
  const { me } = useAdminSession();
  const { expertId = "" } = useParams();
  return (
    <Editor
      key={JSON.stringify([me.subject, mode, expertId])}
      mode={mode}
      id={expertId}
      owner={me.display_name ?? me.subject}
    />
  );
}
export function Choices({
  select,
}: {
  select: (id: string, name: string) => void;
}) {
  const [q, search] = useState("");
  const [page, go] = useState(1);
  const { data, error, isFetching } = useOverview({
    relation: "unmanaged",
    q,
    page,
    page_size: 20,
  });
  const ids = bindableAgentIds(data);
  return (
    <section className="space-y-2 rounded-xl border p-4">
      <Input
        value={q}
        placeholder="搜索可纳管的 Agent"
        onChange={(e) => {
          go(1);
          search(e.target.value);
        }}
      />
      {error
        ? "候选读取失败"
        : isFetching
          ? "读取中…"
          : data?.items.map((r) =>
              r.native && ids.has(r.native.agent_id) ? (
                <Button
                  key={r.native.agent_id}
                  variant="outline"
                  onClick={() =>
                    select(r.native!.agent_id, r.native!.name ?? "")
                  }
                >
                  {r.native.name} · {r.native.agent_id}
                </Button>
              ) : null,
            )}
      {!isFetching && !ids.size && "当前页没有可纳管对象"}
      <div className="flex gap-2">
        <Button
          variant="ghost"
          disabled={page === 1}
          onClick={() => go(page - 1)}
        >
          上一页
        </Button>
        <Button
          variant="ghost"
          disabled={data?.items.length !== 20}
          onClick={() => go(page + 1)}
        >
          下一页
        </Button>
      </div>
    </section>
  );
}
const getView = (id: string) => request<View>(path(id) + "/workbench");
type Merge = { base: Body; latest: View; target: Body; drift: boolean };
const fields: Record<keyof Body, string> = {
  name: "名称",
  description: "描述",
  folder_id: "文件夹",
  category_id: "分类",
  tag_ids: "标签",
  business: "业务任务",
  native: "原生配置",
  items: "能力清单",
  runtime_profile: "环境",
};
const keys = Object.keys(fields) as (keyof Body)[];
function Editor({
  mode,
  id,
  owner,
}: {
  mode: Mode;
  id: string;
  owner: string;
}) {
  const navigate = useNavigate(),
    location = useLocation();
  const query = useQueryClient();
  const { schema, error: schemaError } = useAgentSchema();
  const { data: taxonomy } = useTaxonomy();
  const resume = location.state?.resume as Intent | undefined;
  const [agent, pick] = useState<string>(
    mode === "adopt" ? (location.state?.agentId ?? "") : "",
  );
  const [model, setModel] = useState<Model>();
  const [view, setView] = useState<View>();
  const [bound, setBound] = useState(id);
  const [body, set] = useState<Body>(() => ({
    ...emptyBody(),
    ...resume?.meta,
  }));
  const [ready, init] = useState(false);
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const [dirty, mark] = useState(false);
  const [raw, toggle] = useState(false);
  const [single, layout] = useState(false);
  const [check, report] = useState<Check>();
  const [merge, conflict] = useState<Merge>();
  const [choices, choose] = useState<Record<string, "local" | "remote">>({});
  const [rebased, rebase] = useState<string>();
  const [refused, deny] = useState(false);
  const op = useRef<string | undefined>(resume?.op);
  const retry = useRef<{ key: string; data: Draft } | null>(null);
  const live = useRef(true),
    leaving = useRef(false),
    lock = useRef(false);
  const blocker = useBlocker(() => !leaving.current && (dirty || busy));
  useEffect(() => {
    if (blocker.state === "blocked") {
      if (!busy && confirm("放弃未保存的修改并离开？")) blocker.proceed();
      else blocker.reset();
    }
  }, [blocker, busy]);
  useEffect(() => {
    const protect = (e: BeforeUnloadEvent) => {
      if (dirty || busy) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    const reset = () => report(undefined);
    window.addEventListener("beforeunload", protect);
    window.addEventListener("focus", reset);
    return () => {
      window.removeEventListener("beforeunload", protect);
      window.removeEventListener("focus", reset);
    };
  }, [dirty, busy]);
  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
    };
  }, []);
  function handle(e: unknown) {
    if (e instanceof RejectedCreate) op.current = undefined;
    if (e instanceof ApiError && [401, 403, 404].includes(e.status)) {
      deny(true);
      set(emptyBody());
      setView(undefined);
      retry.current = null;
      mark(false);
      return;
    }
    fail(explain(e));
  }
  useEffect(() => {
    let here = true;
    if (mode === "edit") {
      getView(id)
        .then((r) => {
          if (!here) return;
          setView(r);
          setModel(r.model);
          if (!r.draft) {
            fail(
              r.actions.edit.reason_code ??
                "无法获取来源，请检查原生访问权限。",
            );
            return;
          }
          set(r.draft.body);
          init(true);
        })
        .catch((e) => {
          if (here) handle(e);
        });
    } else {
      request<{ model: Model }>("/expert-governance/workbench/defaults")
        .then((r) => {
          if (here) setModel(r.model);
        })
        .catch((e) => {
          if (here) handle(e);
        });
    }
    return () => {
      here = false;
    };
  }, [id, mode]);
  useEffect(() => {
    if (mode === "edit" || ready || !schema) return;
    const { identity, ...chat_config } = defaultAgentFormValues(schema);
    if (mode === "new")
      set((prev) => ({
        ...prev,
        native: {
          system_prompt: String(identity.system_prompt ?? ""),
          chat_config,
        },
      }));
    init(true);
  }, [mode, ready, schema]);
  const v = {
    ...emptyMetadata(body.name),
    description: body.description,
    categoryId: body.category_id,
    folderId: body.folder_id,
    tagIds: body.tag_ids,
  };
  const errors = validateMetadata(v, {
    folderCategory: Object.fromEntries(
      (taxonomy?.folders ?? []).map((f) => [f.id, f.category_id ?? null]),
    ),
  });
  const mismatch =
    !!view?.draft && view.source_token !== view.draft.source_token && !rebased;
  const disabled =
    busy || !ready || !!merge || (!!view && !view.actions.edit.allowed);
  function patch(delta: Partial<Body>) {
    set((b) => ({ ...b, ...delta }));
    mark(true);
    report(undefined);
    fail("");
  }
  function mergeWith(latest: View) {
    if (!latest.draft) {
      fail("来源不可读取，已保留未保存的内容。");
      return;
    }
    const drift = latest.draft.source_token !== latest.source_token;
    if (drift && view?.draft?.edit_version !== latest.draft.edit_version) {
      fail("来源和编辑版本均已变化，请保留本地副本后重新打开，再人工核对。");
      return;
    }
    choose({});
    conflict({
      base: drift
        ? (latest.base_source ?? latest.source)
        : (view?.draft?.body ?? latest.source),
      latest,
      target: drift ? latest.source : latest.draft.body,
      drift,
    });
  }
  function useMerge() {
    if (!merge || !merge.latest.draft) return;
    const next = { ...body };
    for (const k of keys)
      if (choices[k] === "remote")
        Object.assign(next, { [k]: merge.target[k] });
    rebase(merge.drift ? merge.latest.draft.source_token : undefined);
    setView(merge.latest);
    set(next);
    mark(true);
    conflict(undefined);
    retry.current = null;
    fail("");
    report(undefined);
  }
  async function save() {
    if (lock.current || disabled || mismatch || hasErrors(errors)) return;
    lock.current = true;
    wait(true);
    fail("");
    report(undefined);
    let target = bound;
    try {
      const meta = metadata(v);
      if (!target) {
        if (
          !confirm(
            mode === "new"
              ? "将创建原生 Agent、纳管并保存工作台草稿。确认继续？"
              : "仅纳管所选 Agent 并保存草稿，不修改原生配置。确认继续？",
          )
        )
          return;
        target =
          mode === "adopt"
            ? (await bind(meta, agent)).expert_id
            : await createOnce(
                (op.current ??= crypto.randomUUID()),
                meta,
                {
                  name: meta.name,
                  system_prompt: body.native.system_prompt,
                  chat_config: body.native
                    .chat_config as unknown as ChatConfigInput,
                },
                () => live.current,
              );
        if (!live.current) return;
        setBound(target);
        void query.invalidateQueries({ queryKey: ["governance", "overview"] });
      }
      const initial = view ?? (await getView(target));
      if (!live.current) return;
      setView(initial);
      setModel(initial.model);
      if (!initial.draft || !initial.actions.edit.allowed)
        throw new Error(initial.actions.edit.reason_code ?? "草稿不可写");
      if (!view && initial.draft.edit_version > 0) {
        mergeWith(initial);
        return;
      }
      let content: Body = { ...body, ...meta };
      if (mode !== "edit" && initial.draft.edit_version === 0) {
        const src = initial.draft.body;
        content = {
          ...content,
          native: src.native,
          items: [
            ...src.items,
            ...body.items.filter(
              (x) =>
                !src.items.some(
                  (t) =>
                    t.kind === x.kind &&
                    t.resource_ref === x.resource_ref &&
                    t.version === x.version &&
                    t.source === x.source &&
                    t.digest === x.digest,
                ),
            ),
          ],
        };
      }
      if (
        initial.draft.body.items.length &&
        !content.items.length &&
        !confirm("将从草稿中移除全部能力，是否继续？")
      )
        return;
      const data: Draft = {
        ...initial.draft,
        body: content,
        source_token: initial.source_token,
        ...(rebased ? { rebase_from: rebased } : {}),
      };
      if (
        retry.current &&
        JSON.stringify(retry.current.data) !== JSON.stringify(data)
      ) {
        if (
          !confirm(
            "上一次保存结果尚未确认。新内容会使用新请求键，若原保存已成功将进入冲突处理。继续？",
          )
        )
          return;
        retry.current = null;
      }
      retry.current ??= { key: crypto.randomUUID(), data };
      const ack = await request<{ edit_version: number }>(
        path(target) + "/draft",
        { method: "PUT", body: data, idempotencyKey: retry.current.key },
      );
      const latest = await getView(target);
      if (!live.current) return;
      if (!latest.draft || latest.draft.edit_version !== ack.edit_version) {
        mergeWith(latest);
        return;
      }
      setView(latest);
      set(latest.draft.body);
      mark(false);
      rebase(undefined);
      retry.current = null;
      if (!id) {
        leaving.current = true;
        navigate(path(target) + "/workbench", { replace: true });
      }
    } catch (e) {
      if (!live.current) return;
      if (
        e instanceof ApiError &&
        ["EDIT_CONFLICT", "SOURCE_CHANGED"].includes(e.errorCode ?? "") &&
        target
      ) {
        try {
          mergeWith(await getView(target));
        } catch (other) {
          handle(other);
        }
      } else {
        if (e instanceof ApiError && e.status === 422) retry.current = null;
        handle(e);
      }
    } finally {
      wait(false);
      lock.current = false;
    }
  }
  async function preflight() {
    if (!view?.draft || dirty) return;
    wait(true);
    fail("");
    try {
      const { source_token, edit_version } = view.draft;
      report(
        await post<Check>(path(bound) + "/draft/preflight", {
          source_token,
          edit_version,
        }),
      );
    } catch (e) {
      handle(e);
    } finally {
      wait(false);
    }
  }
  if (refused)
    return <div className="p-6">访问权已失效，请重新登录或申请权限。</div>;
  const diff = merge
    ? keys.filter(
        (k) => JSON.stringify(body[k]) !== JSON.stringify(merge.target[k]),
      )
    : [];
  const partial = mode !== "edit" && !!bound;
  return (
    <div className="h-full overflow-y-auto text-sm">
      <header className="sticky top-0 z-10 bg-background border-b flex items-center flex-wrap gap-3 px-6 py-4">
        <Button variant="ghost" size="sm" onClick={() => navigate("/experts")}>
          ← 专家管理
        </Button>
        <h1 className="text-lg font-semibold">
          {bound
            ? (view?.expert.name ?? "已纳管")
            : mode === "new"
              ? "创建专家"
              : "纳管已有 Agent"}
        </h1>
        <span className="text-xs text-muted-foreground">
          {dirty
            ? "未保存"
            : view?.draft?.edit_version
              ? "草稿 v" + view.draft.edit_version
              : "尚无已保存草稿"}
        </span>
        <div className="ml-auto flex flex-wrap gap-2">
          <Button size="sm" variant="ghost" onClick={() => layout(!single)}>
            {single ? "分栏" : "单栏"}
          </Button>
          <Button size="sm" variant="outline" onClick={() => toggle(!raw)}>
            {raw ? "表单视图" : "Raw 配置"}
          </Button>
          {bound && (
            <Button
              size="sm"
              variant="outline"
              disabled={
                disabled || dirty || !view?.draft?.edit_version || mismatch
              }
              onClick={preflight}
            >
              静态预检
            </Button>
          )}
          {bound && view?.expert.agent_id && (
            <Button
              size="sm"
              variant="outline"
              disabled={!view.actions?.debug_source?.allowed}
              title="打开已绑定原生定义，不运行工作台草稿"
              onClick={() =>
                navigate(`/chat/${view.expert.agent_id}`, {
                  state: { returnTo: `/experts/${bound}/workbench` },
                })
              }
            >
              原生调试
            </Button>
          )}
          <Button
            size="sm"
            disabled={
              disabled ||
              !model ||
              mismatch ||
              hasErrors(errors) ||
              (!bound && mode === "adopt" && !agent)
            }
            onClick={save}
          >
            {busy
              ? "处理中…"
              : bound
                ? "保存草稿"
                : mode === "adopt"
                  ? "纳管并保存草稿"
                  : "创建专家"}
          </Button>
        </div>
      </header>
      <main
        className={
          "mx-auto space-y-5 p-6 " + (single ? "max-w-3xl" : "max-w-6xl")
        }
      >
        {partial && (
          <p className="rounded border p-3">
            已完成纳管。保存失败时可直接重试草稿，不会再次创建原生 Agent。
          </p>
        )}
        {(error || schemaError) && (
          <p role="alert" className="text-destructive">
            {error || "无法加载原生配置定义"}
          </p>
        )}
        {view?.legacy_warning && (
          <p>存在旧资源计划草稿，未自动导入。请在原资源页核对。</p>
        )}
        {mismatch && !merge && view && (
          <Button onClick={() => mergeWith(view)}>来源已变化，核对差异</Button>
        )}
        {merge && (
          <section className="space-y-3 rounded-lg border p-4">
            <h2>
              {merge.drift ? "原生来源已变化" : "已有其他人保存"} ·
              逐项选择，合并后仍须手动保存
            </h2>
            <div className="grid grid-cols-3 gap-2">
              <b>打开时的基版</b>
              <b>本地修改</b>
              <b>服务器最新值</b>
            </div>
            {diff.map((k) => (
              <div key={k}>
                <b>{fields[k]}</b>
                <div className="grid grid-cols-3 gap-2">
                  {[merge.base, body, merge.target].map((b, n) => (
                    <div className="min-w-0" key={n}>
                      <pre className="max-h-44 overflow-auto bg-muted p-2 text-xs whitespace-pre-wrap break-all">
                        {JSON.stringify(b[k], null, 2)}
                      </pre>
                      {n > 0 && (
                        <label>
                          <input
                            type="radio"
                            name={"resolve-" + k}
                            checked={
                              choices[k] === (n === 1 ? "local" : "remote")
                            }
                            onChange={() =>
                              choose({
                                ...choices,
                                [k]: n === 1 ? "local" : "remote",
                              })
                            }
                          />
                          采用此值
                        </label>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ))}
            <Button disabled={diff.some((k) => !choices[k])} onClick={useMerge}>
              合并到表单
            </Button>
            <Button variant="ghost" onClick={() => conflict(undefined)}>
              取消
            </Button>
          </section>
        )}
        {check && (
          <section className="rounded-xl border p-4 space-y-2">
            <b>
              {check.status === "BLOCKED" ? "存在阻断项" : "仍待核实"} ·
              未执行真实调用
            </b>
            {check.issues.map((i, n) => (
              <p key={n}>
                {labels[i.path.split("/").pop() as keyof typeof labels] ??
                  body.items.find((t) => t.item_id === i.item_id)
                    ?.resource_ref ??
                  i.code}{" "}
                · {i.impact}，{i.next_action}
              </p>
            ))}
          </section>
        )}
        {mode === "adopt" && !bound && (
          <>
            <Choices
              select={(a, n) => {
                pick(a);
                patch({ name: n });
              }}
            />
            {agent && <p>已选择 {agent}。原生配置将在纳管后回读。</p>}
          </>
        )}
        {ready && (
          <div
            className={
              single
                ? "space-y-6"
                : "grid gap-8 lg:grid-cols-[minmax(0,1.4fr)_minmax(320px,1fr)]"
            }
          >
            {raw ? (
              <section className="min-w-0 space-y-3">
                <h2>Raw 配置 · 只读预览</h2>
                <Button
                  variant="outline"
                  onClick={() =>
                    navigator.clipboard
                      .writeText(JSON.stringify(body, null, 2))
                      .catch(() => fail("无法复制，请手动选择内容"))
                  }
                >
                  复制 JSON
                </Button>
                <pre className="overflow-auto bg-muted p-4 rounded-lg whitespace-pre-wrap break-all">
                  {JSON.stringify(body, null, 2)}
                </pre>
              </section>
            ) : (
              <fieldset disabled={disabled} className="min-w-0 space-y-5">
                <h2 className="font-semibold">基本信息</h2>
                <p className="text-xs text-muted-foreground">
                  {bound
                    ? "修改仅保存到工作台草稿，不影响已生效配置。"
                    : "填写名称即可开始。其他信息可在草稿中补齐。"}
                </p>
                <ExpertMetadataForm
                  draftOnly
                  values={v}
                  errors={v.name ? errors : {}}
                  taxonomy={taxonomy ?? null}
                  ownerLabel={view?.expert.owner_id ?? owner}
                  disabled={disabled}
                  onChange={(delta) =>
                    patch({
                      ...metadata({ ...v, ...delta }),
                      name: delta.name ?? v.name,
                      description: delta.description ?? v.description,
                    })
                  }
                />
                <p>模型 · {model?.label ?? "正在核对"}（只读）</p>
                {(mode !== "adopt" || id) && (
                  <label className="block space-y-2">
                    <span>系统提示词</span>
                    <Textarea
                      className="min-h-36"
                      value={body.native.system_prompt}
                      onChange={(e) =>
                        patch({
                          native: {
                            ...body.native,
                            system_prompt: e.target.value,
                          },
                        })
                      }
                    />
                  </label>
                )}
                <details className="rounded-xl border p-4">
                  <summary className="cursor-pointer font-medium">
                    业务任务
                  </summary>
                  {businessKeys.map((k) => (
                    <label className="block pt-3" key={k}>
                      {labels[k]}
                      <Input
                        value={body.business[k]}
                        onChange={(e) =>
                          patch({
                            business: { ...body.business, [k]: e.target.value },
                          })
                        }
                      />
                    </label>
                  ))}
                </details>
                {schema && (mode !== "adopt" || id) && (
                  <details className="rounded-xl border p-4">
                    <summary className="cursor-pointer mb-3 font-medium">
                      高级设置 · 上下文、推理与邀请
                    </summary>
                    <AgentFormFields
                      schema={{
                        schema: {
                          ...schema.schema,
                          properties: {
                            chat_config: schema.schema.properties!.chat_config,
                          },
                        },
                      }}
                      values={{ identity: {}, ...body.native.chat_config }}
                      onChange={(s, k, x) => {
                        if (s !== "identity")
                          patch({
                            native: {
                              ...body.native,
                              chat_config: {
                                ...body.native.chat_config,
                                [s]: { ...body.native.chat_config[s], [k]: x },
                              },
                            },
                          });
                      }}
                    />
                  </details>
                )}
              </fieldset>
            )}
            <aside>
              <Resources
                id={bound}
                items={body.items}
                disabled={disabled}
                change={(items) =>
                  patch({
                    items,
                    runtime_profile: items.some((item) => item.kind === "RUNTIME")
                      ? (body.runtime_profile ?? {
                          image_digest: "",
                          dependency_lock_ref: "",
                          mount_policy_ref: "",
                          egress_policy_ref: "",
                        })
                      : null,
                  })
                }
              />
            </aside>
          </div>
        )}
      </main>
    </div>
  );
}
