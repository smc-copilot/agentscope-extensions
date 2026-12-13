import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleAlert } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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

import { governanceApi } from "../api/client";
import {
  downstreamApi,
  type ResourceCatalog,
  type ResourceItem,
} from "../api/downstream";
import { ExpertContextHeader } from "../components/ExpertContextHeader";
import { errorMessage } from "../lib/errors";

type Selection = { kind: string; resource_ref: string };

function selectionKey(item: Selection): string {
  return `${item.kind}::${item.resource_ref}`;
}

function catalogSections(catalog: ResourceCatalog | undefined) {
  if (!catalog) return [];
  return [
    {
      kind: "SKILL",
      entries: catalog.skills,
      reason: catalog.skills.length ? "" : "",
    },
    {
      kind: "READONLY_ASSET",
      entries: catalog.readonly_assets,
      reason: catalog.readonly_assets.length ? "" : "",
    },
    {
      kind: "MCP",
      entries: catalog.mcp.available ? catalog.mcp.items : [],
      reason: catalog.mcp.available ? "" : catalog.mcp.reason,
    },
    {
      kind: "KNOWLEDGE",
      entries: catalog.knowledge.available ? catalog.knowledge.items : [],
      reason: catalog.knowledge.available ? "" : catalog.knowledge.reason,
    },
    {
      kind: "RUNTIME",
      entries: catalog.runtime.available ? catalog.runtime.items : [],
      reason: catalog.runtime.available ? "" : catalog.runtime.reason,
    },
  ];
}

function itemKeys(items: ResourceItem[]): Set<string> {
  return new Set(items.map((item) => selectionKey(item)));
}

