import { useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type ResourcePlanView, type SessionAssemblyView, type ValidatePlanResult } from "../api";
import { useAuth } from "../auth";

export function ResourcesPage() {
  const { expertId = "" } = useParams();
  const { token } = useAuth();
  const [plan, setPlan] = useState<ResourcePlanView | null>(null);
  const [itemsJson, setItemsJson] = useState("[]");
  const [baseRevision, setBaseRevision] = useState(0);
  const [validate, setValidate] = useState<ValidatePlanResult | null>(null);
  const [assemblies, setAssemblies] = useState<SessionAssemblyView[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function reload() {
    if (!token || !expertId) return;
    const [resources, asmList] = await Promise.all([
      api.getExpertResources(token, expertId),
      api.listExpertAssemblies(token, expertId),
    ]);
    setPlan(resources);
    setBaseRevision(resources.active_revision ?? resources.draft_revision ?? 0);
    setItemsJson(JSON.stringify(resources.items, null, 2));
    setAssemblies(asmList);
  }

  useEffect(() => {
    if (!token || !expertId) return;
    void reload().catch((err: Error) => setError(err.message));
  }, [token, expertId]);

  async function onSaveDraft(event: FormEvent) {
    event.preventDefault();
    if (!token || !expertId) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const items = JSON.parse(itemsJson) as unknown[];
      const updated = await api.saveResourceDraft(token, expertId, {
        base_revision: baseRevision,
        items,
      });
      setPlan(updated);
      setBaseRevision(updated.active_revision ?? updated.draft_revision ?? baseRevision);
      setMessage("草稿已保存");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function onValidate() {
    if (!token || !expertId) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.validateResourcePlan(token, expertId);
      setValidate(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function onActivate() {
    if (!token || !expertId || !validate?.plan_digest) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await api.activateResourcePlan(token, expertId, validate.plan_digest);
      setPlan(updated);
      setMessage("已对新会话生效");
      await reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="content">
      <p className="muted">
        <Link to={`/experts/${expertId}`}>← 专家详情</Link>
      </p>
      <h1>运行资源</h1>
      {plan ? (
        <p className="muted">
          生效修订: {plan.active_revision ?? "—"} · 草稿修订: {plan.draft_revision ?? "—"} · 摘要:{" "}
          {plan.plan_digest?.slice(0, 12) ?? "—"}
        </p>
      ) : null}
      {error ? <p className="error">{error}</p> : null}
      {message ? <p className="success">{message}</p> : null}

      <form onSubmit={onSaveDraft} className="card stack">
        <h2>资源配置（JSON）</h2>
        <label>
          base_revision
          <input
            type="number"
            value={baseRevision}
            onChange={(e) => setBaseRevision(Number(e.target.value))}
          />
        </label>
        <textarea
          rows={16}
          value={itemsJson}
          onChange={(e) => setItemsJson(e.target.value)}
          spellCheck={false}
        />
        <div className="row">
          <button type="submit" disabled={busy}>
            保存草稿
          </button>
          <button type="button" className="secondary" disabled={busy} onClick={() => void onValidate()}>
            预检
          </button>
          <button
            type="button"
            className="secondary"
            disabled={busy || !validate?.valid || !validate.plan_digest}
            onClick={() => void onActivate()}
          >
            对新会话生效
          </button>
        </div>
      </form>

      {validate ? (
        <section className="card">
          <h2>预检结果</h2>
          <p>{validate.valid ? "通过" : "未通过"}</p>
          <ul>
            {validate.issues.map((issue, idx) => (
              <li key={`${issue.code}-${idx}`}>
                [{issue.severity}] {issue.code}: {issue.message}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section className="card">
        <h2>会话装配记录</h2>
        <table>
          <thead>
            <tr>
              <th>assembly</th>
              <th>session</th>
              <th>state</th>
              <th>revision</th>
            </tr>
          </thead>
          <tbody>
            {assemblies.map((a) => (
              <tr key={a.assembly_id}>
                <td>{a.assembly_id}</td>
                <td>{a.session_id}</td>
                <td>{a.state}</td>
                <td>{a.revision}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}