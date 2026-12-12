import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Expert } from "../api";
import { useAuth } from "../auth";

export function ExpertListPage() {
  const { token } = useAuth();
  const [q, setQ] = useState("");
  const [items, setItems] = useState<Expert[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    void api
      .listExperts(token, q || undefined)
      .then((data) => {
        if (!cancelled) setItems(data);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [token, q]);

  return (
    <div className="stack">
      <div className="panel row">
        <label style={{ flex: 1 }}>
          搜索名称
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="输入关键词"
          />
        </label>
        <Link to="/create">
          <button type="button">新建专家</button>
        </Link>
      </div>
      {error ? <div className="error panel">{error}</div> : null}
      <div className="panel">
        <table className="table">
          <thead>
            <tr>
              <th>名称</th>
              <th>状态</th>
              <th>Owner</th>
              <th>Agent</th>
              <th>更新</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.expert_id}>
                <td>
                  <Link to={`/experts/${item.expert_id}`}>{item.name}</Link>
                  <div className="muted">{item.description}</div>
                </td>
                <td>
                  <span className="badge">{item.status}</span>
                </td>
                <td>{item.owner_id}</td>
                <td>
                  <code>{item.agent_id}</code>
                </td>
                <td className="muted">
                  {new Date(item.updated_at).toLocaleString()}
                </td>
              </tr>
            ))}
            {items.length === 0 ? (
              <tr>
                <td colSpan={5} className="muted">
                  暂无专家
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </div>
  );
}
