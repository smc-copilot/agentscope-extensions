import { useQueryClient } from "@tanstack/react-query";
import { CircleAlert, Loader2, Plus, RefreshCw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { agentApi } from "@/api/agent";
import { ApiError as NativeApiError, TIMEOUT_STATUS } from "@/api/client";
import type { ChatConfigInput } from "@/api";
import {
  AgentFormFields,
  defaultAgentFormValues,
  type AgentFormValues,
  type AgentSection,
} from "@/components/form/AgentFormFields";
import type { SchemaFormValue } from "@/components/form/SchemaForm";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { useAgentSchema } from "@/hooks/useAgentSchema";
import { formatApiErrorForAlert } from "@/lib/api-error";
import { useTranslation } from "@/i18n/useI18n";

import { governanceApi } from "../api/client";
import type { ExpertView } from "../api/types";
import { OVERVIEW_QUERY_KEY } from "../hooks/useOverview";
import { useTaxonomy } from "../hooks/useTaxonomy";
import {
  emptyMetadata,
  hasErrors,
  toBindRequest,
  validateMetadata,
  type ExpertMetadataValues,
  type MetadataErrors,
} from "../lib/bindForm";
import { bindErrorKey } from "../lib/errors";
import { ExpertMetadataForm } from "./ExpertMetadataForm";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  ownerLabel: string;
  onBound: (expert: ExpertView) => void;
}

/**
 * Create a native agent, then govern it. Two writes against two services,
 * in that order, behind one submit button.
 *
 * The native create is not idempotent, so a result we cannot read is never
 * retried: the dialog says the outcome is unconfirmed and sends the
 * operator back to the unmanaged list, where the agent will appear if it
 * was in fact created. A bind failure keeps the agent — it is already
 * there and waiting to be governed, not garbage to clean up.
 */
type Phase =
  | { kind: "editing" }
  | { kind: "creating" }
  | { kind: "binding"; agentId: string }
  | { kind: "create_failed"; messageKey: string; detail?: string }
  | { kind: "create_unconfirmed" }
  | { kind: "bind_failed"; agentId: string; messageKey: string };

