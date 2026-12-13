import { ShieldAlert } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { useTranslation } from "@/i18n/useI18n";

interface Props {
  /** Key under `governance.forbidden.*` explaining which check failed. */
  reasonKey?: string;
}

/**
 * The management chain is established before the page loads, so there is
 * nothing for the operator to log into here. We say which check failed and
 * stop — offering a sign-in form would only invite a second identity path.
 */
export function ForbiddenPage({ reasonKey = "governance.forbidden.generic" }: Props) {
  const { t } = useTranslation();

  return (
    <div className="mx-auto w-full max-w-2xl p-6">
      <Alert variant="destructive">
        <ShieldAlert />
        <AlertTitle>{t("governance.forbidden.title")}</AlertTitle>
        <AlertDescription>{t(reasonKey)}</AlertDescription>
      </Alert>
    </div>
  );
}
