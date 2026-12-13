import { useQuery } from "@tanstack/react-query";
import { CircleAlert } from "lucide-react";
import { useParams } from "react-router-dom";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { downstreamApi } from "../api/downstream";
import { ExpertContextHeader } from "../components/ExpertContextHeader";
import { errorMessage } from "../lib/errors";

/**
 * Runtime resource plan for the expert named in the route, read-only.
 * Editing the plan stays in the resource module; what this page adds is
 * the preselected expert and an honest "not wired up" when the server has
 * nothing to show, instead of an empty plan that reads as "assembled".
 */
export function ExpertResourcesPage() {
  const { expertId = "" } = useParams();
  const { t } = useTranslation();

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

  const assemblies = useQuery({
    queryKey: ["governance", "assemblies", expertId],
    queryFn: ({ signal }) => downstreamApi.listAssemblies(expertId, signal),
    enabled: !!expertId,
  });

  return (
    <div className="flex h-full flex-col gap-4 overflow-auto p-6">
      <ExpertContextHeader
        expertId={expertId}
        expert={expert.data}
        titleKey="governance.detail.resources"
      />

      {plan.error && (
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
          {plan.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : plan.data ? (
            <>
              <div className="flex flex-wrap gap-2">
                <Badge variant="outline">
                  {t("governance.resources.activeRevision", {
                    value: plan.data.active_revision ?? "—",
                  })}
                </Badge>
                <Badge variant="outline">
                  {t("governance.resources.draftRevision", {
                    value: plan.data.draft_revision ?? "—",
                  })}
                </Badge>
              </div>
              {plan.data.items.length === 0 ? (
                <p className="text-muted-foreground text-sm">
                  {t("governance.resources.noItems")}
                </p>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>{t("governance.resources.kind")}</TableHead>
                      <TableHead>{t("governance.resources.ref")}</TableHead>
                      <TableHead>{t("governance.resources.required")}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {plan.data.items.map((item, index) => (
                      <TableRow key={item.item_id ?? `${item.kind}-${index}`}>
                        <TableCell>{item.kind}</TableCell>
                        <TableCell className="max-w-xs truncate">
                          {item.resource_ref}
                        </TableCell>
                        <TableCell>
                          {t(item.required ? "common.yes" : "common.no")}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </>
          ) : (
            <p className="text-muted-foreground text-sm">
              {t("governance.resources.unavailable")}
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">
            {t("governance.resources.assemblies")}
          </CardTitle>
        </CardHeader>
        <CardContent>
          {assemblies.isPending ? (
            <Skeleton className="h-24 w-full" />
          ) : (assemblies.data?.length ?? 0) === 0 ? (
            <p className="text-muted-foreground text-sm">
              {t("governance.resources.noAssemblies")}
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("governance.resources.session")}</TableHead>
                  <TableHead>{t("governance.resources.state")}</TableHead>
                  <TableHead>{t("governance.resources.revision")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {(assemblies.data ?? []).map((assembly) => (
                  <TableRow key={assembly.assembly_id}>
                    <TableCell className="max-w-xs truncate">
                      {assembly.session_id}
                    </TableCell>
                    <TableCell>{assembly.state}</TableCell>
                    <TableCell>{assembly.revision}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
