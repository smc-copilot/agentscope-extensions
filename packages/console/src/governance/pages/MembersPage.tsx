import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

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

import { governanceRequest } from "../api/client";
import { downstreamApi } from "../api/downstream";
import { useMe } from "../session/AdminSession";
import { ForbiddenPage } from "./ForbiddenPage";

interface MemberView {
  member_id: string;
  external_subject: string;
  display_name: string | null;
  status: string;
  version: number;
  mapping_status: string;
  platform_roles: string[];
  expert_ids: string[];
}

const ROLES = ["platform_admin", "expert_developer", "employee"] as const;

export function MembersPage() {
  const { t } = useTranslation();
  const me = useMe();
  const queryClient = useQueryClient();
  const allowed =
    me.data?.roles.includes("platform_admin") ||
    me.data?.platform_roles?.includes("platform_admin");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [subject, setSubject] = useState("");
  const [roles, setRoles] = useState<string[]>(["expert_developer"]);
  const [expertId, setExpertId] = useState("");
  const [reason, setReason] = useState("");
  const [editing, setEditing] = useState<MemberView | null>(null);
  const [error, setError] = useState<string | null>(null);

  const members = useQuery({
    queryKey: ["governance", "members", q],
    queryFn: ({ signal }) =>
      governanceRequest<{ items: MemberView[] }>(
        `/platform-members?q=${encodeURIComponent(q)}`,
        { signal },
      ),
    enabled: !!allowed,
  });
  const directory = useQuery({
    queryKey: ["governance", "provision", subject],
    queryFn: ({ signal }) =>
      downstreamApi.searchSubjects(
        { q: subject, subjectType: "employee", purpose: "provision" },
        signal,
      ),
    enabled: open && subject.trim().length > 0,
  });

  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: ["governance", "members"] });

  const save = useMutation({
    mutationFn: async () => {
      if (editing) {
        return governanceRequest<MemberView>(`/platform-members/${editing.member_id}`, {
          method: "PATCH",
          body: {
            expected_version: editing.version,
            roles,
            expert_ids: expertId ? [expertId] : [],
            reason,
          },
        });
      }
      return governanceRequest<MemberView>("/platform-members", {
        method: "POST",
        body: {
          external_subject: subject,
          roles,
          expert_ids: expertId ? [expertId] : [],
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
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-medium">{t("governance.members.nav")}</h1>
        <Button
          type="button"
          onClick={() => {
            setEditing(null);
            setSubject("");
            setRoles(["expert_developer"]);
            setOpen(true);
          }}
        >
          {t("governance.members.open")}
        </Button>
      </div>
      <Input value={q} onChange={(event) => setQ(event.target.value)} placeholder={t("governance.members.search")} />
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
                <span className="text-muted-foreground ml-2 text-xs">{member.mapping_status}</span>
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
                    setExpertId(member.expert_ids[0] ?? "");
                    setOpen(true);
                  }}
                >
                  {t("governance.members.edit")}
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    governanceRequest(`/platform-members/${member.member_id}`, {
                      method: "PATCH",
                      body: {
                        expected_version: member.version,
                        status: member.status === "active" ? "suspended" : "active",
                        reason: member.status === "active" ? "suspend" : "restore",
                      },
                    }).then(refresh)
                  }
                >
                  {member.status === "active"
                    ? t("governance.members.suspend")
                    : t("governance.members.restore")}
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
                {(directory.data?.items ?? []).map((item) => (
                  <li key={item.subject_id}>
                    <button
                      type="button"
                      className="w-full px-2 py-1 text-left"
                      onClick={() => setSubject(item.subject_id)}
                    >
                      {item.display_name || item.subject_id}
                      {item.member_status ? ` (${item.member_status})` : ""}
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
          {ROLES.map((role) => (
            <label key={role} className="mr-3 text-sm">
              <input
                type="checkbox"
                checked={roles.includes(role)}
                onChange={(event) =>
                  setRoles((current) =>
                    event.target.checked
                      ? [...current, role]
                      : current.filter((value) => value !== role),
                  )
                }
              />{" "}
              {role}
            </label>
          ))}
          <Input
            value={expertId}
            placeholder={t("governance.members.expert")}
            onChange={(event) => setExpertId(event.target.value)}
          />
          <Input value={reason} placeholder={t("governance.authz.reason")} onChange={(event) => setReason(event.target.value)} />
          <DialogFooter>
            <Button type="button" disabled={save.isPending} onClick={() => save.mutate()}>
              {t("governance.authz.save")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
