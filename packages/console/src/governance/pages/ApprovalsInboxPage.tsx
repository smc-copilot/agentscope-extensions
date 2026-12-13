import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleAlert } from "lucide-react";
import { useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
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

import { downstreamApi } from "../api/downstream";
import { errorMessage } from "../lib/errors";

/**
 * Approver-only inbox. It does not load native agent definitions or the
 * management shell's expert editor.
 */
export function ApprovalsInboxPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [comment, setComment] = useState("");
  const requests = useQuery({
    queryKey: ["governance", "approval-inbox"],
    queryFn: ({ signal }) => downstreamApi.listApprovalQueue(signal),
  });
  const decide = useMutation({
    mutationFn: (input: { id: string; approve: boolean }) =>
      input.approve
        ? downstreamApi.approveSubscription(input.id, { comment })
        : downstreamApi.rejectSubscription(input.id, comment),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["governance", "approval-inbox"] }),
  });

  return (
    <div className="flex h-full flex-col gap-4 overflow-auto p-6">
      <h1 className="text-lg font-medium">{t("governance.subscriptions.inbox")}</h1>
      <Input
        value={comment}
        placeholder={t("governance.subscriptions.comment")}
        onChange={(event) => setComment(event.target.value)}
      />
      {(requests.error || decide.error) && (
        <Alert variant="destructive">
          <CircleAlert />
          <AlertDescription>
            {errorMessage(requests.error ?? decide.error, t("governance.errors.downstreamFailed"))}
          </AlertDescription>
        </Alert>
      )}
      {requests.isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("governance.subscriptions.employee")}</TableHead>
              <TableHead>expert</TableHead>
              <TableHead>{t("governance.subscriptions.status")}</TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {(requests.data ?? []).map((request) => (
              <TableRow key={request.request_id}>
                <TableCell>{request.employee_id}</TableCell>
                <TableCell>{request.expert_id}</TableCell>
                <TableCell>
                  <Badge variant="secondary">{request.status}</Badge>
                </TableCell>
                <TableCell className="text-right">
                  {request.status === "PENDING" && (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={decide.isPending}
                      onClick={() => decide.mutate({ id: request.request_id, approve: true })}
                    >
                      {t("governance.subscriptions.approve")}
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
