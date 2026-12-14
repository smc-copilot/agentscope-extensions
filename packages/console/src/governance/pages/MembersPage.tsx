import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useTranslation } from "@/i18n/useI18n";

import { governanceApi, governanceRequest } from "../api/client";
import { useMe } from "../session/AdminSession";
import { ForbiddenPage } from "./ForbiddenPage";

interface AccountView {
  member_id: string;
  username: string | null;
  display_name: string | null;
  status: string;
  version: number;
  mapping_status: string;
  native_user_id?: string | null;
  platform_roles: string[];
  expert_ids: string[];
  password_configured?: boolean;
  password_changed_at?: string | null;
  sessions_revoked?: boolean;
  delegation_errors?: { expert_id: string; message: string }[];
}

const ROLES = ["platform_admin", "expert_developer"] as const;
const PAGE_SIZE = 20;

function sameIds(left: string[], right: string[]): boolean {
  const a = [...left].sort();
  const b = [...right].sort();
  return a.length === b.length && a.every((value, index) => value === b[index]);
}

function statusLabel(t: (key: string) => string, status: string): string {
  if (status === "pending_password") return t("governance.members.pendingPassword");
  if (status === "active") return t("governance.members.active");
  if (status === "suspended") return t("governance.members.suspended");
  return status;
}