function ItemTable({ items }: { items: ResourceItem[] }) {
  const { t } = useTranslation();
  if (items.length === 0) {
    return <p className="text-muted-foreground text-sm">{t("governance.resources.noItems")}</p>;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>{t("governance.resources.kind")}</TableHead>
          <TableHead>{t("governance.resources.ref")}</TableHead>
          <TableHead>{t("governance.resources.required")}</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((item, index) => (
          <TableRow key={item.item_id ?? `${item.kind}-${index}`}>
            <TableCell>{item.kind}</TableCell>
            <TableCell className="max-w-xs truncate">{item.resource_ref}</TableCell>
            <TableCell>{t(item.required ? "common.yes" : "common.no")}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

/**
 * Runtime resources for one expert: pick catalog entries, save a draft,
 * validate, then activate. Old session locks are not rewritten from here.
 */
export function ExpertResourcesPage() {
  const { expertId = "" } = useParams();
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<Selection[]>([]);
  const [hydrated, setHydrated] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [issues, setIssues] = useState<string[]>([]);
  const [confirmActivate, setConfirmActivate] = useState(false);
  const [detailId, setDetailId] = useState<string | null>(null);

  const expert = useQuery({
    queryKey: ["governance", "expert", expertId],
    queryFn: ({ signal }) => governanceApi.getExpert(expertId, true, signal),
    enabled: !!expertId,
  });
  const plan = useQuery({
    queryKey: ["governance", "resources", expertId],
    queryFn: ({ signal }) => downstreamApi.getResourcePlan(expertId, signal),
    enabled: !!expertId,
  });
  const catalog = useQuery({
    queryKey: ["governance", "resource-catalog", expertId],
    queryFn: ({ signal }) => downstreamApi.resourceCatalog(expertId, signal),
    enabled: !!expertId,
  });
  const revisions = useQuery({
    queryKey: ["governance", "resource-revisions", expertId],
    queryFn: ({ signal }) => downstreamApi.listResourceRevisions(expertId, signal),
    enabled: !!expertId,
  });
  const assemblies = useQuery({
    queryKey: ["governance", "assemblies", expertId],
    queryFn: ({ signal }) => downstreamApi.listAssemblies(expertId, signal),
    enabled: !!expertId,
  });
  const detail = useQuery({
    queryKey: ["governance", "assembly", detailId],
    queryFn: ({ signal }) => downstreamApi.getAssembly(detailId ?? "", signal),
    enabled: !!detailId,
  });

  useEffect(() => {
    if (hydrated || !plan.data) return;
    const source = plan.data.draft_items ?? [];
    setSelected(source.map((item) => ({ kind: item.kind, resource_ref: item.resource_ref })));
    setHydrated(true);
  }, [hydrated, plan.data]);

  const refreshPlan = () => {
    void queryClient.invalidateQueries({ queryKey: ["governance", "resources", expertId] });
    void queryClient.invalidateQueries({
      queryKey: ["governance", "resource-revisions", expertId],
    });
  };

  const saveDraft = useMutation({
    mutationFn: () => {
      const current = plan.data;
      return downstreamApi.saveResourceDraft(expertId, {
        base_revision: current?.active_revision ?? 0,
        draft_revision: current?.draft_revision ?? null,
        items: selected.map((item) => {
          const entry = catalogSections(catalog.data)
            .flatMap((section) => section.entries)
            .find((candidate) => candidate.resource_ref === item.resource_ref);
          return {
            kind: item.kind,
            resource_ref: item.resource_ref,
            source: entry?.source ?? "catalog",
            version: entry?.version ?? "",
            required: true,
          };
        }),
      });
    },
    onSuccess: () => {
      setMessage(t("governance.resources.saveDraft"));
      setIssues([]);
      refreshPlan();
    },
    onError: (err: Error) => setMessage(err.message),
  });

  const validate = useMutation({
    mutationFn: () => downstreamApi.validateResourcePlan(expertId),
    onSuccess: (result) => {
      setIssues(result.valid ? [] : result.issues.map((issue) => issue.message));
      setMessage(result.valid ? result.plan_digest ?? "" : t("governance.resources.validationIssues"));
      refreshPlan();
    },
    onError: (err: Error) => setMessage(err.message),
  });

  const activate = useMutation({
    mutationFn: async () => {
      const result = await downstreamApi.validateResourcePlan(expertId);
      if (!result.valid || !result.plan_digest) {
        setIssues(result.issues.map((issue) => issue.message));
        throw new Error(t("governance.resources.validationIssues"));
      }
      return downstreamApi.activateResourcePlan(expertId, result.plan_digest);
    },
    onSuccess: () => {
      setConfirmActivate(false);
      setMessage(t("governance.resources.activate"));
      setSelected([]);
      refreshPlan();
    },
    onError: (err: Error) => setMessage(err.message),
  });

  const copyRevision = useMutation({
    mutationFn: (revision: number) => downstreamApi.draftFromRevision(expertId, revision),
    onSuccess: (next) => {
      setSelected(
        (next.draft_items ?? []).map((item) => ({
          kind: item.kind,
          resource_ref: item.resource_ref,
        })),
      );
      setMessage(t("governance.resources.useAsDraft"));
      refreshPlan();
    },
    onError: (err: Error) => setMessage(err.message),
  });

  const retry = useMutation({
    mutationFn: (assemblyId: string) => downstreamApi.retryAssembly(assemblyId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["governance", "assemblies", expertId] });
      void queryClient.invalidateQueries({ queryKey: ["governance", "assembly", detailId] });
    },
    onError: (err: Error) => setMessage(err.message),
  });

  const activeItems = plan.data?.active_items ?? [];
  const draftItems = plan.data?.draft_items ?? [];
  const diff = useMemo(() => {
    const active = itemKeys(activeItems);
    const draft = itemKeys(draftItems);
    return {
      added: [...draft].filter((key) => !active.has(key)),
      removed: [...active].filter((key) => !draft.has(key)),
    };
  }, [activeItems, draftItems]);

  const toggle = (item: Selection, checked: boolean) => {
    setSelected((current) => {
      const key = selectionKey(item);
      if (checked) {
        return current.some((entry) => selectionKey(entry) === key) ? current : [...current, item];
      }
      return current.filter((entry) => selectionKey(entry) !== key);
    });
  };

  return (
    <div className="flex h-full flex-col gap-4 overflow-auto p-6">
      <ExpertContextHeader
        expertId={expertId}
        expert={expert.data}
        titleKey="governance.detail.resources"
      />

      {message && <p className="text-sm">{message}</p>}
      {plan.isError && (
        <Alert variant="destructive">
          <CircleAlert />
          <AlertDescription>
            {errorMessage(plan.error, t("governance.errors.downstreamFailed"))}
          </AlertDescription>
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">{t("governance.resources.plan")}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {catalog.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : (
            catalogSections(catalog.data).map((section) => (
              <div key={section.kind} className="flex flex-col gap-1 text-sm">
                <span className="font-medium">{section.kind}</span>
                {section.reason ? (
                  <p className="text-muted-foreground">
                    {t("governance.resources.catalogUnavailable")}: {section.reason}
                  </p>
                ) : section.entries.length === 0 ? (
                  <p className="text-muted-foreground">{t("governance.resources.noCatalogEntries")}</p>
                ) : (
                  section.entries.map((entry) => {
                    const item = { kind: section.kind, resource_ref: entry.resource_ref };
                    return (
                      <label key={selectionKey(item)}>
                        <input
                          type="checkbox"
                          checked={selected.some((value) => selectionKey(value) === selectionKey(item))}
                          onChange={(event) => toggle(item, event.target.checked)}
                        />{" "}
                        {entry.resource_ref}
                      </label>
                    );
                  })
                )}
              </div>
            ))
          )}
          <div className="flex gap-2">
            <Button type="button" size="sm" onClick={() => saveDraft.mutate()} disabled={saveDraft.isPending}>
              {t("governance.resources.saveDraft")}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => validate.mutate()}
              disabled={validate.isPending}
            >
              {t("governance.resources.validate")}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setConfirmActivate(true)}
            >
              {t("governance.resources.activate")}
            </Button>
          </div>
          {issues.length > 0 && (
            <ul className="text-destructive list-disc pl-5 text-sm">
              {issues.map((issue) => (
                <li key={issue}>{issue}</li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">{t("governance.resources.activeItems")}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <Badge variant="outline">
            {t("governance.resources.activeRevision", {
              value: plan.data?.active_revision ?? "—",
            })}
          </Badge>
          {plan.isPending ? <Skeleton className="h-24 w-full" /> : <ItemTable items={activeItems} />}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">{t("governance.resources.draftItems")}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <Badge variant="outline">
            {t("governance.resources.draftRevision", {
              value: plan.data?.draft_revision ?? "—",
            })}
          </Badge>
          {plan.data?.validation && (
            <p className="text-sm">
              {plan.data.validation.valid ? plan.data.validation.plan_digest : t("governance.resources.validationIssues")}
            </p>
          )}
          {plan.isPending ? <Skeleton className="h-24 w-full" /> : <ItemTable items={draftItems} />}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">{t("governance.resources.history")}</CardTitle>
        </CardHeader>
        <CardContent>
          {(revisions.data ?? []).length === 0 ? (
            <p className="text-muted-foreground text-sm">{t("governance.resources.noItems")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("governance.resources.revision")}</TableHead>
                  <TableHead>{t("governance.resources.state")}</TableHead>
                  <TableHead>{t("governance.resources.expectedDigest")}</TableHead>
                  <TableHead />
                </TableRow>
              </TableHeader>
              <TableBody>
                {(revisions.data ?? []).map((revision) => (
                  <TableRow key={revision.plan_id}>
                    <TableCell>{revision.revision}</TableCell>
                    <TableCell>{revision.status}</TableCell>
                    <TableCell className="max-w-xs truncate">{revision.plan_digest}</TableCell>
                    <TableCell>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => copyRevision.mutate(revision.revision)}
                      >
                        {t("governance.resources.useAsDraft")}
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">{t("governance.resources.assemblies")}</CardTitle>
        </CardHeader>
        <CardContent>
          {assemblies.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : (assemblies.data?.length ?? 0) === 0 ? (
            <p className="text-muted-foreground text-sm">{t("governance.resources.noAssemblies")}</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("governance.resources.session")}</TableHead>
                  <TableHead>{t("governance.resources.state")}</TableHead>
                  <TableHead>{t("governance.resources.revision")}</TableHead>
                  <TableHead />
                </TableRow>
              </TableHeader>
              <TableBody>
                {(assemblies.data ?? []).map((assembly) => (
                  <TableRow key={assembly.assembly_id}>
                    <TableCell className="max-w-xs truncate">{assembly.session_id}</TableCell>
                    <TableCell>{assembly.state}</TableCell>
                    <TableCell>{assembly.revision}</TableCell>
                    <TableCell>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => setDetailId(assembly.assembly_id)}
                      >
                        {t("governance.resources.detail")}
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog open={confirmActivate} onOpenChange={setConfirmActivate}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("governance.resources.diffTitle")}</DialogTitle>
          </DialogHeader>
          <p className="text-sm">{t("governance.resources.confirmActivate")}</p>
          {diff.added.length === 0 && diff.removed.length === 0 ? (
            <p className="text-muted-foreground text-sm">{t("governance.resources.unchanged")}</p>
          ) : (
            <ul className="text-sm">
              {diff.added.map((key) => (
                <li key={`add-${key}`}>
                  {t("governance.resources.added")}: {key}
                </li>
              ))}
              {diff.removed.map((key) => (
                <li key={`del-${key}`}>
                  {t("governance.resources.removed")}: {key}
                </li>
              ))}
            </ul>
          )}
          <DialogFooter>
            <Button type="button" onClick={() => activate.mutate()} disabled={activate.isPending}>
              {t("governance.resources.activate")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!detailId} onOpenChange={(open) => !open && setDetailId(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("governance.resources.detail")}</DialogTitle>
          </DialogHeader>
          {detail.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : detail.data ? (
            <div className="flex flex-col gap-2 text-sm">
              <p>
                {t("governance.resources.expectedDigest")}: {detail.data.plan_digest || "—"}
              </p>
              <p>
                {t("governance.resources.state")}: {detail.data.state}
              </p>
              {(detail.data.items ?? []).map((item) => (
                <div key={item.item_id} className="border-t pt-2">
                  <p>{item.item_id}</p>
                  <p>
                    {t("governance.resources.observedDigest")}: {item.observed_digest || "—"}
                  </p>
                  <p>
                    {t("governance.resources.reason")}: {item.reason_code || "—"}
                  </p>
                </div>
              ))}
              <Button
                type="button"
                size="sm"
                onClick={() => detailId && retry.mutate(detailId)}
                disabled={retry.isPending}
              >
                {t("governance.resources.retry")}
              </Button>
            </div>
          ) : null}
        </DialogContent>
      </Dialog>
    </div>
  );
}
