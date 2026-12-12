import { Link, Navigate, Route, Routes } from "react-router-dom";
import { hasConsoleAccess, useAuth } from "./auth";
import { AuthorizationsPage } from "./pages/AuthorizationsPage";
import { CatalogPage } from "./pages/CatalogPage";
import { CreateExpertPage } from "./pages/CreateExpertPage";
import { ExpertDetailPage } from "./pages/ExpertDetailPage";
import { ResourcesPage } from "./pages/ResourcesPage";
import { ExpertListPage } from "./pages/ExpertListPage";
import { LoginPage } from "./pages/LoginPage";
import { SubscriptionsPage } from "./pages/SubscriptionsPage";
import { TaxonomyPage } from "./pages/TaxonomyPage";

function homePath(me: NonNullable<ReturnType<typeof useAuth>["me"]>) {
  if (me.can_manage_experts) return "/experts";
  return "/catalog";
}

function Shell({ children }: { children: React.ReactNode }) {
  const { me, logout } = useAuth();
  if (!me) return null;
  const manager = me.can_manage_experts;
  const approver = me.can_approve;

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <div className="brand">Expert Console</div>
          <div className="muted">
            {me.display_name || me.subject}
            {me.dept_id ? ` · ${me.dept_id}` : ""} · {me.roles.join(", ")}
          </div>
        </div>
        <nav className="nav">
          {manager ? (
            <>
              <Link to="/experts">专家列表</Link>
              <Link to="/create">新建专家</Link>
              <Link to="/taxonomies">分类管理</Link>
            </>
          ) : null}
          <Link to="/catalog">专家目录</Link>
          {approver || manager ? (
            <Link to="/authorizations">授权管理</Link>
          ) : null}
          <Link to="/subscriptions">订阅审批</Link>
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
  if (!hasConsoleAccess(me)) return <Navigate to="/login" replace />;
  return <Shell>{children}</Shell>;
}

function RequireManager({ children }: { children: React.ReactNode }) {
  const { me } = useAuth();
  if (!me?.can_manage_experts) {
    return <Navigate to="/catalog" replace />;
  }
  return children;
}

function RequireAuthzAdmin({ children }: { children: React.ReactNode }) {
  const { me } = useAuth();
  if (!me?.can_manage_experts && !me?.can_approve) {
    return <Navigate to="/catalog" replace />;
  }
  return children;
}

function HomeRedirect() {
  const { me } = useAuth();
  if (!me) return null;
  return <Navigate to={homePath(me)} replace />;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <RequireAuth>
            <HomeRedirect />
          </RequireAuth>
        }
      />
      <Route
        path="/experts"
        element={
          <RequireAuth>
            <RequireManager>
              <ExpertListPage />
            </RequireManager>
          </RequireAuth>
        }
      />
      <Route
        path="/create"
        element={
          <RequireAuth>
            <RequireManager>
              <CreateExpertPage />
            </RequireManager>
          </RequireAuth>
        }
      />
      <Route
        path="/experts/:expertId"
        element={
          <RequireAuth>
            <RequireManager>
              <ExpertDetailPage />
            </RequireManager>
          </RequireAuth>
        }
      />
      <Route
        path="/experts/:expertId/resources"
        element={
          <RequireAuth>
            <RequireManager>
              <ResourcesPage />
            </RequireManager>
          </RequireAuth>
        }
      />
      <Route
        path="/taxonomies"
        element={
          <RequireAuth>
            <RequireManager>
              <TaxonomyPage />
            </RequireManager>
          </RequireAuth>
        }
      />
      <Route
        path="/catalog"
        element={
          <RequireAuth>
            <CatalogPage />
          </RequireAuth>
        }
      />
      <Route
        path="/authorizations"
        element={
          <RequireAuth>
            <RequireAuthzAdmin>
              <AuthorizationsPage />
            </RequireAuthzAdmin>
          </RequireAuth>
        }
      />
      <Route
        path="/subscriptions"
        element={
          <RequireAuth>
            <SubscriptionsPage />
          </RequireAuth>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}