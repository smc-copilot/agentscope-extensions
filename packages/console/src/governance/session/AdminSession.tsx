import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import type { ReactNode } from "react";
import { Outlet } from "react-router-dom";

import { Skeleton } from "@/components/ui/skeleton";

import { ApiError, governanceApi } from "../api/client";
import type { GlobalCapabilities, MeResponse } from "../api/types";
import { EMPTY_GLOBAL_CAPABILITIES } from "../lib/capabilities";
import { ForbiddenPage } from "../pages/ForbiddenPage";

/**
 * Identity for the management chain. The session already exists when the
 * page loads — this layer only asks the server who it thinks we are and
 * what it will let us do. No login form, no token entry, no browser-held
 * role: a `me` that does not say `can_manage_experts` in an `admin` actor
 * context renders the Forbidden page, and a 401/403 does the same.
 */

export interface AdminSessionValue {
  me: MeResponse;
  /**
   * Published by the overview response, which is the only endpoint that
   * reports them. Everything is denied until it arrives — gating on
   * `can_manage_experts` alone would light up buttons the server has not
   * agreed to yet.
   */
  globalCapabilities: GlobalCapabilities;
  publishGlobalCapabilities: (capabilities: GlobalCapabilities) => void;
}

const AdminSessionContext = createContext<AdminSessionValue | null>(null);

export function useAdminSession(): AdminSessionValue {
  const value = useContext(AdminSessionContext);
  if (!value) {
    throw new Error("useAdminSession must be used inside RequireGovernance");
  }
  return value;
}

/** Optional read for components that render outside the gate. */
export function useAdminSessionOptional(): AdminSessionValue | null {
  return useContext(AdminSessionContext);
}

export const ME_QUERY_KEY = ["governance", "me"] as const;

export function isGovernanceAdmin(me: MeResponse): boolean {
  return me.can_manage_experts && me.actor_context === "admin";
}

export function isApproverOnly(me: MeResponse): boolean {
  return Boolean(me.can_approve) && me.actor_context === "admin" && !me.can_manage_experts;
}

/**
 * Shared `me` read. The sidebar entry renders outside the gate, so it uses
 * the same query key rather than a second request with its own answer.
 */
export function useMe() {
  return useQuery({
    queryKey: ME_QUERY_KEY,
    queryFn: ({ signal }) => governanceApi.me(signal),
    retry: (count, err) =>
      !(err instanceof ApiError && (err.isUnauthenticated || err.isForbidden)) &&
      count < 2,
    staleTime: 60_000,
  });
}

export function RequireGovernance() {
  const queryClient = useQueryClient();
  const previousSubject = useRef<string | null>(null);
  const [globalCapabilities, setGlobalCapabilities] = useState<GlobalCapabilities>(
    EMPTY_GLOBAL_CAPABILITIES,
  );

  const { data, error, isPending } = useMe();
  const subject = data?.subject ?? null;

  // A different person behind the same browser session must not inherit the
  // previous one's cached rows or capabilities. Cancelling first means a
  // late response cannot repaint the new identity's screen.
  useEffect(() => {
    if (previousSubject.current !== null && previousSubject.current !== subject) {
      void queryClient.cancelQueries();
      queryClient.clear();
      setGlobalCapabilities(EMPTY_GLOBAL_CAPABILITIES);
    }
    previousSubject.current = subject;
  }, [subject, queryClient]);

  const publishGlobalCapabilities = useCallback((capabilities: GlobalCapabilities) => {
    setGlobalCapabilities((previous) =>
      previous.can_create_expert === capabilities.can_create_expert &&
      previous.can_bind_existing === capabilities.can_bind_existing &&
      previous.can_manage_taxonomy === capabilities.can_manage_taxonomy
        ? previous
        : capabilities,
    );
  }, []);

  const value = useMemo<AdminSessionValue | null>(
    () =>
      data && isGovernanceAdmin(data)
        ? { me: data, globalCapabilities, publishGlobalCapabilities }
        : null,
    [data, globalCapabilities, publishGlobalCapabilities],
  );

  if (isPending) {
    return (
      <div className="flex flex-col gap-3 p-6">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (!value) {
    return <ForbiddenPage reasonKey={forbiddenReasonKey(error, data)} />;
  }

  return (
    <AdminSessionContext.Provider value={value}>
      <Outlet />
    </AdminSessionContext.Provider>
  );
}

export function RequireApprover({ children }: { children: ReactNode }) {
  const { data, error, isPending } = useMe();
  if (isPending) {
    return (
      <div className="flex flex-col gap-3 p-6">
        <Skeleton className="h-8 w-48" />
      </div>
    );
  }
  const allowed =
    data?.actor_context === "admin" &&
    (Boolean(data.can_approve) || data.can_manage_experts);
  if (!allowed) {
    return <ForbiddenPage reasonKey={forbiddenReasonKey(error, data)} />;
  }
  return <>{children}</>;
}

function forbiddenReasonKey(error: unknown, me: MeResponse | undefined): string {
  if (error instanceof ApiError && error.isUnauthenticated) {
    return "governance.forbidden.unauthenticated";
  }
  if (me && !me.can_manage_experts) return "governance.forbidden.missingRole";
  if (me && me.actor_context !== "admin") return "governance.forbidden.wrongActorContext";
  return "governance.forbidden.generic";
}
