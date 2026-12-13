import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleAlert } from "lucide-react";
import { useState } from "react";
import { useParams } from "react-router-dom";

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

import type { Permission, SubscriptionRequest } from "../api/downstream";
import { downstreamApi } from "../api/downstream";
import { governanceApi } from "../api/client";
import { ExpertContextHeader } from "../components/ExpertContextHeader";
import { errorMessage } from "../lib/errors";

function toIso(local: string): string | undefined {
  if (!local) return undefined;
  const parsed = new Date(local);
  if (Number.isNaN(parsed.getTime())) return undefined;
  return parsed.toISOString();
}

export function ExpertSubscriptionsPage() {
  const { expertId = "" } = useParams();
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [comment, setComment] = useState("");
  const [until, setUntil] = useState("");
  const [chosen, setChosen] = useState<Record<string, Permission[]>>({});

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
    mutationFn: (input: {
      id: string;
      approve: boolean;
      permissions?: Permission[];
      valid_until?: string;
    }) =>
      input.approve
        ? downstreamApi.approveSubscription(input.id, {
            comment,
            permissions: input.permissions,
            valid_until: input.valid_until,
          })
        : downstreamApi.rejectSubscription(input.id, comment),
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
      <div className="flex flex-wrap gap-2">
        <Input
          value={comment}
          placeholder={t("governance.subscriptions.comment")}
          onChange={(event) => setComment(event.target.value)}
        />
        <Input type="datetime-local" value={until} onChange={(event) => setUntil(event.target.value)} />
      </div>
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
      ) : (requests.data?.length ?? 0) === 0 ? (
        <p className="text-muted-foreground text-sm">{t("governance.subscriptions.empty")}</p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("governance.subscriptions.employee")}</TableHead>
              <TableHead>{t("governance.subscriptions.reason")}</TableHead>
              <TableHead>{t("governance.subscriptions.scope")}</TableHead>
              <TableHead>{t("governance.subscriptions.status")}</TableHead>
              <TableHead className="text-right" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {(requests.data ?? []).map((request) => (
              <SubscriptionRow
                key={request.request_id}
                request={request}
                chosen={chosen[request.request_id]}
                onChoose={(permissions) =>
                  setChosen((current) => ({ ...current, [request.request_id]: permissions }))
                }
                pending={decide.isPending}
                onApprove={() =>
                  decide.mutate({
                    id: request.request_id,
                    approve: true,
                    permissions: chosen[request.request_id] ?? request.requested_permissions,
                    valid_until: toIso(until),
                  })
                }
                onReject={() => decide.mutate({ id: request.request_id, approve: false })}
              />
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}

function SubscriptionRow({
  request,
  chosen,
  onChoose,
  pending,
  onApprove,
  onReject,
}: {
  request: SubscriptionRequest;
  chosen: Permission[] | undefined;
  onChoose: (permissions: Permission[]) => void;
  pending: boolean;
  onApprove: () => void;
  onReject: () => void;
}) {
  const { t } = useTranslation();
  const requested = request.requested_permissions ?? ["expert:discover", "expert:invoke"];
  const selected = chosen ?? requested;
  return (
    <TableRow>
      <TableCell>
        {request.employee_id}
        {request.dept_id ? ` / ${request.dept_id}` : ""}
      </TableCell>
      <TableCell className="max-w-xs truncate">{request.reason}</TableCell>
      <TableCell>
        {requested.map((item) => (
          <label key={item} className="mr-2 text-xs">
            <input
              type="checkbox"
              checked={selected.includes(item)}
              onChange={(event) =>
                onChoose(
                  event.target.checked
                    ? [...selected, item]
                    : selected.filter((value) => value !== item),
                )
              }
            />{" "}
            {item}
          </label>
        ))}
      </TableCell>
      <TableCell>
        <Badge variant={request.status === "APPROVED" ? "default" : "secondary"}>
          {request.status}
        </Badge>
      </TableCell>
      <TableCell className="text-right">
        {request.status === "PENDING" && (
          <div className="flex justify-end gap-1.5">
            <Button size="sm" variant="outline" disabled={pending || selected.length === 0} onClick={onApprove}>
              {t("governance.subscriptions.approve")}
            </Button>
            <Button size="sm" variant="ghost" disabled={pending} onClick={onReject}>
              {t("governance.subscriptions.reject")}
            </Button>
          </div>
        )}
      </TableCell>
    </TableRow>
  );
}
