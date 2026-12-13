import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api, setUnauthorizedHandler, type MeProfile } from "./api";

const APPROVER_ROLES = new Set([
  "platform_admin",
  "expert_admin",
  "department_admin",
]);

export type Me = MeProfile & {
  can_approve: boolean;
};

function enrichMe(profile: MeProfile): Me {
  const can_approve =
    profile.can_approve ??
    profile.roles.some((role) => APPROVER_ROLES.has(role));
  return { ...profile, can_approve };
}

export function hasConsoleAccess(me: Me | null): boolean {
  // PRD-02 V1.1: Console is the Admin Actor chain — reject runtime-employee
  // tokens that belong to the AgentScope call path.
  if (me == null || me.roles.length === 0) return false;
  if (me.actor_context === "runtime") return false;
  return true;
}

type AuthState = {
  token: string | null;
  me: Me | null;
  loginWithToken: (token: string) => Promise<void>;
  logout: () => void;
};

const AuthContext = createContext<AuthState | null>(null);
const STORAGE_KEY = "asext.console.token";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(
    () => localStorage.getItem(STORAGE_KEY) || import.meta.env.VITE_MOCK_TOKEN || null,
  );
  const [me, setMe] = useState<Me | null>(null);

  const loginWithToken = useCallback(async (next: string) => {
    const profile = enrichMe(await api.me(next));
    if (profile.roles.length === 0) {
      throw new Error("当前身份无可用角色，无法登录控制台");
    }
    localStorage.setItem(STORAGE_KEY, next);
    setToken(next);
    setMe(profile);
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem(STORAGE_KEY);
    setToken(null);
    setMe(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      logout();
    });
    return () => setUnauthorizedHandler(null);
  }, [logout]);

  useEffect(() => {
    if (!token || me) return;
    let cancelled = false;
    void api
      .me(token)
      .then((profile) => {
        if (!cancelled) setMe(enrichMe(profile));
      })
      .catch(() => {
        if (!cancelled) logout();
      });
    return () => {
      cancelled = true;
    };
  }, [token, me, logout]);

  const value = useMemo(
    () => ({ token, me, loginWithToken, logout }),
    [token, me, loginWithToken, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("AuthProvider missing");
  return ctx;
}