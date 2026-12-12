import { useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import { hasConsoleAccess, useAuth } from "../auth";

export function LoginPage() {
  const { token, me, loginWithToken } = useAuth();
  const [raw, setRaw] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (token && hasConsoleAccess(me)) {
    return <Navigate to="/" replace />;
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await loginWithToken(raw.trim());
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-card panel">
      <h1>Expert Console</h1>
      <p className="muted">
        管理端身份链路（Admin Actor）。本地开发：粘贴 Mock Bearer（须
        `actor_context=admin`）。生产：由管理端可信入口完成登录后传递给
        Extension；不使用外部 Agent 员工 Header，不实现 Casdoor OIDC /
        JWKS。
      </p>
      <form className="stack" onSubmit={onSubmit}>
        <label>
          Bearer token（开发态）
          <textarea
            rows={6}
            value={raw}
            onChange={(e) => setRaw(e.target.value)}
            placeholder="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
            required
          />
        </label>
        {error ? <div className="error">{error}</div> : null}
        <button type="submit" disabled={busy}>
          {busy ? "登录中…" : "登录"}
        </button>
      </form>
    </div>
  );
}
