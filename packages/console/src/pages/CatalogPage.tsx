import { useEffect, useState } from "react";
import { api, type ExpertCatalogEntry } from "../api";
import { useAuth } from "../auth";

export function CatalogPage() {
  const { token } = useAuth();
  const [items, setItems] = useState<ExpertCatalogEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [reasonByExpert, setReasonByExpert] = useState<Record<string, string>>(
    {},
  );

  function reload() {
    if (!token) return;
    void api
      .listCatalog(token)
      .then((data) => {
        setItems(data);
        setError(null);
      })
      .catch((err: Error) => setError(err.message));
  }

  useEffect(() => {
    reload();
  }, [token]);

  async function requestSubscription(expertId: string) {
    if (!token) return;
    setBusyId(expertId);
    setError(null);
    try {
      await api.createSubscriptionRequest(token, {
        expert_id: expertId,
        reason: reasonByExpert[expertId]?.trim() || "",
      });
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="stack">
      <div className="panel">
        <h1>专家目录</h1>
        <p className="muted">浏览已发布专家，申请订阅或使用已授权的专家。</p>
      </div>
      {error ? <div className="panel error">{error}</div> : null}
      <div className="panel stack">
        {items.length === 0 ? (
          <p className="muted">暂无可见专家。</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>名称</th>
                <th>说明</th>
                <th>状态</th>
                <th>可用性</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {items.map((entry) => (
                <tr key={entry.expert_id}>
                  <td>{entry.name}</td>
                  <td>{entry.description || "—"}</td>
                  <td>{entry.status}</td>
                  <td>
                    {entry.callable
                      ? "可调用"
                      : entry.requestable
                        ? "可申请"
                        : "待审批或不可用"}
                  </td>
                  <td>
                    {entry.requestable ? (
                      <div className="stack" style={{ minWidth: "12rem" }}>
                        <input
                          placeholder="申请理由（可选）"
                          value={reasonByExpert[entry.expert_id] ?? ""}
                          onChange={(e) =>
                            setReasonByExpert((prev) => ({
                              ...prev,
                              [entry.expert_id]: e.target.value,
                            }))
                          }
                        />
                        <button
                          type="button"
                          disabled={busyId === entry.expert_id}
                          onClick={() => void requestSubscription(entry.expert_id)}
                        >
                          {busyId === entry.expert_id ? "提交中…" : "申请订阅"}
                        </button>
                      </div>
                    ) : entry.callable ? (
                      <span className="muted">已授权调用</span>
                    ) : (
                      <span className="muted">—</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}