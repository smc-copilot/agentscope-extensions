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
import { downstreamApi } from "../api/downstream";
import { useMe } from "../session/AdminSession";
import { ForbiddenPage } from "./ForbiddenPage";

interface MemberView {
  member_id: string;
  external_subject: string;
  display_name: string | null;
  dept_id?: string | null;
  status: string;
  version: number;
  mapping_status: string;
  platform_roles: string[];
  expert_ids: string[];
}

const ROLES = ["platform_admin", "expert_developer", "employee"] as const;

function sameIds(left: string[], right: string[]): boolean {
  const a = [...left].sort();
  const b = [...right].sort();
  return a.length === b.length && a.every((value, index) => value === b[index]);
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
  const [mapping, setMapping] = useState("");
  const [open, setOpen] = useState(false);
  const [subject, setSubject] = useState("");
  const [roles, setRoles] = useState<string[]>(["expert_developer"]);
  const [expertIds, setExpertIds] = useState<string[]>([]);
  const [initialExpertIds, setInitialExpertIds] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [editing, setEditing] = useState<MemberView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [auditFor, setAuditFor] = useState<string | null>(null);

  const members = useQuery({
    queryKey: ["governance", "members", q, role, status, mapping],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams();
      if (q) params.set("q", q);
      if (role) params.set("role", role);
      if (status) params.set("status", status);
      if (mapping) params.set("mapping_status", mapping);
      return governanceRequest<{ items: MemberView[]; total: number }>(
        `/platform-members?${params.toString()}`,
        { signal },
      );
    },
    enabled: !!allowed,
  });
  const directory = useQuery({
    queryKey: ["governance", "provision", subject],
    queryFn: ({ signal }) =>
      downstreamApi.searchSubjects(
        { q: subject, subjectType: "employee", purpose: "provision" },
        signal,
      ),
    enabled: open && !editing && subject.trim().length > 0,
  });
  const experts = useQuery({
    queryKey: ["governance", "member-experts"],
    queryFn: ({ signal }) =>
      governanceApi.overview({ page: 1, page_size: 100, include_archived: true }, signal),
    enabled: open,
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

  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: ["governance", "members"] });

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
        return governanceRequest<MemberView>(`/platform-members/${editing.member_id}`, {
          method: "PATCH",
          body,
        });
      }
      return governanceRequest<MemberView>("/platform-members", {
        method: "POST",
        body: {
          external_subject: subject,
          roles,
          expert_ids: expertIds,
          reason,
        },
      });
    },
    onSuccess: () => {
      setOpen(false);
      setError(null);
      setEditing(null);
      refresh();
    },
    onError: (err: Error) => setError(err.message),
  });

  if (me.data && !allowed) return <ForbiddenPage reasonKey="governance.forbidden.missingRole" />;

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
            setSubject("");
            setRoles(["expert_developer"]);
            setExpertIds([]);
            setInitialExpertIds([]);
            setReason("");
            setOpen(true);
          }}
        >
          {t("governance.members.open")}
        </Button>
      </div>
      <div className="flex flex-wrap gap-2">
        <Input value={q} onChange={(event) => setQ(event.target.value)} placeholder={t("governance.members.search")} />
        <select value={role} onChange={(event) => setRole(event.target.value)}>
          <option value="">{t("governance.members.roles")}</option>
          {ROLES.map((item) => (
            <option key={item} value={item}>{item}</option>
          ))}
        </select>
        <select value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">{t("governance.members.status")}</option>
          <option value="active">active</option>
          <option value="suspended">suspended</option>
        </select>
        <select value={mapping} onChange={(event) => setMapping(event.target.value)}>
          <option value="">{t("governance.members.mapping")}</option>
          <option value="mapped">mapped</option>
          <option value="unmapped">unmapped</option>
          <option value="conflict">conflict</option>
          <option value="unverifiable">unverifiable</option>
        </select>
      </div>
      {error && <p className="text-destructive text-sm">{error}</p>}
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>{t("governance.members.subject")}</TableHead>
            <TableHead>{t("governance.members.roles")}</TableHead>
            <TableHead>{t("governance.members.status")}</TableHead>
            <TableHead />
          </TableRow>
        </TableHeader>
        <TableBody>
          {(members.data?.items ?? []).map((member) => (
            <TableRow key={member.member_id}>
              <TableCell>
                {member.display_name || member.external_subject}
                <span className="text-muted-foreground ml-2 text-xs">
                  {member.mapping_status}
                  {member.dept_id ? ` · ${member.dept_id}` : ""}
                </span>
              </TableCell>
              <TableCell>{member.platform_roles.join(", ")}</TableCell>
              <TableCell>{member.status}</TableCell>
              <TableCell className="text-right">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setEditing(member);
                    setSubject(member.external_subject);
                    setRoles(member.platform_roles);
                    setExpertIds(member.expert_ids);
                    setInitialExpertIds(member.expert_ids);
                    setReason("");
                    setOpen(true);
                  }}
                >
                  {t("governance.members.edit")}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setAuditFor(member.member_id)}>
                  {t("governance.members.audit")}
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    const next = member.status === "active" ? "suspended" : "active";
                    const typed = window.prompt(t("governance.authz.reason"), "");
                    if (!typed) return;
                    governanceRequest(`/platform-members/${member.member_id}`, {
                      method: "PATCH",
                      body: {
                        expected_version: member.version,
                        status: next,
                        reason: typed,
                      },
                    })
                      .then(refresh)
                      .catch((err: Error) => setError(err.message));
                  }}
                >
                  {member.status === "active"
                    ? t("governance.members.suspend")
                    : t("governance.members.restore")}
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    governanceRequest(
                      `/platform-members/${member.member_id}/refresh-identity`,
                      { method: "POST" },
                    )
                      .then(refresh)
                      .catch((err: Error) => setError(err.message))
                  }
                >
                  {t("governance.members.refresh")}
                </Button>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {editing ? t("governance.members.edit") : t("governance.members.open")}
            </DialogTitle>
          </DialogHeader>
          {!editing && (
            <>
              <Input value={subject} onChange={(event) => setSubject(event.target.value)} />
              <ul className="max-h-32 overflow-auto text-sm">
                {(directory.data?.items ?? [])
                  .filter((item) => item.selectable)
                  .map((item) => (
                    <li key={item.subject_id}>
                      <button
                        type="button"
                        className="w-full px-2 py-1 text-left"
                        onClick={() => setSubject(item.subject_id)}
                      >
                        {item.display_name || item.subject_id}
                        {item.dept_id ? ` · ${item.dept_id}` : ""}
                        {item.member_status ? ` (${item.member_status})` : ""}
                      </button>
                    </li>
                  ))}
              </ul>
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
            onChange={(event) => setReason(event.target.value)}
          />
          <DialogFooter>
            <Button type="button" disabled={save.isPending || !reason.trim()} onClick={() => save.mutate()}>
              {t("governance.authz.save")}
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
