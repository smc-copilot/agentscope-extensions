import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, type Expert } from "../api";
import { useAuth } from "../auth";

export function ExpertDetailPage() {
  const { expertId = "" } = useParams();
  const { token } = useAuth();
  const navigate = useNavigate();
  const [expert, setExpert] = useState<Expert | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [status, setStatus] = useState("draft");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token || !expertId) return;
    void api
      .getExpert(token, expertId)
      .then((data) => {
        setExpert(data);
        setName(data.name);
        setDescription(data.description);
        setStatus(data.status);
      })
      .catch((err: Error) => setError(err.message));
  }, [token, expertId]);

  async function onSave(event: FormEvent) {
    event.preventDefault();
    if (!token || !expertId) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await api.updateExpert(token, expertId, {
        name,
        description,
        status,
      });
      setExpert(updated);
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

  if (error && !expert) return <div className="panel error">{error}</div>;
  if (!expert) return <div className="panel muted">加载中…</div>;

  return (
    <div className="stack">
      <div className="panel">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h2 style={{ margin: 0 }}>{expert.name}</h2>
          <span className="badge">{expert.status}</span>
        </div>
        <dl className="stack">
          <div>
            <strong>Expert ID</strong>
            <div>
              <code>{expert.expert_id}</code>
            </div>
          </div>
          <div>
            <strong>Agent ID</strong>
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
              {expert.binding_healthy == null ? (
                <span className="badge warn">未知</span>
              ) : expert.binding_healthy ? (
                <span className="badge">健康</span>
              ) : (
                <span className="badge warn">异常</span>
              )}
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
            disabled={busy}
            onClick={() => void onArchive()}
          >
            归档
          </button>
        </div>
        <p className="muted" style={{ marginTop: "0.8rem" }}>
          原生 Agent 配置仍由 AgentScope 管理；本页只保存 Expert 元数据与绑定。
          调试跳转使用原生路径 `/chat/{"{agent_id}"}`。
        </p>
      </div>

      <form className="panel stack" onSubmit={onSave}>
        <h3 style={{ margin: 0 }}>编辑元数据</h3>
        {error ? <div className="error">{error}</div> : null}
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
        <button type="submit" disabled={busy}>
          {busy ? "保存中…" : "保存"}
        </button>
      </form>
    </div>
  );
}
