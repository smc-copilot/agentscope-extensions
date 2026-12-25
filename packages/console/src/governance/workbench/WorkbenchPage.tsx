import { useRef, useState, useEffect } from "react";
import { useNavigate, useParams, useLocation } from "react-router-dom";
import type { ChatConfigInput } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  AgentFormFields,
  defaultAgentFormValues,
  type AgentFormValues,
} from "@/components/form/AgentFormFields";
import { useAgentSchema } from "@/hooks/useAgentSchema";
import { useAdminSession } from "../session/AdminSession";
import { useTaxonomy } from "../hooks/useTaxonomy";
import { useOverview } from "../hooks/useOverview";
import { bindableAgentIds } from "../lib/capabilities";
import { ExpertMetadataForm } from "../components/ExpertMetadataForm";
import { emptyMetadata, validateMetadata, hasErrors } from "../lib/bindForm";
import { request } from "../api/client";
import type { ExpertView } from "../api/types";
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
function Editor({
  mode,
  id,
  owner,
}: {
  mode: Mode;
  id: string;
  owner: string;
}) {
  const navigate = useNavigate();
  const { state } = useLocation();
  const resume = state?.resume as Intent | undefined;
  const { schema } = useAgentSchema();
  const { data: taxonomy } = useTaxonomy();
  const [agent, pick] = useState<string>("");
  const [v, set] = useState({
    ...emptyMetadata(resume?.meta.name),
    description: resume?.meta.description ?? "",
    categoryId: resume?.meta.category_id ?? null,
    folderId: resume?.meta.folder_id ?? null,
    tagIds: resume?.meta.tag_ids ?? [],
  });
  const [values, update] = useState<AgentFormValues | null>(null);
  const [expert, read] = useState<ExpertView | null>(null);
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const op = useRef<string | undefined>(resume?.op);
  const live = useRef(true);
  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
    };
  }, []);
  useEffect(() => {
    if (schema) update(defaultAgentFormValues(schema));
  }, [schema]);
  useEffect(() => {
    if (mode === "edit")
      request<{ expert: ExpertView }>(path(id) + "/workbench")
        .then((r) => read(r.expert))
        .catch((e) => fail(explain(e)));
  }, [mode, id]);
  const errors = validateMetadata(v);
  async function submit() {
    if (busy || hasErrors(errors)) return;
    wait(true);
    try {
      const meta = metadata(v);
      const expertId =
        mode === "adopt"
          ? (await bind(meta, agent)).expert_id
          : await createOnce(
              (op.current ??= crypto.randomUUID()),
              meta,
              {
                name: meta.name,
                system_prompt: String(values?.identity.system_prompt ?? ""),
                chat_config: {
                  context_config: values?.context_config,
                  react_config: values?.react_config,
                  invite_config: values?.invite_config,
                } as ChatConfigInput,
              },
              () => live.current,
            );
      if (live.current)
        navigate(path(expertId) + "/workbench", { replace: true });
    } catch (e) {
      fail(explain(e));
    } finally {
      wait(false);
    }
  }
  return (
    <div className="h-full overflow-auto p-6">
      <div className="mx-auto max-w-3xl space-y-5">
        <Button variant="ghost" onClick={() => navigate("/experts")}>
          返回专家列表
        </Button>
        <h1 className="text-xl font-semibold">
          {mode === "new"
            ? "创建专家"
            : mode === "adopt"
              ? "纳管已有 Agent"
              : expert?.name}
        </h1>
        {error && <p role="alert">{error}</p>}
        {mode === "edit" ? (
          expert && (
            <>
              <p>已纳管 · {expert.status}</p>
              <Button onClick={() => navigate(path(id))}>查看治理详情</Button>
            </>
          )
        ) : (
          <>
            {mode === "adopt" && (
              <Choices
                select={(a, n) => {
                  pick(a);
                  set({ ...v, name: n });
                }}
              />
            )}
            {agent && <p>已选择 {agent}</p>}
            <ExpertMetadataForm
              draftOnly
              values={v}
              errors={errors}
              taxonomy={taxonomy ?? null}
              ownerLabel={owner}
              disabled={busy}
              onChange={(patch) => set({ ...v, ...patch })}
            />
            {mode === "new" && schema && values && (
              <AgentFormFields
                schema={
                  {
                    schema: {
                      ...schema.schema,
                      properties: {
                        system_prompt: schema.schema.properties?.system_prompt,
                        chat_config: schema.schema.properties?.chat_config,
                      },
                    },
                  } as typeof schema
                }
                values={values}
                onChange={(s, k, x) =>
                  update({ ...values, [s]: { ...values[s], [k]: x } })
                }
              />
            )}
            <Button
              onClick={submit}
              disabled={
                busy ||
                hasErrors(errors) ||
                (mode === "adopt" ? !agent : !values)
              }
            >
              {mode === "new" ? "创建并纳管" : "确认纳管"}
            </Button>
          </>
        )}
      </div>
    </div>
  );
}