export function CreateAndBindDialog({ open, onOpenChange, ownerLabel, onBound }: Props) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { schema, error: schemaError } = useAgentSchema();
  const { data: taxonomy } = useTaxonomy(open);

  const [agentValues, setAgentValues] = useState<AgentFormValues | null>(null);
  const [metadata, setMetadata] = useState<ExpertMetadataValues>(emptyMetadata());
  const [errors, setErrors] = useState<MetadataErrors>({});
  const [phase, setPhase] = useState<Phase>({ kind: "editing" });

  useEffect(() => {
    if (!open) return;
    setAgentValues(schema ? defaultAgentFormValues(schema) : null);
    setMetadata(emptyMetadata());
    setErrors({});
    setPhase({ kind: "editing" });
  }, [open, schema]);

  const folderCategory = useMemo(
    () =>
      Object.fromEntries(
        (taxonomy?.folders ?? []).map((folder) => [folder.id, folder.category_id ?? null]),
      ),
    [taxonomy],
  );

  // One in-flight request per operation: both steps share this flag so the
  // button cannot be pressed again between the native create and the bind.
  const submitting = phase.kind === "creating" || phase.kind === "binding";

  const handleAgentChange = (section: AgentSection, key: string, value: SchemaFormValue) => {
    setAgentValues((previous) =>
      previous ? { ...previous, [section]: { ...previous[section], [key]: value } } : previous,
    );
  };

  const bind = async (agentId: string) => {
    setPhase({ kind: "binding", agentId });
    try {
      const expert = await governanceApi.bindExisting(
        toBindRequest({ agentId, metadata }),
      );
      toast.success(t("governance.create.success"));
      void queryClient.invalidateQueries({ queryKey: OVERVIEW_QUERY_KEY });
      onOpenChange(false);
      onBound(expert);
    } catch (error) {
      void queryClient.invalidateQueries({ queryKey: OVERVIEW_QUERY_KEY });
      setPhase({ kind: "bind_failed", agentId, messageKey: bindErrorKey(error) });
    }
  };

  const handleSubmit = async () => {
    if (!agentValues || !schema) return;
    const found = validateMetadata(metadata, { folderCategory });
    setErrors(found);
    if (hasErrors(found)) return;

    const nativeName = (agentValues.identity.name as string | undefined)?.trim();
    if (!nativeName) {
      setPhase({ kind: "create_failed", messageKey: "governance.errors.nativeNameRequired" });
      return;
    }

    setPhase({ kind: "creating" });
    let agentId: string;
    try {
      const created = await agentApi.create(
        {
          name: nativeName,
          system_prompt: agentValues.identity.system_prompt as string | undefined,
          chat_config: {
            context_config: agentValues.context_config,
            react_config: agentValues.react_config,
            invite_config: agentValues.invite_config,
          } as unknown as ChatConfigInput,
        },
        { silent: true },
      );
      agentId = created.agent_id;
    } catch (error) {
      setPhase(createFailurePhase(error));
      return;
    }

    if (!agentId) {
      // A 2xx without a usable id tells us nothing about what was written.
      setPhase({ kind: "create_unconfirmed" });
      return;
    }
    await bind(agentId);
  };

  const closeAndRefresh = () => {
    void queryClient.invalidateQueries({ queryKey: OVERVIEW_QUERY_KEY });
    onOpenChange(false);
  };

  return (
    <Dialog open={open} onOpenChange={(next) => !submitting && onOpenChange(next)}>
      <DialogContent className="!w-[600px] !max-w-[600px]">
        <DialogHeader>
          <DialogTitle>{t("governance.create.title")}</DialogTitle>
          <DialogDescription>{t("governance.create.description")}</DialogDescription>
        </DialogHeader>

        <div className="no-scrollbar -mx-4 flex max-h-[70vh] flex-col gap-4 overflow-y-auto px-4">
          <section className="flex flex-col gap-3">
            <h3 className="text-sm font-medium">{t("governance.create.enterpriseSection")}</h3>
            <ExpertMetadataForm
              values={metadata}
              errors={errors}
              taxonomy={taxonomy ?? null}
              disabled={submitting}
              ownerLabel={ownerLabel}
              onChange={(patch) => {
                setMetadata((previous) => ({ ...previous, ...patch }));
                setErrors({});
              }}
            />
          </section>

          <Separator />

          <section className="flex flex-col gap-3">
            <h3 className="text-sm font-medium">{t("governance.create.nativeSection")}</h3>
            {schemaError ? (
              // No hand-rolled prompt form stands in for the native schema:
              // a simplified fallback would create agents the native UI
              // then cannot describe.
              <Alert variant="destructive">
                <CircleAlert />
                <AlertDescription>{t("governance.errors.schemaUnavailable")}</AlertDescription>
              </Alert>
            ) : schema && agentValues ? (
              <AgentFormFields
                schema={schema}
                values={agentValues}
                onChange={handleAgentChange}
              />
            ) : (
              <Skeleton className="h-48 w-full" />
            )}
          </section>
        </div>

        <PhaseNotice phase={phase} />

        <DialogFooter>
          {phase.kind === "bind_failed" ? (
            <>
              <Button variant="ghost" onClick={closeAndRefresh}>
                {t("governance.create.backToList")}
              </Button>
              <Button onClick={() => void bind(phase.agentId)}>
                <RefreshCw className="size-3.5" />
                {t("governance.create.retryBind")}
              </Button>
            </>
          ) : phase.kind === "create_unconfirmed" ? (
            <Button onClick={closeAndRefresh}>
              <RefreshCw className="size-3.5" />
              {t("governance.create.refreshCandidates")}
            </Button>
          ) : (
            <>
              <Button
                variant="ghost"
                disabled={submitting}
                onClick={() => onOpenChange(false)}
              >
                {t("common.cancel")}
              </Button>
              <Button
                onClick={() => void handleSubmit()}
                disabled={submitting || !schema || !agentValues}
              >
                {submitting ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : (
                  <Plus className="size-3.5" />
                )}
                {submitting
                  ? t(
                      phase.kind === "creating"
                        ? "governance.create.creating"
                        : "governance.create.binding",
                    )
                  : t("governance.create.submit")}
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function PhaseNotice({ phase }: { phase: Phase }) {
  const { t } = useTranslation();
  if (phase.kind === "create_failed") {
    return (
      <Alert variant="destructive">
        <CircleAlert />
        <AlertTitle>{t("governance.create.createFailedTitle")}</AlertTitle>
        <AlertDescription className="whitespace-pre-wrap">
          {phase.detail ?? t(phase.messageKey)}
        </AlertDescription>
      </Alert>
    );
  }
  if (phase.kind === "create_unconfirmed") {
    return (
      <Alert>
        <CircleAlert />
        <AlertTitle>{t("governance.create.unconfirmedTitle")}</AlertTitle>
        <AlertDescription>{t("governance.create.unconfirmedBody")}</AlertDescription>
      </Alert>
    );
  }
  if (phase.kind === "bind_failed") {
    return (
      <Alert variant="destructive">
        <CircleAlert />
        <AlertTitle>{t("governance.create.bindFailedTitle")}</AlertTitle>
        <AlertDescription>
          {t("governance.create.bindFailedBody")}
          {"\n"}
          {t(phase.messageKey)}
        </AlertDescription>
      </Alert>
    );
  }
  return null;
}

/**
 * A timeout means the server may have created the agent and we simply did
 * not hear back; anything else the native client reports is a decision we
 * can repeat safely.
 */
function createFailurePhase(error: unknown): Phase {
  if (error instanceof NativeApiError && error.status === TIMEOUT_STATUS) {
    return { kind: "create_unconfirmed" };
  }
  return {
    kind: "create_failed",
    messageKey: "governance.errors.nativeCreateFailed",
    detail: formatApiErrorForAlert(error),
  };
}
