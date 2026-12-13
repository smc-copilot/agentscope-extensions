import { Badge } from "@/components/ui/badge";
import { useTranslation } from "@/i18n/useI18n";

import type { BindingHealth, RelationState } from "../api/types";
import { healthDisplay, reasonKey, relationDisplay } from "../lib/relation";

interface Props {
  relation: RelationState;
  health?: BindingHealth | null;
  reasonCode?: string | null;
}

/**
 * Relation and health are two separate badges on purpose: a governed row
 * the viewer cannot currently see is "managed" *and* "not visible", and
 * folding that into one label loses the part the operator has to act on.
 */
export function RelationBadge({ relation, health, reasonCode }: Props) {
  const { t } = useTranslation();
  const display = relationDisplay(relation);
  const healthInfo = healthDisplay(health);
  const reason = reasonKey(reasonCode);

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <Badge variant={display.variant}>{t(display.labelKey)}</Badge>
      {healthInfo && health !== "HEALTHY" && (
        <Badge variant="outline">{t(healthInfo.labelKey)}</Badge>
      )}
      {reason && (
        <span className="text-muted-foreground text-xs">
          {t(reason, { defaultValue: reasonCode ?? "" })}
        </span>
      )}
    </div>
  );
}
