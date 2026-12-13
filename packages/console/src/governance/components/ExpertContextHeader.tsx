import { ArrowLeft } from "lucide-react";
import { useNavigate } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useTranslation } from "@/i18n/useI18n";

import type { ExpertView } from "../api/types";

interface Props {
  expertId: string;
  expert: ExpertView | undefined;
  titleKey: string;
}

/**
 * Shared header for the downstream modules. The expert is preselected from
 * the route, so these pages never ask anyone to paste an id — and they say
 * which expert they are showing, so a stale result from a previous one is
 * recognisable rather than silently inherited.
 */
export function ExpertContextHeader({ expertId, expert, titleKey }: Props) {
  const { t } = useTranslation();
  const navigate = useNavigate();

  return (
    <header className="flex flex-col gap-2">
      <Button
        variant="ghost"
        className="self-start"
        onClick={() => navigate(`/experts/${expertId}`)}
      >
        <ArrowLeft className="size-3.5" />
        {t("governance.detail.back")}
      </Button>
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-semibold">{t(titleKey)}</h1>
        <Badge variant="secondary">
          {t("governance.context.preselected", {
            name: expert?.name ?? expertId,
          })}
        </Badge>
      </div>
    </header>
  );
}
