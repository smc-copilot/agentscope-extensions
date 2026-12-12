import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api, setUnauthorizedHandler } from "./api";

type Me = {
  subject: string;
  roles: string[];
  display_name: string | null;
  can_manage_experts: boolean;
};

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
    const profile = await api.me(next);
    if (!profile.can_manage_experts) {
      throw new Error("需要 platform_admin 或 expert_developer 角色");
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
        if (!cancelled) setMe(profile);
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
