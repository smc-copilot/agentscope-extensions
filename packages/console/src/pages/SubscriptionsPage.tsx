import { useEffect, useState } from "react";
import { api, type SubscriptionRequest } from "../api";
import { useAuth } from "../auth";

export function SubscriptionsPage() {
  const { token, me } = useAuth();
  const [items, setItems] = useState<SubscriptionRequest[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [commentById, setCommentById] = useState<Record<string, string>>({});
  const approver = me?.can_approve ?? false;

  function reload() {
    if (!token) return;
    const status = approver ? ("PENDING" as const) : undefined;
    void api
      .listSubscriptionRequests(token, status ? { status } : undefined)
      .then((data) => {
        setItems(data);
        setError(null);
      })
      .catch((err: Error) => setError(err.message));
  }

  useEffect(() => {
    reload();
  }, [token, approver]);

  async function act(
    requestId: string,
    action: "approve" | "reject" | "cancel",
  ) {
    if (!token) return;
    setBusyId(requestId);
    setError(null);
    const comment = commentById[requestId]?.trim() || "";
    try {
      if (action === "approve") {
        await api.approveSubscription(token, requestId, comment);
      } else if (action === "reject") {
        await api.rejectSubscription(token, requestId, comment);
      } else {
        await api.cancelSubscription(token, requestId);
      }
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
        <h1>订阅审批</h1>
        <p className="muted">
          {approver
            ? "审批待处理的员工订阅申请。"
            : "查看本人发起的订阅申请，可取消待审批条目。"}
        </p>
      </div>
      {error ? <div className="panel error">{error}</div> : null}
      <div className="panel stack">
        {items.length === 0 ? (
          <p className="muted">暂无订阅请求。</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>请求 ID</th>
                {approver ? <th>员工</th> : null}
                <th>专家</th>
                <th>状态</th>
                <th>理由</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {items.map((row) => (
                <tr key={row.request_id}>
                  <td className="muted">{row.request_id}</td>
                  {approver ? <td>{row.employee_id}</td> : null}
                  <td>{row.expert_id}</td>
                  <td>{row.status}</td>
                  <td>{row.reason || "—"}</td>
                  <td>
                    {row.status === "PENDING" ? (
                      <div className="stack" style={{ minWidth: "14rem" }}>
                        {(approver ||
                          row.employee_id === me?.subject) && (
                          <input
                            placeholder={
                              approver ? "审批备注（可选）" : undefined
                            }
                            value={commentById[row.request_id] ?? ""}
                            onChange={(e) =>
                              setCommentById((prev) => ({
                                ...prev,
                                [row.request_id]: e.target.value,
                              }))
                            }
                          />
                        )}
                        {approver ? (
                          <div className="row">
                            <button
                              type="button"
                              disabled={busyId === row.request_id}
                              onClick={() => void act(row.request_id, "approve")}
                            >
                              通过
                            </button>
                            <button
                              type="button"
                              className="secondary"
                              disabled={busyId === row.request_id}
                              onClick={() => void act(row.request_id, "reject")}
                            >
                              拒绝
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            className="secondary"
                            disabled={busyId === row.request_id}
                            onClick={() => void act(row.request_id, "cancel")}
                          >
                            取消申请
                          </button>
                        )}
                      </div>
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