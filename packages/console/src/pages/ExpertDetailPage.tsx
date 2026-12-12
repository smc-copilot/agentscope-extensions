import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type Expert } from "../api";
import { useAuth } from "../auth";

export function ExpertDetailPage() {
  const { expertId = "" } = useParams();
  const { token } = useAuth();
  const [expert, setExpert] = useState<Expert | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token || !expertId) return;
    void api
      .getExpert(token, expertId)
      .then(setExpert)
      .catch((err: Error) => setError(err.message));
  }, [token, expertId]);

  if (error) return <div className="panel error">{error}</div>;
  if (!expert) return <div className="panel muted">加载中…</div>;

  return (
    <div className="stack">
      <div className="panel">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <h2 style={{ margin: 0 }}>{expert.name}</h2>
          <span className="badge">{expert.status}</span>
        </div>
        <p className="muted">{expert.description || "无描述"}</p>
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
        </div>
        <p className="muted" style={{ marginTop: "0.8rem" }}>
          原生 Agent 配置仍由 AgentScope 管理；本页只保存 Expert 元数据与绑定。
        </p>
      </div>
    </div>
  );
}
