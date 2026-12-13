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
 * Subscription requests scoped to the expert named in the route. The
 * approval decision belongs to the subscription module; this page only
 * carries the expert context into it.
 */
export function ExpertSubscriptionsPage() {
  const { expertId = "" } = useParams();
  const { t } = useTranslation();
  const queryClient = useQueryClient();

  const expert = useQuery({
    queryKey: ["governance", "expert", expertId],
    queryFn: ({ signal }) => governanceApi.getExpert(expertId, true, signal),
    enabled: !!expertId,
  });

  const requests = useQuery({
    queryKey: ["governance", "subscriptions", expertId],
    queryFn: ({ signal }) => downstreamApi.listSubscriptionRequests(expertId, signal),
    enabled: !!expertId,
  });

  const decide = useMutation({
    mutationFn: ({ id, approve }: { id: string; approve: boolean }) =>
      approve
        ? downstreamApi.approveSubscription(id)
        : downstreamApi.rejectSubscription(id),
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: ["governance", "subscriptions", expertId],
      }),
  });

  return (
    <div className="flex h-full flex-col gap-4 overflow-auto p-6">
      <ExpertContextHeader
        expertId={expertId}
        expert={expert.data}
        titleKey="governance.detail.subscriptions"
      />

      {(requests.error || decide.error) && (
        <Alert variant="destructive">
          <CircleAlert />
          <AlertDescription>
            {errorMessage(
              requests.error ?? decide.error,
              t("governance.errors.downstreamFailed"),
            )}
          </AlertDescription>
        </Alert>
      )}

      {requests.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : (requests.data?.length ?? 0) === 0 ? (
        <p className="text-muted-foreground text-sm">
          {t("governance.subscriptions.empty")}
        </p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("governance.subscriptions.employee")}</TableHead>
              <TableHead>{t("governance.subscriptions.reason")}</TableHead>
              <TableHead>{t("governance.subscriptions.status")}</TableHead>
              <TableHead className="text-right" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {(requests.data ?? []).map((request) => (
              <TableRow key={request.request_id}>
                <TableCell>{request.employee_id}</TableCell>
                <TableCell className="max-w-xs truncate">{request.reason}</TableCell>
                <TableCell>
                  <Badge variant={request.status === "APPROVED" ? "default" : "secondary"}>
                    {request.status}
                  </Badge>
                </TableCell>
                <TableCell className="text-right">
                  {request.status === "PENDING" && (
                    <div className="flex justify-end gap-1.5">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={decide.isPending}
                        onClick={() =>
                          decide.mutate({ id: request.request_id, approve: true })
                        }
                      >
                        {t("governance.subscriptions.approve")}
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={decide.isPending}
                        onClick={() =>
                          decide.mutate({ id: request.request_id, approve: false })
                        }
                      >
                        {t("governance.subscriptions.reject")}
                      </Button>
                    </div>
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
