import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CircleAlert, Link2, Loader2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { useTranslation } from "@/i18n/useI18n";

import { governanceApi } from "../api/client";
import type { ExpertView, GovernanceItem, OverviewResponse } from "../api/types";
import { OVERVIEW_QUERY_KEY } from "../hooks/useOverview";
import { useTaxonomy } from "../hooks/useTaxonomy";
import {
  emptyMetadata,
  hasErrors,
  toBindRequest,
  validateBindForm,
  type BindErrors,
  type ExpertMetadataValues,
} from "../lib/bindForm";
import { bindErrorKey } from "../lib/errors";
import { AgentCandidatePicker } from "./AgentCandidatePicker";
import { BindingSummary } from "./BindingSummary";
import { ExpertMetadataForm } from "./ExpertMetadataForm";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  overview: OverviewResponse;
  /** Preselected row when the dialog is opened from a table action. */
  initialAgentId?: string | null;
  ownerLabel: string;
  onBound: (expert: ExpertView) => void;
}

/**
 * Takes one already-visible native agent under governance. The only write
 * is `POST /api/v1/experts` with `mode=bind_existing`; the native agent is
 * never created, renamed or touched from here.
 */
export function BindExistingDialog({
  open,
  onOpenChange,
  overview,
  initialAgentId,
  ownerLabel,
  onBound,
}: Props) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { data: taxonomy } = useTaxonomy(open);

  const [agentId, setAgentId] = useState<string | null>(initialAgentId ?? null);
  const [metadata, setMetadata] = useState<ExpertMetadataValues>(emptyMetadata());
  const [errors, setErrors] = useState<BindErrors>({});
  const [failure, setFailure] = useState<string | null>(null);

  const selected = useMemo(
    () => overview.items.find((item) => item.native?.agent_id === agentId) ?? null,
    [overview.items, agentId],
  );

  // The governance name defaults to the current native name but is an
  // independent field afterwards: renaming the agent later must not
  // silently rewrite the enterprise name.
  useEffect(() => {
    if (!open) return;
    setAgentId(initialAgentId ?? null);
    setErrors({});
    setFailure(null);
    const preset = overview.items.find(
      (item) => item.native?.agent_id === (initialAgentId ?? null),
    );
    setMetadata(emptyMetadata(preset?.native?.name ?? ""));
  }, [open, initialAgentId, overview.items]);

  const folderCategory = useMemo(
    () =>
      Object.fromEntries(
        (taxonomy?.folders ?? []).map((folder) => [folder.id, folder.category_id ?? null]),
      ),
    [taxonomy],
  );

  const bind = useMutation({
    mutationFn: (item: { agentId: string; metadata: ExpertMetadataValues }) =>
      governanceApi.bindExisting(
        toBindRequest({ agentId: item.agentId, metadata: item.metadata }),
      ),
    onSuccess: (expert) => {
      toast.success(t("governance.bind.success"));
      void queryClient.invalidateQueries({ queryKey: OVERVIEW_QUERY_KEY });
      onOpenChange(false);
      onBound(expert);
    },
    onError: (error: unknown) => {
      // The form keeps everything the operator typed; only the candidate
      // list is refreshed, because the usual cause is that the server's
      // view of visibility or ownership moved on.
      setFailure(bindErrorKey(error));
      void queryClient.invalidateQueries({ queryKey: OVERVIEW_QUERY_KEY });
    },
  });

  const handleSelect = (nextAgentId: string) => {
    setAgentId(nextAgentId);
    setErrors((previous) => ({ ...previous, agentId: undefined }));
    const candidate = overview.items.find(
      (item: GovernanceItem) => item.native?.agent_id === nextAgentId,
    );
    if (!metadata.name.trim() && candidate?.native?.name) {
      setMetadata((previous) => ({ ...previous, name: candidate.native!.name! }));
    }
  };

  const handleSubmit = () => {
    const state = { agentId, metadata };
    const found = validateBindForm(state, { folderCategory });
    setErrors(found);
    if (hasErrors(found) || !agentId) return;
    setFailure(null);
    bind.mutate({ agentId, metadata });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="!w-[560px] !max-w-[560px]">
        <DialogHeader>
          <DialogTitle>{t("governance.bind.title")}</DialogTitle>
          <DialogDescription>{t("governance.bind.description")}</DialogDescription>
        </DialogHeader>

        <div className="no-scrollbar -mx-4 flex max-h-[70vh] flex-col gap-4 overflow-y-auto px-4">
          <div className="flex flex-col gap-1.5">
            <Label>{t("governance.bind.agent")}</Label>
            <AgentCandidatePicker
              overview={overview}
              value={agentId}
              disabled={bind.isPending || !!initialAgentId}
              onChange={handleSelect}
            />
            {errors.agentId && (
              <p className="text-destructive text-xs">{t(errors.agentId)}</p>
            )}
          </div>

          {selected && (
            <BindingSummary
              native={selected.native}
              health={selected.binding_health}
              reasonCode={selected.reason_code}
            />
          )}

          <ExpertMetadataForm
            values={metadata}
            errors={errors}
            taxonomy={taxonomy ?? null}
            disabled={bind.isPending}
            ownerLabel={ownerLabel}
            onChange={(patch) => {
              setMetadata((previous) => ({ ...previous, ...patch }));
              setErrors((previous) => ({ ...previous, name: undefined, folderId: undefined }));
            }}
          />
        </div>

        {failure && (
          <Alert variant="destructive">
            <CircleAlert />
            <AlertDescription>{t(failure)}</AlertDescription>
          </Alert>
        )}

        <DialogFooter>
          <Button
            variant="ghost"
            disabled={bind.isPending}
            onClick={() => onOpenChange(false)}
          >
            {t("common.cancel")}
          </Button>
          <Button onClick={handleSubmit} disabled={bind.isPending || !agentId}>
            {bind.isPending ? (
              <Loader2 className="size-3.5 animate-spin" />
            ) : (
              <Link2 className="size-3.5" />
            )}
            {t("governance.bind.submit")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
