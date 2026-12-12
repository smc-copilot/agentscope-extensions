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
        本地开发：粘贴 Mock Bearer（`ASEXT_AUTH_MODE=mock`）。生产：由
        AgentScope 原生身份集成完成 Casdoor 登录后，将已验证身份传递给
        Extension；本 Console 不实现 Casdoor OIDC / JWKS。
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
