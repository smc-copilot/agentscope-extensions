import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { useTranslation } from "@/i18n/useI18n";

import type { BindingHealth, NativeSummary } from "../api/types";
import { healthDisplay, reasonKey } from "../lib/relation";

interface Props {
  native: NativeSummary | null | undefined;
  health?: BindingHealth | null;
  reasonCode?: string | null;
  /** Shown when the governance record exists but the native side does not. */
  agentId?: string | null;
}

/**
 * What the current viewer can confirm about the native side of a binding.
 * Fields the server did not disclose are omitted rather than guessed, and
 * `editable` is labelled as a native edit right so it is never read as
 * permission to take the agent under governance.
 */
export function BindingSummary({ native, health, reasonCode, agentId }: Props) {
  const { t } = useTranslation();
  const healthInfo = healthDisplay(health);
  const reason = reasonKey(reasonCode);
  const resolvedAgentId = native?.agent_id ?? agentId ?? null;

  const rows: Array<{ labelKey: string; value: ReactNode }> = [];
  if (resolvedAgentId) {
    rows.push({
      labelKey: "governance.binding.agentId",
      value: <code className="text-xs">{resolvedAgentId}</code>,
    });
  }
  if (native?.name) {
    rows.push({ labelKey: "governance.binding.nativeName", value: native.name });
  }
  if (native?.source) {
    rows.push({ labelKey: "governance.binding.source", value: native.source });
  }
  if (native?.user_id) {
    rows.push({ labelKey: "governance.binding.nativeOwner", value: native.user_id });
  }
  if (native?.editable != null) {
    rows.push({
      labelKey: "governance.binding.editable",
      value: (
        <Badge variant={native.editable ? "secondary" : "outline"}>
          {t(native.editable ? "governance.binding.editableYes" : "governance.binding.editableNo")}
        </Badge>
      ),
    });
  }

  return (
    <div className="bg-muted/40 flex flex-col gap-2 rounded-md p-3">
      <div className="flex items-center gap-2">
        <span className="text-sm font-medium">{t("governance.binding.title")}</span>
        {healthInfo && <Badge variant="outline">{t(healthInfo.labelKey)}</Badge>}
      </div>
      {rows.length === 0 ? (
        <p className="text-muted-foreground text-xs">
          {t("governance.binding.nativeUnavailable")}
        </p>
      ) : (
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
          {rows.map((row) => (
            <div key={row.labelKey} className="contents">
              <dt className="text-muted-foreground">{t(row.labelKey)}</dt>
              <dd className="min-w-0 truncate">{row.value}</dd>
            </div>
          ))}
        </dl>
      )}
      {reason && (
        <p className="text-muted-foreground text-xs">
          {t(reason, { defaultValue: reasonCode ?? "" })}
        </p>
      )}
    </div>
  );
}
