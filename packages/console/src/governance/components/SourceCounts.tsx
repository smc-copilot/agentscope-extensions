import { useTranslation } from "@/i18n/useI18n";

import type { OverviewResponse } from "../api/types";
import { sourceCount } from "../lib/relation";

interface Props {
  overview: OverviewResponse;
  /** Rows actually rendered after the client-side `need_review` filter. */
  shownCount: number;
}

/**
 * Two sources, two counts, never a sum. An incomplete source shows why it
 * is incomplete instead of a number that would read as a total, and a
 * truncated list says so rather than implying it is the whole picture.
 */
export function SourceCounts({ overview, shownCount }: Props) {
  const { t } = useTranslation();
  const native = sourceCount("governance.counts.native", overview.native);
  const governance = sourceCount("governance.counts.governance", overview.governance);

  const render = (entry: ReturnType<typeof sourceCount>) => (
    <span key={entry.labelKey} className="text-muted-foreground text-xs">
      {t(entry.labelKey)}:{" "}
      <span className="text-foreground font-medium">
        {entry.count === null
          ? t("governance.counts.unverified")
          : t("governance.counts.value", { count: entry.count })}
      </span>
      {entry.reasonKey && (
        <span className="ml-1">
          ({t(entry.reasonKey, { defaultValue: t("governance.counts.unverified") })})
        </span>
      )}
    </span>
  );

  const incomplete = overview.total === null || overview.total === undefined;

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
      {render(native)}
      {render(governance)}
      <span className="text-muted-foreground text-xs">
        {incomplete
          ? t("governance.counts.partial", { count: shownCount })
          : t("governance.counts.matched", { count: overview.total ?? shownCount })}
      </span>
    </div>
  );
}