export function MembersPage() {
  const { t } = useTranslation();
  const me = useMe();
  const queryClient = useQueryClient();
  const allowed =
    me.data?.roles.includes("platform_admin") ||
    me.data?.platform_roles?.includes("platform_admin");
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState(false);
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirm, setPasswordConfirm] = useState("");
  const [roles, setRoles] = useState<string[]>(["expert_developer"]);
  const [expertIds, setExpertIds] = useState<string[]>([]);
  const [initialExpertIds, setInitialExpertIds] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [editing, setEditing] = useState<AccountView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [auditFor, setAuditFor] = useState<string | null>(null);
  const [resetFor, setResetFor] = useState<AccountView | null>(null);

  const accounts = useQuery({
    queryKey: ["governance", "accounts", q, role, status, page],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams();
      if (q) params.set("q", q);
      if (role) params.set("role", role);
      if (status) params.set("status", status);
      params.set("page", String(page));
      params.set("page_size", String(PAGE_SIZE));
      return governanceRequest<{ items: AccountView[]; total: number }>(
        `/governance-accounts?${params.toString()}`,
        { signal },
      );
    },
    enabled: !!allowed,
  });
  const experts = useQuery({
    queryKey: ["governance", "member-experts"],
    queryFn: ({ signal }) =>
      governanceApi.overview({ page: 1, page_size: 100, include_archived: true }, signal),
    enabled: !!allowed,
  });
  const audit = useQuery({
    queryKey: ["governance", "member-audit", auditFor],
    queryFn: ({ signal }) =>
      governanceRequest<{ items: { id: string; action: string; reason: string | null }[] }>(
        `/platform-members/${auditFor}/audit`,
        { signal },
      ),
    enabled: !!auditFor,
  });

  const choices = useMemo(() => {
    const rows: { expert_id: string; name: string; status: string }[] = (
      experts.data?.items ?? []
    )
      .map((item) => item.expert)
      .filter((expert): expert is NonNullable<typeof expert> => !!expert)
      .map((expert) => ({
        expert_id: expert.expert_id,
        name: expert.name,
        status: expert.status,
      }));
    const known = new Set(rows.map((expert) => expert.expert_id));
    for (const id of initialExpertIds) {
      if (!known.has(id)) rows.push({ expert_id: id, name: id, status: "unlisted" });
    }
    return rows;
  }, [experts.data, initialExpertIds]);
  const expertName = useMemo(() => {
    const names = new Map(choices.map((expert) => [expert.expert_id, expert.name]));
    return (id: string) => names.get(id) ?? id;
  }, [choices]);

  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: ["governance", "accounts"] });

  const save = useMutation({
    mutationFn: async () => {
      const clearing =
        editing !== null && expertIds.length === 0 && initialExpertIds.length > 0;
      if (clearing && !window.confirm(t("governance.members.clearDelegations"))) {
        throw new Error(t("governance.members.cancelled"));
      }
      if (editing) {
        const body: Record<string, unknown> = {
          expected_version: editing.version,
          roles,
          reason,
        };
        if (!sameIds(expertIds, initialExpertIds)) body.expert_ids = expertIds;
        return governanceRequest<AccountView>(`/platform-members/${editing.member_id}`, {
          method: "PATCH",
          body,
        });
      }
      return governanceRequest<AccountView>("/governance-accounts", {
        method: "POST",
        body: {
          username,
          display_name: displayName,
          password,
          password_confirm: passwordConfirm,
          roles,
          expert_ids: expertIds,
          reason,
        },
      });
    },
    onSuccess: (saved) => {
      setOpen(false);
      setError(null);
      setEditing(null);
      setPassword("");
      setPasswordConfirm("");
      const failed = saved.delegation_errors ?? [];
      setNotice(failed.length ? failed.map((item) => item.message).join(" ") : null);
      refresh();
    },
    onError: (err: Error) => setError(err.message),
  });

  const resetPassword = useMutation({
    mutationFn: async () => {
      if (!resetFor) throw new Error(t("governance.members.cancelled"));
      return governanceRequest<AccountView>(
        `/governance-accounts/${resetFor.member_id}/reset-password`,
        {
          method: "POST",
          body: {
            password,
            password_confirm: passwordConfirm,
            reason,
          },
        },
      );
    },
    onSuccess: (saved) => {
      setResetFor(null);
      setPassword("");
      setPasswordConfirm("");
      setReason("");
      setError(null);
      setNotice(saved.sessions_revoked ? t("governance.members.sessionsRevoked") : null);
      refresh();
    },
    onError: (err: Error) => setError(err.message),
  });

  if (me.data && !allowed) return <ForbiddenPage reasonKey="governance.forbidden.missingRole" />;

  const total = accounts.data?.total ?? 0;
  const lastPage = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="flex h-full flex-col gap-4 overflow-auto p-6">
      {me.data?.member_gate === "off" && (
        <p className="text-sm">{t("governance.members.gateOff")}</p>
      )}
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-medium">{t("governance.members.nav")}</h1>
        <Button
          type="button"
          onClick={() => {
            setEditing(null);
            setUsername("");
            setDisplayName("");
            setPassword("");
            setPasswordConfirm("");
            setRoles(["expert_developer"]);
            setExpertIds([]);
            setInitialExpertIds([]);
            setReason("");
            setError(null);
            setOpen(true);
          }}
        >
          {t("governance.members.open")}
        </Button>
      </div>
      <div className="flex flex-wrap gap-2">
        <Input
          value={q}
          onChange={(event) => {
            setPage(1);
            setQ(event.target.value);
          }}
          placeholder={t("governance.members.search")}
          aria-label={t("governance.members.search")}
        />
        <select
          value={role}
          aria-label={t("governance.members.roles")}
          onChange={(event) => {
            setPage(1);
            setRole(event.target.value);
          }}
        >
          <option value="">{t("governance.members.roles")}</option>
          {ROLES.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
        <select
          value={status}
          aria-label={t("governance.members.status")}
          onChange={(event) => {
            setPage(1);
            setStatus(event.target.value);
          }}
        >
          <option value="">{t("governance.members.status")}</option>
          <option value="pending_password">{t("governance.members.pendingPassword")}</option>
          <option value="active">{t("governance.members.active")}</option>
          <option value="suspended">{t("governance.members.suspended")}</option>
        </select>
      </div>
      {accounts.isError && (
        <p className="text-destructive text-sm">{(accounts.error as Error).message}</p>
      )}
      {error && <p className="text-destructive text-sm">{error}</p>}
      {notice && <p className="text-sm">{notice}</p>}
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>{t("governance.members.username")}</TableHead>
            <TableHead>{t("governance.members.displayName")}</TableHead>
            <TableHead>{t("governance.members.roles")}</TableHead>
            <TableHead>{t("governance.members.status")}</TableHead>
            <TableHead>{t("governance.members.experts")}</TableHead>
            <TableHead>{t("governance.members.mapping")}</TableHead>
            <TableHead />
          </TableRow>
        </TableHeader>
        <TableBody>
          {(accounts.data?.items ?? []).map((account) => (
            <TableRow key={account.member_id}>
              <TableCell>{account.username}</TableCell>
              <TableCell>{account.display_name}</TableCell>
              <TableCell>{account.platform_roles.join(", ")}</TableCell>
              <TableCell>{statusLabel(t, account.status)}</TableCell>
              <TableCell>{account.expert_ids.map(expertName).join(", ")}</TableCell>
              <TableCell>
                {account.mapping_status}
                {account.native_user_id ? ` · ${account.native_user_id}` : ""}
              </TableCell>
              <TableCell className="text-right">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setEditing(account);
                    setUsername(account.username ?? "");
                    setDisplayName(account.display_name ?? "");
                    setPassword("");
                    setPasswordConfirm("");
                    setRoles(account.platform_roles);
                    setExpertIds(account.expert_ids);
                    setInitialExpertIds(account.expert_ids);
                    setReason("");
                    setOpen(true);
                  }}
                >
                  {t("governance.members.edit")}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setAuditFor(account.member_id)}>
                  {t("governance.members.audit")}
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    setPassword("");
                    setPasswordConfirm("");
                    setReason("");
                    setResetFor(account);
                  }}
                >
                  {t("governance.members.reset")}
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    const next = account.status === "suspended" ? "active" : "suspended";
                    const typed = window.prompt(t("governance.authz.reason"), "");
                    if (!typed) return;
                    governanceRequest(`/platform-members/${account.member_id}`, {
                      method: "PATCH",
                      body: {
                        expected_version: account.version,
                        status: next,
                        reason: typed,
                      },
                    })
                      .then(refresh)
                      .catch((err: Error) => setError(err.message));
                  }}
                >
                  {account.status === "suspended"
                    ? t("governance.members.restore")
                    : t("governance.members.suspend")}
                </Button>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <div className="flex items-center gap-2 text-sm">
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={page <= 1}
          onClick={() => setPage((current) => current - 1)}
        >
          {page}
        </Button>
        <span>
          {t("governance.members.page")} {page} / {lastPage}
        </span>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={page >= lastPage}
          onClick={() => setPage((current) => current + 1)}
        >
          {page + 1}
        </Button>
      </div>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {editing ? t("governance.members.edit") : t("governance.members.open")}
            </DialogTitle>
          </DialogHeader>
          {!editing && (
            <>
              <label className="text-sm">
                {t("governance.members.username")}
                <Input
                  value={username}
                  autoComplete="off"
                  onChange={(event) => setUsername(event.target.value)}
                />
              </label>
              <label className="text-sm">
                {t("governance.members.displayName")}
                <Input
                  value={displayName}
                  onChange={(event) => setDisplayName(event.target.value)}
                />
              </label>
              <label className="text-sm">
                {t("governance.members.password")}
                <Input
                  type="password"
                  value={password}
                  autoComplete="new-password"
                  onChange={(event) => setPassword(event.target.value)}
                />
              </label>
              <label className="text-sm">
                {t("governance.members.confirmPassword")}
                <Input
                  type="password"
                  value={passwordConfirm}
                  autoComplete="new-password"
                  onChange={(event) => setPasswordConfirm(event.target.value)}
                />
              </label>
            </>
          )}
          {ROLES.map((roleName) => (
            <label key={roleName} className="mr-3 text-sm">
              <input
                type="checkbox"
                checked={roles.includes(roleName)}
                onChange={(event) =>
                  setRoles((current) =>
                    event.target.checked
                      ? [...current, roleName]
                      : current.filter((value) => value !== roleName),
                  )
                }
              />{" "}
              {roleName}
            </label>
          ))}
          <div className="max-h-40 overflow-auto text-sm">
            {choices.map((expert) => (
              <label key={expert.expert_id} className="block">
                <input
                  type="checkbox"
                  checked={expertIds.includes(expert.expert_id)}
                  disabled={expert.status === "archived"}
                  onChange={(event) =>
                    setExpertIds((current) =>
                      event.target.checked
                        ? [...current, expert.expert_id]
                        : current.filter((value) => value !== expert.expert_id),
                    )
                  }
                />{" "}
                {expert.name} ({expert.status})
              </label>
            ))}
          </div>
          <Input
            value={reason}
            placeholder={t("governance.authz.reason")}
            aria-label={t("governance.authz.reason")}
            onChange={(event) => setReason(event.target.value)}
          />
          <DialogFooter>
            <Button
              type="button"
              disabled={save.isPending || !reason.trim()}
              onClick={() => save.mutate()}
            >
              {t("governance.authz.save")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={!!resetFor} onOpenChange={(next) => !next && setResetFor(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("governance.members.resetTitle")}</DialogTitle>
          </DialogHeader>
          <p className="text-sm">{resetFor?.username}</p>
          <label className="text-sm">
            {t("governance.members.newPassword")}
            <Input
              type="password"
              value={password}
              autoComplete="new-password"
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          <label className="text-sm">
            {t("governance.members.confirmPassword")}
            <Input
              type="password"
              value={passwordConfirm}
              autoComplete="new-password"
              onChange={(event) => setPasswordConfirm(event.target.value)}
            />
          </label>
          <Input
            value={reason}
            placeholder={t("governance.authz.reason")}
            aria-label={t("governance.authz.reason")}
            onChange={(event) => setReason(event.target.value)}
          />
          <DialogFooter>
            <Button
              type="button"
              disabled={resetPassword.isPending || !reason.trim()}
              onClick={() => resetPassword.mutate()}
            >
              {t("governance.members.reset")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={!!auditFor} onOpenChange={(next) => !next && setAuditFor(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("governance.members.audit")}</DialogTitle>
          </DialogHeader>
          <ul className="text-sm">
            {(audit.data?.items ?? []).map((row) => (
              <li key={row.id}>
                {row.action}: {row.reason || "—"}
              </li>
            ))}
          </ul>
        </DialogContent>
      </Dialog>
    </div>
  );
}
