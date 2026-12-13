import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, type TaxonomyItem } from "../api";
import { useAuth } from "../auth";

export function CreateExpertPage() {
  const { token } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [mode, setMode] = useState<"create_agent" | "bind_existing">(
    "create_agent",
  );
  const [agentId, setAgentId] = useState("");
  const [systemPrompt, setSystemPrompt] = useState(
    "You're a helpful assistant.",
  );
  const [categoryId, setCategoryId] = useState("");
  const [folderId, setFolderId] = useState("");
  const [tagIds, setTagIds] = useState<string[]>([]);
  const [categories, setCategories] = useState<TaxonomyItem[]>([]);
  const [folders, setFolders] = useState<TaxonomyItem[]>([]);
  const [tags, setTags] = useState<TaxonomyItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) return;
    void Promise.all([
      api.listCategories(token),
      api.listFolders(token),
      api.listTags(token),
    ]).then(([c, f, t]) => {
      setCategories(c);
      setFolders(f);
      setTags(t);
    });
  }, [token]);

  function toggleTag(id: string) {
    setTagIds((prev) =>
      prev.includes(id) ? prev.filter((t) => t !== id) : [...prev, id],
    );
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!token) return;
    setBusy(true);
    setError(null);
    try {
      const expert = await api.createExpert(token, {
        name,
        description,
        mode,
        agent_id: mode === "bind_existing" ? agentId : undefined,
        system_prompt:
          mode === "create_agent" ? systemPrompt : undefined,
        category_id: categoryId || undefined,
        folder_id: folderId || undefined,
        tag_ids: tagIds,
      });
      navigate(`/experts/${expert.expert_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="panel stack" onSubmit={onSubmit}>
      <h2>新建专家</h2>
      <p className="muted">
        不复制原生 AgentData/Prompt。空白创建会调用 AgentScope 创建 Agent 后写入绑定；关联模式只保存已有
        Agent 记录 id。
      </p>
      <label>
        名称
        <input value={name} onChange={(e) => setName(e.target.value)} required />
      </label>
      <label>
        描述
        <textarea
          rows={3}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
      </label>
      <label>
        创建方式
        <select
          value={mode}
          onChange={(e) =>
            setMode(e.target.value as "create_agent" | "bind_existing")
          }
        >
          <option value="create_agent">空白创建（新建原生 Agent）</option>
          <option value="bind_existing">关联已有 Agent</option>
        </select>
      </label>
      {mode === "bind_existing" ? (
        <label>
          Agent 记录 ID
          <input
            value={agentId}
            onChange={(e) => setAgentId(e.target.value)}
            placeholder="列表返回的顶层 id，不是 data.id"
            required
          />
        </label>
      ) : (
        <label>
          System prompt（仅创建 Agent 时使用，不落库）
          <textarea
            rows={3}
            value={systemPrompt}
            onChange={(e) => setSystemPrompt(e.target.value)}
          />
        </label>
      )}
      <div className="row">
        <label>
          分类
          <select
            value={categoryId}
            onChange={(e) => setCategoryId(e.target.value)}
          >
            <option value="">（无）</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          文件夹
          <select value={folderId} onChange={(e) => setFolderId(e.target.value)}>
            <option value="">（无）</option>
            {folders.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <fieldset>
        <legend>标签（可多选）</legend>
        <div className="row" style={{ flexWrap: "wrap" }}>
          {tags.map((t) => (
            <label key={t.id} className="row" style={{ gap: "0.3rem" }}>
              <input
                type="checkbox"
                checked={tagIds.includes(t.id)}
                onChange={() => toggleTag(t.id)}
              />
              {t.name}
            </label>
          ))}
          {tags.length === 0 ? <span className="muted">暂无标签</span> : null}
        </div>
      </fieldset>
      {error ? <div className="error">{error}</div> : null}
      <button type="submit" disabled={busy}>
        {busy ? "保存中…" : "保存"}
      </button>
    </form>
  );
}
