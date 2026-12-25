import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  ArrowLeft,
  Bug,
  CircleAlert,
  KeyRound,
  Loader2,
  Package,
  Save,
  Settings2,
  Users,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";

import type { AgentView } from "@/api";
import { agentApi } from "@/api/agent";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EditAgentDialog } from "@/components/dialog/EditAgentDialog";
import { Skeleton } from "@/components/ui/skeleton";
import { useTranslation } from "@/i18n/useI18n";

import { governanceApi, request } from "../api/client";
import type { ExpertView, GovernanceItem, RowCapabilities } from "../api/types";
import { BindingSummary } from "../components/BindingSummary";
import { ExpertMetadataForm } from "../components/ExpertMetadataForm";
import { OVERVIEW_QUERY_KEY } from "../hooks/useOverview";
import { useTaxonomy } from "../hooks/useTaxonomy";
import {
  hasErrors,
  validateMetadata,
  type ExpertMetadataValues,
  type MetadataErrors,
} from "../lib/bindForm";
import { allows, canDebugRow } from "../lib/capabilities";
import { bindErrorKey, errorMessage } from "../lib/errors";
import { healthDisplay, reasonKey } from "../lib/relation";
import { useAdminSession } from "../session/AdminSession";
import { ForbiddenPage } from "./ForbiddenPage";

const EXPERT_QUERY_KEY = ["governance", "expert"] as const;

function toMetadata(expert: ExpertView): ExpertMetadataValues {
  return {
    name: expert.name,
    description: expert.description,
    status: expert.status,
    categoryId: expert.category_id ?? null,
    folderId: expert.folder_id ?? null,
    tagIds: [...expert.tag_ids],
  };
}

/**
 * Governance detail for one expert. Two services are written from this
 * page and they never cross: enterprise metadata goes to the Extension
 * with PATCH, the native definition goes to the native API through the
 * native dialog. A native rename does not rewrite the enterprise name.
 */
