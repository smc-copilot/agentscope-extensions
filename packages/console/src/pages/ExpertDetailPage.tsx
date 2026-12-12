import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, type Expert, type TaxonomyItem } from "../api";
import { useAuth } from "../auth";

function healthLabel(expert: Expert): { text: string; warn: boolean } {
  const health = expert.binding_health;
  if (health === "HEALTHY") return { text: "HEALTHY", warn: false };
  if (health === "UNHEALTHY") return { text: "UNHEALTHY", warn: true };
  if (health === "UNKNOWN") return { text: "UNKNOWN", warn: true };
  if (expert.binding_healthy === true) return { text: "HEALTHY", warn: false };
  if (expert.binding_healthy === false) return { text: "UNHEALTHY", warn: true };
  return { text: "UNKNOWN", warn: true };
}

export function ExpertDetailPage() {
  const { expertId = "" } = useParams();
  const { token } = useAuth();
  const navigate = useNavigate();
  const [expert, setExpert] = useState<Expert | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [status, setStatus] = useState("draft");
  const [categoryId, setCategoryId] = useState("");
  const [folderId, setFolderId] = useState("");
  const [tagIds, setTagIds] = useState<string[]>([]);
  const [categories, setCategories] = useState<TaxonomyItem[]>([]);
  const [folders, setFolders] = useState<TaxonomyItem[]>([]);
  const [tags, setTags] = useState<TaxonomyItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token || !expertId) return;
    void Promise.all([
      api.getExpert(token, expertId, true),
      api.listCategories(token),
      api.listFolders(token),
      api.listTags(token),
    ])
      .then(([data, c, f, t]) => {
        setExpert(data);
        setName(data.name);
        setDescription(data.description);
        setStatus(data.status);
        setCategoryId(data.category_id || "");
        setFolderId(data.folder_id || "");
        setTagIds(data.tag_ids || []);
        setCategories(c);
        setFolders(f);
        setTags(t);
      })
      .catch((err: Error) => setError(err.message));
  }, [token, expertId]);

  async function onSave(event: FormEvent) {
    event.preventDefault();
    if (!token || !expertId) return;
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      const updated = await api.updateExpert(token, expertId, {
        name,
        description,
        status,
        category_id: categoryId || null,
        folder_id: folderId || null,
        tag_ids: tagIds,
      });
      setExpert(updated);
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function onArchive() {
    if (!token || !expertId) return;
    if (!window.confirm("确认归档该专家？列表将默认隐藏。")) return;
    setBusy(true);
    setError(null);
    try {
      await api.archiveExpert(token, expertId);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  function toggleTag(id: string) {
    setTagIds((prev) =>
      prev.includes(id) ? prev.filter((t) => t !== id) : [...prev, id],
    );
  }

  if (error && !expert) return <div className="panel error">{error}</div>;
  if (!expert) return <div className="panel muted">加载中…</div>;

  const health = healthLabel(expert);

  return (
    <div className="stack">
      <div className="panel">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h2 style={{ margin: 0 }}>{expert.name}</h2>
          <span className="badge">{expert.status}</span>
        </div>
        <p>
          <Link to={`/experts/${expertId}/resources`}>运行资源</Link>
        </p>
        <dl className="stack">
          <div>
            <strong>Expert ID</strong>
            <div>
              <code>{expert.expert_id}</code>
            </div>
          </div>
          <div>
            <strong>Agent ID（记录 id）</strong>
            <div>
              <code>{expert.agent_id}</code>
            </div>
          </div>
          <div>
            <strong>Owner</strong>
            <div>{expert.owner_id}</div>
          </div>
          <div>
            <strong>绑定健康</strong>
            <div>
              <span className={health.warn ? "badge warn" : "badge"}>
                {health.text}
              </span>
            </div>
          </div>
          <div>
            <strong>最近修改</strong>
            <div>{new Date(expert.updated_at).toLocaleString()}</div>
          </div>
        </dl>
        <div className="row" style={{ marginTop: "1rem" }}>
          {expert.debug_url ? (
            <a href={expert.debug_url} target="_blank" rel="noreferrer">
              <button type="button">打开原生调试页</button>
            </a>
          ) : null}
          <Link to="/">
            <button type="button" className="secondary">
              返回列表
            </button>
          </Link>
          <button
            type="button"
            className="secondary"
            disabled={busy || expert.status === "archived"}
            onClick={() => void onArchive()}
          >
            归档
          </button>
        </div>
        <p className="muted" style={{ marginTop: "0.8rem" }}>
          原生 Agent 配置仍由 AgentScope 管理；本页只保存 Expert 元数据与绑定。
          调试跳转仅使用服务端生成的 debug_url。
        </p>
      </div>

      <form className="panel stack" onSubmit={onSave}>
        <h3 style={{ margin: 0 }}>编辑元数据</h3>
        {error ? <div className="error">{error}</div> : null}
        {saved ? <div className="muted">已保存</div> : null}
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
          状态
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="draft">draft</option>
            <option value="active">active</option>
            <option value="archived">archived</option>
          </select>
        </label>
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
          <legend>标签</legend>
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
        <button type="submit" disabled={busy}>
          {busy ? "保存中…" : "保存"}
        </button>
      </form>
    </div>
  );
}
