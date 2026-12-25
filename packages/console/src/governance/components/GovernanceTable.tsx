import { Bug, Link2, Settings2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useTranslation } from "@/i18n/useI18n";

import type { GovernanceItem, TaxonomySnapshot } from "../api/types";
import { canBindRow, canDebugRow, canOpenDetail } from "../lib/capabilities";
import { rowNames } from "../lib/relation";
import { RelationBadge } from "./RelationBadge";

interface Props {
  items: GovernanceItem[];
  taxonomy: TaxonomySnapshot | null;
  filtered: boolean;
  unverified?: boolean;
  onClearFilters: () => void;
  onBind: (agentId: string) => void;
  onOpenDetail: (expertId: string) => void;
  onDebug: (agentId: string) => void;
}

/**
 * One row per agent-or-relation. Actions are rendered from the row's
 * capabilities only: a row the server did not mark bindable gets no bind
 * button, and no row ever offers "create a new expert instead", which is
 * how duplicates of an already-governed agent get made.
 */
export function GovernanceTable({
  items,
  taxonomy,
  filtered,
  unverified,
  onClearFilters,
  onBind,
  onOpenDetail,
  onDebug,
}: Props) {
  const { t } = useTranslation();
  const taxonomyNames = new Map<string, string>();
  for (const entry of [
    ...(taxonomy?.categories ?? []),
    ...(taxonomy?.folders ?? []),
    ...(taxonomy?.tags ?? []),
  ]) {
    taxonomyNames.set(entry.id, entry.name);
  }

  if (items.length === 0) {
    return (
      <Empty>
        <EmptyHeader>
          <EmptyTitle>
            {t(
              filtered
                ? "governance.empty.filteredTitle"
                : unverified
                  ? "governance.empty.unverifiedTitle"
                  : "governance.empty.title",
            )}
          </EmptyTitle>
          <EmptyDescription>
            {t(
              filtered
                ? "governance.empty.filteredBody"
                : unverified
                  ? "governance.empty.unverifiedBody"
                  : "governance.empty.body",
            )}
          </EmptyDescription>
        </EmptyHeader>
        {filtered && (
          <Button variant="outline" onClick={onClearFilters}>
            {t("governance.filters.clear")}
          </Button>
        )}
      </Empty>
    );
  }

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>{t("governance.table.name")}</TableHead>
          <TableHead>{t("governance.table.relation")}</TableHead>
          <TableHead>{t("governance.table.owner")}</TableHead>
          <TableHead>{t("governance.table.classification")}</TableHead>
          <TableHead className="text-right">{t("governance.table.actions")}</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((item) => {
          const names = rowNames(item);
          const key = item.expert?.expert_id ?? item.agent_id ?? names.nativeName ?? "";
          return (
            <TableRow key={key}>
              <TableCell>
                <div className="flex flex-col">
                  <span className="font-medium">
                    {names.governanceName ??
                      names.nativeName ??
                      t("governance.table.unnamed")}
                  </span>
                  {/* Both names are shown when they disagree: the native
                      rename is legitimate and must not look like a new agent. */}
                  {names.differs && (
                    <span className="text-muted-foreground text-xs">
                      {t("governance.table.nativeName", { name: names.nativeName })}
                    </span>
                  )}
                </div>
              </TableCell>
              <TableCell>
                <RelationBadge
                  relation={item.relation}
                  health={item.binding_health}
                  reasonCode={item.reason_code}
                />
              </TableCell>
              <TableCell className="text-muted-foreground text-sm">
                {item.expert?.owner_id ?? item.native?.user_id ?? "—"}
              </TableCell>
              <TableCell className="text-muted-foreground text-sm">
                {describeClassification(item, taxonomyNames)}
              </TableCell>
              <TableCell>
                <div className="flex justify-end gap-1.5">
                  {canBindRow(item) && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => onBind(item.native!.agent_id)}
                    >
                      <Link2 className="size-3.5" />
                      {t("governance.actions.bind")}
                    </Button>
                  )}
                  {canOpenDetail(item) && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => onOpenDetail(item.expert!.expert_id)}
                    >
                      <Settings2 className="size-3.5" />
                      {t("governance.actions.detail")}
                    </Button>
                  )}
                  {canDebugRow(item) && (
                    <Button size="sm" variant="ghost" onClick={() => onDebug(item.agent_id!)}>
                      <Bug className="size-3.5" />
                      {t("governance.actions.debug")}
                    </Button>
                  )}
                </div>
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}

/**
 * Unmanaged rows have no enterprise fields at all, which is why a dash
 * here means "not governed yet" rather than "left blank".
 */
function describeClassification(
  item: GovernanceItem,
  names: Map<string, string>,
): string {
  const expert = item.expert;
  if (!expert) return "—";
  const label = (id: string | null | undefined) => (id ? (names.get(id) ?? id) : null);
  const parts = [label(expert.category_id), label(expert.folder_id)].filter(Boolean);
  const tags = expert.tag_ids.map((id) => names.get(id) ?? id);
  if (tags.length) parts.push(tags.join(", "));
  return parts.length ? parts.join(" / ") : "—";
}