export function ExpertDetailPage() {
  const { expertId = "" } = useParams();
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { me } = useAdminSession();

  const expertQuery = useQuery({
    queryKey: [...EXPERT_QUERY_KEY, expertId],
    queryFn: ({ signal }) => governanceApi.getExpert(expertId, true, signal),
    enabled: !!expertId,
  });
  const expert = expertQuery.data;

  const { data: taxonomy } = useTaxonomy();
  // Action rights come from the exact expert workbench aggregate, never from a
  // name-filtered overview page that can miss the 101st same-name record.
  const workbenchQuery = useQuery({
    queryKey: ["governance", "workbench", expertId],
    queryFn: ({ signal }) =>
      request<{
        capabilities?: RowCapabilities;
        native?: GovernanceItem["native"];
        owners?: { governance: string; native: string | null };
        health?: string;
      }>(`/experts/${encodeURIComponent(expertId)}/workbench`, { signal }),
    enabled: !!expertId,
  });
  const row = useMemo(() => {
    const bench = workbenchQuery.data;
    if (!bench || !expert) return null;
    return {
      agent_id: expert.agent_id,
      relation: "managed" as const,
      capabilities: bench.capabilities ?? {},
      native: bench.native ?? null,
      expert: {
        expert_id: expert.expert_id,
        name: expert.name,
        description: expert.description,
        owner_id: expert.owner_id,
        status: expert.status,
        tag_ids: expert.tag_ids,
        updated_at: expert.updated_at,
      },
    };
  }, [workbenchQuery.data, expert]);

  const [metadata, setMetadata] = useState<ExpertMetadataValues | null>(null);
  const [errors, setErrors] = useState<MetadataErrors>({});
  const [editNativeOpen, setEditNativeOpen] = useState(false);
  const [archiveOpen, setArchiveOpen] = useState(false);
  const [nativeAgent, setNativeAgent] = useState<AgentView | null>(null);

  useEffect(() => {
    if (expert) setMetadata(toMetadata(expert));
  }, [expert]);

  const folderCategory = useMemo(
    () =>
      Object.fromEntries(
        (taxonomy?.folders ?? []).map((folder) => [folder.id, folder.category_id ?? null]),
      ),
    [taxonomy],
  );

  const save = useMutation({
    mutationFn: (values: ExpertMetadataValues) =>
      governanceApi.updateExpert(expertId, {
        name: values.name.trim(),
        description: values.description.trim(),
        status: values.status,
        category_id: values.categoryId,
        folder_id: values.folderId,
        tag_ids: values.tagIds,
      }),
    onSuccess: (updated) => {
      toast.success(t("governance.detail.saved"));
      queryClient.setQueryData([...EXPERT_QUERY_KEY, expertId], updated);
      void queryClient.invalidateQueries({ queryKey: OVERVIEW_QUERY_KEY });
    },
  });

  const archive = useMutation({
    mutationFn: () => governanceApi.archiveExpert(expertId),
    onSuccess: (updated) => {
      toast.success(t("governance.detail.archived"));
      queryClient.setQueryData([...EXPERT_QUERY_KEY, expertId], updated);
      void queryClient.invalidateQueries({ queryKey: OVERVIEW_QUERY_KEY });
      setArchiveOpen(false);
    },
  });

  // The native record is fetched only when the viewer is cleared to edit
  // it; the detail view itself never needs the full definition.
  const canEditNative = allows(row?.capabilities, "edit_native");
  useEffect(() => {
    if (!canEditNative || !expert?.agent_id || nativeAgent) return;
    let cancelled = false;
    void agentApi
      .list()
      .then((response) => {
        if (cancelled) return;
        setNativeAgent(response.agents.find((a) => a.id === expert.agent_id) ?? null);
      })
      .catch(() => {
        /* the dialog stays disabled; the row already explains why */
      });
    return () => {
      cancelled = true;
    };
  }, [canEditNative, expert?.agent_id, nativeAgent]);

  if (expertQuery.isPending) {
    return (
      <div className="flex flex-col gap-3 p-6">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (expertQuery.error || !expert || !metadata) {
    return <ForbiddenPage reasonKey="governance.detail.notFound" />;
  }

  const archived = expert.status === "archived" || !!expert.deleted_at;
  const health = healthDisplay(expert.binding_health);
  const reason = reasonKey(expert.reason_code ?? row?.reason_code);
  const canEditMetadata = allows(row?.capabilities, "edit_metadata") && !archived;
  const canArchive = allows(row?.capabilities, "archive") && !archived;
  const canDebug = row ? canDebugRow(row) : false;

  const handleSave = () => {
    const found = validateMetadata(metadata, { folderCategory });
    setErrors(found);
    if (hasErrors(found)) return;
    save.mutate(metadata);
  };

  return (
    <div className="flex h-full flex-col gap-4 overflow-auto p-6">
      <Button variant="ghost" className="self-start" onClick={() => navigate(-1)}>
        <ArrowLeft className="size-3.5" />
        {t("governance.detail.back")}
      </Button>

      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold">{expert.name}</h1>
            <Badge variant={archived ? "secondary" : "default"}>
              {t(`governance.status.${expert.status}`)}
            </Badge>
            {health && expert.binding_health !== "HEALTHY" && (
              <Badge variant="outline">{t(health.labelKey)}</Badge>
            )}
          </div>
          <p className="text-muted-foreground text-xs">
            {t("governance.detail.updatedAt", { value: expert.updated_at })}
          </p>
          <p className="text-muted-foreground text-xs">
            治理负责人 {workbenchQuery.data?.owners?.governance ?? expert.owner_id}
            {" · "}
            原生 Owner {workbenchQuery.data?.owners?.native ?? expert.native_owner_id ?? "未记录"}
          </p>
          {reason && (
            <p className="text-muted-foreground text-xs">
              {t(reason, { defaultValue: expert.reason_code ?? "" })}
            </p>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {!archived && <Button onClick={() => navigate(`/experts/${expertId}/workbench`)}>专家工作台</Button>}
          <Button
            variant="outline"
            disabled={!canEditNative || !nativeAgent}
            title={canEditNative ? undefined : t("governance.detail.nativeEditDenied")}
            onClick={() => setEditNativeOpen(true)}
          >
            <Settings2 className="size-3.5" />
            {t("governance.detail.editNative")}
          </Button>
          <Button
            variant="outline"
            disabled={!canDebug}
            onClick={() =>
              navigate(`/chat/${expert.agent_id}`, {
                state: { returnTo: `/experts/${expertId}` },
              })
            }
          >
            <Bug className="size-3.5" />
            {t("governance.actions.debug")}
          </Button>
          <Button
            variant="ghost"
            disabled={!canArchive}
            onClick={() => setArchiveOpen(true)}
          >
            <Archive className="size-3.5" />
            {t("governance.actions.archive")}
          </Button>
        </div>
      </header>

      <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">{t("governance.detail.metadata")}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <ExpertMetadataForm
              values={metadata}
              errors={errors}
              taxonomy={taxonomy ?? null}
              disabled={!canEditMetadata || save.isPending}
              ownerLabel={expert.owner_id || me.display_name || me.subject}
              onChange={(patch) => {
                setMetadata((previous) => (previous ? { ...previous, ...patch } : previous));
                setErrors({});
              }}
            />
            {save.error && (
              <Alert variant="destructive">
                <CircleAlert />
                <AlertDescription>
                  {t(bindErrorKey(save.error), {
                    defaultValue: errorMessage(save.error, t("governance.errors.saveFailed")),
                  })}
                </AlertDescription>
              </Alert>
            )}
            <div className="flex justify-end">
              <Button
                disabled={!canEditMetadata || save.isPending}
                onClick={handleSave}
              >
                {save.isPending ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : (
                  <Save className="size-3.5" />
                )}
                {t("common.save")}
              </Button>
            </div>
          </CardContent>
        </Card>

        <div className="flex flex-col gap-4">
          <BindingSummary
            native={row?.native}
            health={expert.binding_health}
            reasonCode={expert.reason_code ?? row?.reason_code}
            agentId={expert.agent_id}
          />

          <Card>
            <CardHeader>
              <CardTitle className="text-base">{t("governance.detail.downstream")}</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-2">
              <Button
                variant="outline"
                className="justify-start"
                disabled={!allows(row?.capabilities, "view_resources")}
                onClick={() => navigate(`/experts/${expertId}/resources`)}
              >
                <Package className="size-3.5" />
                {t("governance.detail.resources")}
              </Button>
              <Button
                variant="outline"
                className="justify-start"
                disabled={!allows(row?.capabilities, "view_authorizations")}
                onClick={() => navigate(`/experts/${expertId}/authorizations`)}
              >
                <KeyRound className="size-3.5" />
                {t("governance.detail.authorizations")}
              </Button>
              <Button
                variant="outline"
                className="justify-start"
                disabled={!allows(row?.capabilities, "view_subscriptions")}
                onClick={() => navigate(`/experts/${expertId}/subscriptions`)}
              >
                <Users className="size-3.5" />
                {t("governance.detail.subscriptions")}
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>

      {nativeAgent && (
        <EditAgentDialog
          open={editNativeOpen}
          onOpenChange={setEditNativeOpen}
          agent={nativeAgent}
          onUpdated={() => {
            // Both sides are refreshed: the native name changed, the
            // enterprise name deliberately did not.
            setNativeAgent(null);
            void queryClient.invalidateQueries({ queryKey: OVERVIEW_QUERY_KEY });
            void expertQuery.refetch();
          }}
        />
      )}

      <Dialog open={archiveOpen} onOpenChange={setArchiveOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t("governance.archive.title")}</DialogTitle>
            <DialogDescription>{t("governance.archive.description")}</DialogDescription>
          </DialogHeader>
          {archive.error && (
            <Alert variant="destructive">
              <CircleAlert />
              <AlertDescription>
                {errorMessage(archive.error, t("governance.errors.archiveFailed"))}
              </AlertDescription>
            </Alert>
          )}
          <DialogFooter>
            <Button
              variant="ghost"
              disabled={archive.isPending}
              onClick={() => setArchiveOpen(false)}
            >
              {t("common.cancel")}
            </Button>
            <Button
              variant="destructive"
              disabled={archive.isPending}
              onClick={() => archive.mutate()}
            >
              {archive.isPending && <Loader2 className="size-3.5 animate-spin" />}
              {t("governance.archive.confirm")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
