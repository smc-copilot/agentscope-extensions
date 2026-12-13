import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleAlert } from "lucide-react";
import { useMemo, useState } from "react";
import { useParams } from "react-router-dom";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useTranslation } from "@/i18n/useI18n";

import type { Grant, Permission, SubjectType } from "../api/downstream";
import { downstreamApi } from "../api/downstream";
import { governanceApi } from "../api/client";
import { ExpertContextHeader } from "../components/ExpertContextHeader";
import { errorMessage } from "../lib/errors";

const EMPLOYEE_PERMS: Permission[] = ["expert:discover", "expert:invoke"];

function toIso(local: string): string | undefined {
  if (!local) return undefined;
  const parsed = new Date(local);
  if (Number.isNaN(parsed.getTime())) return undefined;
  return parsed.toISOString();
}

export function ExpertAuthorizationsPage() {
  const { expertId = "" } = useParams();
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [subjectType, setSubjectType] = useState<SubjectType | "">("");
  const [permission, setPermission] = useState<Permission | "">("");
  const [status, setStatus] = useState("");
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [picked, setPicked] = useState<{
    type: SubjectType;
    id: string;
    memberStatus?: string | null;
    mappingStatus?: string | null;
  } | null>(null);
  const [perms, setPerms] = useState<Permission[]>(["expert:discover"]);
  const [reason, setReason] = useState("");
  const [validFrom, setValidFrom] = useState("");
  const [validUntil, setValidUntil] = useState("");
  const [effect, setEffect] = useState<"allow" | "deny">("allow");
  const [createError, setCreateError] = useState<string | null>(null);
  const [previewId, setPreviewId] = useState<string | null>(null);
  const [checkEmployee, setCheckEmployee] = useState("");

  const expert = useQuery({
    queryKey: ["governance", "expert", expertId],
    queryFn: ({ signal }) => governanceApi.getExpert(expertId, true, signal),
    enabled: !!expertId,
  });
  const grants = useQuery({
    queryKey: ["governance", "grants", expertId],
    queryFn: ({ signal }) => downstreamApi.listGrants(expertId, signal),
    enabled: !!expertId,
  });
  const subjects = useQuery({
    queryKey: ["governance", "subjects", expertId, query],
    queryFn: ({ signal }) =>
      downstreamApi.searchSubjects({ expertId, q: query || undefined }, signal),
    enabled: open && query.trim().length > 0,
  });
  const preview = useQuery({
    queryKey: ["governance", "revoke-preview", previewId],
    queryFn: ({ signal }) => downstreamApi.revokePreview(previewId ?? "", signal),
    enabled: !!previewId,
  });
  const effective = useQuery({
    queryKey: ["governance", "effective", expertId, checkEmployee],
    queryFn: ({ signal }) =>
      downstreamApi.effectiveAccess(expertId, checkEmployee, signal),
    enabled: false,
  });

  const filtered = useMemo(
    () =>
      (grants.data ?? []).filter((grant) => {
        if (subjectType && grant.subject_type !== subjectType) return false;
        if (permission && grant.permission !== permission) return false;
        if (status && grant.status !== status) return false;
        return true;
      }),
    [grants.data, subjectType, permission, status],
  );

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["governance", "grants", expertId] });
  };

  const create = useMutation({
    mutationFn: async () => {
      if (!picked) throw new Error("subject required");
      const failures: string[] = [];
      for (const item of perms) {
        try {
          await downstreamApi.createGrant(expertId, {
            subject_type: picked.type,
            subject_id: picked.id,
            permission: item,
            reason: reason || undefined,
            valid_from: toIso(validFrom),
            valid_until: toIso(validUntil),
            effect,
          });
        } catch (err) {
          failures.push(`${item}: ${errorMessage(err, "failed")}`);
        }
      }
      if (failures.length) throw new Error(failures.join("; "));
    },
    onSuccess: () => {
      setOpen(false);
      setCreateError(null);
      refresh();
    },
    onError: (err) => setCreateError(errorMessage(err, t("governance.errors.downstreamFailed"))),
  });

  const revoke = useMutation({
    mutationFn: (grantId: string) => downstreamApi.revokeGrant(grantId),
    onSuccess: () => {
      setPreviewId(null);
      refresh();
    },
  });

  return (
    <div className="flex h-full flex-col gap-4 overflow-auto p-6">
      <ExpertContextHeader
        expertId={expertId}
        expert={expert.data}
        titleKey="governance.detail.authorizations"
      />
      <div className="flex flex-wrap items-end gap-2">
        <label className="text-sm">
          {t("governance.authz.subjectType")}
          <select
            className="border-input bg-background mt-1 block rounded-md border px-2 py-1"
            value={subjectType}
            onChange={(event) => setSubjectType(event.target.value as SubjectType | "")}
          >
            <option value="">{t("governance.authz.any")}</option>
            <option value="employee">employee</option>
            <option value="department">department</option>
            <option value="role">role</option>
          </select>
        </label>
        <label className="text-sm">
          {t("governance.authz.permission")}
          <select
            className="border-input bg-background mt-1 block rounded-md border px-2 py-1"
            value={permission}
            onChange={(event) => setPermission(event.target.value as Permission | "")}
          >
            <option value="">{t("governance.authz.any")}</option>
            {EMPLOYEE_PERMS.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          {t("governance.authz.status")}
          <select
            className="border-input bg-background mt-1 block rounded-md border px-2 py-1"
            value={status}
            onChange={(event) => setStatus(event.target.value)}
          >
            <option value="">{t("governance.authz.any")}</option>
            <option value="active">active</option>
            <option value="revoked">revoked</option>
            <option value="expired">expired</option>
            <option value="denied">denied</option>
          </select>
        </label>
        <Button type="button" onClick={() => setOpen(true)}>
          {t("governance.authz.add")}
        </Button>
      </div>

      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          const employee = new FormData(event.currentTarget).get("employee");
          if (typeof employee === "string" && employee) {
            setCheckEmployee(employee);
            void effective.refetch();
          }
        }}
      >
        <label className="text-sm">
          {t("governance.authz.checkEmployee")}
          <Input name="employee" className="mt-1" required />
        </label>
        <Button type="submit" variant="outline" disabled={effective.isFetching}>
          {t("governance.authz.check")}
        </Button>
      </form>
      {effective.data && (
        <p className="text-sm">
          discover={effective.data.discover.result} invoke={effective.data.invoke.result}
          {effective.data.invoke.reason ? ` (${effective.data.invoke.reason})` : ""}
        </p>
      )}

      {(grants.error || revoke.error || createError) && (
        <Alert variant="destructive">
          <CircleAlert />
          <AlertDescription>
            {createError ??
              errorMessage(grants.error ?? revoke.error, t("governance.errors.downstreamFailed"))}
          </AlertDescription>
        </Alert>
      )}

      {grants.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : filtered.length === 0 ? (
        <p className="text-muted-foreground text-sm">{t("governance.authz.empty")}</p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("governance.authz.subject")}</TableHead>
              <TableHead>{t("governance.authz.permission")}</TableHead>
              <TableHead>{t("governance.authz.status")}</TableHead>
              <TableHead>{t("governance.authz.until")}</TableHead>
              <TableHead className="text-right" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {filtered.map((grant: Grant) => (
              <TableRow key={grant.grant_id}>
                <TableCell>
                  {grant.subject_type}:{grant.subject_id}
                </TableCell>
                <TableCell>{grant.permission}</TableCell>
                <TableCell>
                  <Badge variant={grant.status === "active" ? "default" : "secondary"}>
                    {grant.status}
                  </Badge>
                </TableCell>
                <TableCell>{grant.valid_until ?? "—"}</TableCell>
                <TableCell className="text-right">
                  {grant.status === "active" && (
                    <Button size="sm" variant="outline" onClick={() => setPreviewId(grant.grant_id)}>
                      {t("governance.authz.revoke")}
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("governance.authz.add")}</DialogTitle>
          </DialogHeader>
          <Input
            value={query}
            placeholder={t("governance.authz.search")}
            onChange={(event) => {
              setQuery(event.target.value);
              setPicked(null);
            }}
          />
          <ul className="max-h-40 overflow-auto text-sm">
            {(subjects.data?.items ?? [])
              .filter((item) => item.selectable)
              .map((item) => (
                <li key={`${item.subject_type}:${item.subject_id}`}>
                  <button
                    type="button"
                    className="hover:bg-muted w-full rounded px-2 py-1 text-left"
                    onClick={() =>
                      setPicked({
                        type: item.subject_type as SubjectType,
                        id: item.subject_id,
                        memberStatus: item.member_status,
                        mappingStatus: item.mapping_status,
                      })
                    }
                  >
                    {item.display_name || item.subject_id} ({item.subject_type})
                  </button>
                </li>
              ))}
          </ul>
          {picked && (
            <p className="text-sm">
              {t("governance.authz.selected")}: {picked.type}:{picked.id}
              {picked.memberStatus ? ` · ${picked.memberStatus}` : ""}
              {picked.mappingStatus ? ` · ${picked.mappingStatus}` : ""}
            </p>
          )}
          {EMPLOYEE_PERMS.map((item) => (
            <label key={item} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={perms.includes(item)}
                onChange={(event) =>
                  setPerms((current) =>
                    event.target.checked
                      ? [...current, item]
                      : current.filter((value) => value !== item),
                  )
                }
              />
              {item}
            </label>
          ))}
          <Input value={reason} placeholder={t("governance.authz.reason")} onChange={(e) => setReason(e.target.value)} />
          <Input type="datetime-local" value={validFrom} onChange={(e) => setValidFrom(e.target.value)} />
          <Input type="datetime-local" value={validUntil} onChange={(e) => setValidUntil(e.target.value)} />
          <select value={effect} onChange={(e) => setEffect(e.target.value as "allow" | "deny")}>
            <option value="allow">allow</option>
            <option value="deny">deny</option>
          </select>
          <DialogFooter>
            <Button
              type="button"
              disabled={!picked || perms.length === 0 || create.isPending}
              onClick={() => create.mutate()}
            >
              {t("governance.authz.save")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!previewId} onOpenChange={(next) => !next && setPreviewId(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("governance.authz.revoke")}</DialogTitle>
          </DialogHeader>
          {preview.isPending ? (
            <Skeleton className="h-16 w-full" />
          ) : (
            <p className="text-sm">
              {preview.data?.invoke.would_allow
                ? t("governance.authz.stillCallable")
                : t("governance.authz.invokeGone")}
            </p>
          )}
          <DialogFooter>
            <Button
              type="button"
              variant="destructive"
              disabled={!previewId || revoke.isPending}
              onClick={() => previewId && revoke.mutate(previewId)}
            >
              {t("governance.authz.confirmRevoke")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
