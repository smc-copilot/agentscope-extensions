import { Link, Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import { CreateExpertPage } from "./pages/CreateExpertPage";
import { ExpertDetailPage } from "./pages/ExpertDetailPage";
import { ExpertListPage } from "./pages/ExpertListPage";
import { LoginPage } from "./pages/LoginPage";
import { TaxonomyPage } from "./pages/TaxonomyPage";

function Shell({ children }: { children: React.ReactNode }) {
  const { me, logout } = useAuth();
  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <div className="brand">Expert Console</div>
          <div className="muted">
            {me?.display_name || me?.subject} · {me?.roles.join(", ")}
          </div>
        </div>
        <nav className="nav">
          <Link to="/">专家列表</Link>
          <Link to="/create">新建专家</Link>
          <Link to="/taxonomies">分类管理</Link>
          <button type="button" className="secondary" onClick={logout}>
            退出
          </button>
        </nav>
      </header>
      {children}
    </div>
  );
}

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { token, me } = useAuth();
  if (!token) return <Navigate to="/login" replace />;
  if (!me) return <div className="app-shell muted">校验登录中…</div>;
  if (!me.can_manage_experts) return <Navigate to="/login" replace />;
  return <Shell>{children}</Shell>;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <RequireAuth>
            <ExpertListPage />
          </RequireAuth>
        }
      />
      <Route
        path="/create"
        element={
          <RequireAuth>
            <CreateExpertPage />
          </RequireAuth>
        }
      />
      <Route
        path="/experts/:expertId"
        element={
          <RequireAuth>
            <ExpertDetailPage />
          </RequireAuth>
        }
      />
      <Route
        path="/taxonomies"
        element={
          <RequireAuth>
            <TaxonomyPage />
          </RequireAuth>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
