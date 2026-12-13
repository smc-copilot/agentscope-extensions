import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleAlert } from "lucide-react";
import { useParams } from "react-router-dom";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
 * Authorization entries for the expert named in the route. Read and
 * revoke only — granting is an authorization-module decision and is not
 * re-implemented here.
 */
export function ExpertAuthorizationsPage() {
  const { expertId = "" } = useParams();
  const { t } = useTranslation();
  const queryClient = useQueryClient();

  const expert = useQuery({
    queryKey: ["governance", "expert", expertId],
    queryFn: ({ signal }) => governanceApi.getExpert(expertId, true, signal),
    enabled: !!expertId,
  });

  const grants = useQuery({
    queryKey: ["governance", "grants", expertId],
    queryFn: ({ signal }) => downstreamApi.listGrants(expertId, signal),
    enabled: !!expertId,
  });

  const revoke = useMutation({
    mutationFn: (grantId: string) => downstreamApi.revokeGrant(grantId),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["governance", "grants", expertId] }),
  });

  return (
    <div className="flex h-full flex-col gap-4 overflow-auto p-6">
      <ExpertContextHeader
        expertId={expertId}
        expert={expert.data}
        titleKey="governance.detail.authorizations"
      />

      {(grants.error || revoke.error) && (
        <Alert variant="destructive">
          <CircleAlert />
          <AlertDescription>
            {errorMessage(
              grants.error ?? revoke.error,
              t("governance.errors.downstreamFailed"),
            )}
          </AlertDescription>
        </Alert>
      )}

      {grants.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : (grants.data?.length ?? 0) === 0 ? (
        <p className="text-muted-foreground text-sm">{t("governance.authz.empty")}</p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("governance.authz.subject")}</TableHead>
              <TableHead>{t("governance.authz.permission")}</TableHead>
              <TableHead>{t("governance.authz.status")}</TableHead>
              <TableHead className="text-right" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {(grants.data ?? []).map((grant) => (
              <TableRow key={grant.grant_id}>
                <TableCell>
                  {grant.subject_type}:{grant.subject_id}
                </TableCell>
                <TableCell>{grant.permission}</TableCell>
                <TableCell>
                  <Badge variant={grant.status === "active" ? "default" : "secondary"}>
                    {grant.status}
                  </Badge>
                </TableCell>
                <TableCell className="text-right">
                  {grant.status === "active" && (
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={revoke.isPending}
                      onClick={() => revoke.mutate(grant.grant_id)}
                    >
                      {t("governance.authz.revoke")}
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
