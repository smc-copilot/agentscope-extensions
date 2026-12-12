import { useState, type FormEvent } from "react";
import {
  api,
  type Grant,
  type Permission,
  type SubjectType,
} from "../api";
import { useAuth } from "../auth";

export function AuthorizationsPage() {
  const { token } = useAuth();
  const [expertId, setExpertId] = useState("");
  const [loadedExpertId, setLoadedExpertId] = useState<string | null>(null);
  const [grants, setGrants] = useState<Grant[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [subjectType, setSubjectType] = useState<SubjectType>("employee");
  const [subjectId, setSubjectId] = useState("");
  const [permission, setPermission] = useState<Permission>("expert:invoke");
  const [reason, setReason] = useState("");

  async function loadGrants(id: string) {
    if (!token) return;
    setBusy(true);
    setError(null);
    try {
      const data = await api.listGrants(token, id.trim());
      setGrants(data);
      setLoadedExpertId(id.trim());
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setGrants([]);
      setLoadedExpertId(null);
    } finally {
      setBusy(false);
    }
  }

  function onLookup(event: FormEvent) {
    event.preventDefault();
    if (!expertId.trim()) return;
    void loadGrants(expertId);
  }

  async function onCreateGrant(event: FormEvent) {
    event.preventDefault();
    if (!token || !loadedExpertId) return;
    setBusy(true);
    setError(null);
    try {
      await api.createGrant(token, loadedExpertId, {
        subject_type: subjectType,
        subject_id: subjectId.trim(),
        permission,
        reason: reason.trim() || null,
      });
      setSubjectId("");
      setReason("");
      await loadGrants(loadedExpertId);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function onRevoke(grantId: string) {
    if (!token || !loadedExpertId) return;
    setBusy(true);
    setError(null);
    try {
      await api.revokeGrant(token, grantId);
      await loadGrants(loadedExpertId);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <div className="panel">
        <h1>授权管理</h1>
        <p className="muted">按专家查看、创建与撤销授权条目（需 expert:admin）。</p>
      </div>
      {error ? <div className="panel error">{error}</div> : null}

      <form className="panel row" onSubmit={onLookup}>
        <label style={{ flex: 1 }}>
          专家 ID
          <input
            value={expertId}
            onChange={(e) => setExpertId(e.target.value)}
            placeholder="exp_..."
            required
          />
        </label>
        <button type="submit" disabled={busy}>
          加载授权
        </button>
      </form>

      {loadedExpertId ? (
        <>
          <form className="panel stack" onSubmit={onCreateGrant}>
            <h2>新建授权 · {loadedExpertId}</h2>
            <div className="row">
              <label>
                主体类型
                <select
                  value={subjectType}
                  onChange={(e) =>
                    setSubjectType(e.target.value as SubjectType)
                  }
                >
                  <option value="employee">employee</option>
                  <option value="department">department</option>
                  <option value="role">role</option>
                </select>
              </label>
              <label style={{ flex: 1 }}>
                主体 ID
                <input
                  value={subjectId}
                  onChange={(e) => setSubjectId(e.target.value)}
                  required
                />
              </label>
            </div>
            <label>
              权限
              <select
                value={permission}
                onChange={(e) => setPermission(e.target.value as Permission)}
              >
                <option value="expert:discover">expert:discover</option>
                <option value="expert:invoke">expert:invoke</option>
                <option value="expert:manage">expert:manage</option>
                <option value="expert:admin">expert:admin</option>
              </select>
            </label>
            <label>
              理由（可选）
              <input
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
            </label>
            <button type="submit" disabled={busy || !subjectId.trim()}>
              {busy ? "处理中…" : "创建授权"}
            </button>
          </form>
          <div className="panel stack">
            <h2>当前授权</h2>
            {grants.length === 0 ? (
              <p className="muted">无授权记录。</p>
            ) : (
              <table className="table">
                <thead>
                  <tr>
                    <th>主体</th>
                    <th>权限</th>
                    <th>状态</th>
                    <th>理由</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {grants.map((g) => (
                    <tr key={g.grant_id}>
                      <td>
                        {g.subject_type}:{g.subject_id}
                      </td>
                      <td>{g.permission}</td>
                      <td>{g.status}</td>
                      <td>{g.reason || "—"}</td>
                      <td>
                        {g.status === "active" ? (
                          <button
                            type="button"
                            className="secondary"
                            disabled={busy}
                            onClick={() => void onRevoke(g.grant_id)}
                          >
                            撤销
                          </button>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </>
      ) : null}
    </div>
  );
}