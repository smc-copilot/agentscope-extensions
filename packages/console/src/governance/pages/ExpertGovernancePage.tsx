import { CircleAlert, FolderTree, Link2, Plus, RotateCcw, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useTranslation } from "@/i18n/useI18n";

import type { ExpertView, GovernanceItem } from "../api/types";
import { Pending } from "../workbench/Pending";
import { GovernanceTable } from "../components/GovernanceTable";
import { SourceCounts } from "../components/SourceCounts";
import { useOverview } from "../hooks/useOverview";
import { useTaxonomy } from "../hooks/useTaxonomy";
import { errorMessage } from "../lib/errors";
import {
  hasActiveFilters,
  parseFilters,
  toQuery,
  writeFilters,
  type OverviewFilters,
} from "../lib/filters";
import { needsReview, type OverviewTab } from "../lib/relation";
import { useAdminSession } from "../session/AdminSession";

const TABS: OverviewTab[] = ["all", "unmanaged", "managed", "archived"];
const ANY = "__any__";

/**
 * First screen: native agents the viewer can see, aligned with the
 * governance relations they may read. Everything shown comes from the
 * overview endpoint — the raw expert list would only know half of it and
 * would make an unbound agent indistinguishable from an invisible one.
 */
export function ExpertGovernancePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { me, publishGlobalCapabilities } = useAdminSession();

  const filters = useMemo(() => parseFilters(searchParams), [searchParams]);
  const [searchDraft, setSearchDraft] = useState(filters.q ?? "");

  const { data: overview, error, isPending, isFetching, refetch } = useOverview(
    toQuery(filters),
  );
  const { data: taxonomy } = useTaxonomy();


  useEffect(() => {
    setSearchDraft(filters.q ?? "");
  }, [filters.q]);

  useEffect(() => {
    if (overview?.capabilities) publishGlobalCapabilities(overview.capabilities);
  }, [overview?.capabilities, publishGlobalCapabilities]);

  const update = (patch: Partial<OverviewFilters>) => {
    // Any filter change resets paging: keeping page 3 while narrowing the
    // result set is what makes rows look like they disappeared.
    setSearchParams(writeFilters({ ...filters, page: 1, ...patch }), { replace: true });
  };

  const items: GovernanceItem[] = useMemo(() => {
    const rows = overview?.items ?? [];
    return filters.need_review ? rows.filter(needsReview) : rows;
  }, [overview?.items, filters.need_review]);

  const globals = overview?.capabilities ?? {};

  const openDetail = (expert: ExpertView | { expert_id: string }) =>
    navigate(`/experts/${expert.expert_id}`);

  return (
    <div className="flex h-full flex-col gap-4 overflow-auto p-6">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="text-xl font-semibold">{t("governance.nav")}</h1>
          {overview && <SourceCounts overview={overview} shownCount={items.length} />}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            disabled={!globals.can_bind_existing}
            onClick={() => navigate("/experts/adopt")}
          >
            <Link2 className="size-3.5" />
            {t("governance.actions.bindExisting")}
          </Button>
          <Button disabled={!globals.can_create_expert} onClick={() => navigate("/experts/new")}>
            <Plus className="size-3.5" />
            {t("governance.actions.createExpert")}
          </Button>
          <Button
            variant="ghost"
            disabled={!globals.can_manage_taxonomy}
            onClick={() => navigate("/experts/taxonomy")}
          >
            <FolderTree className="size-3.5" />
            {t("governance.actions.taxonomy")}
          </Button>
        </div>
      </header>
      <Pending key={me.subject} />

      <Tabs value={filters.tab} onValueChange={(value) => update({ tab: value as OverviewTab })}>
        <TabsList>
          {TABS.map((tab) => (
            <TabsTrigger key={tab} value={tab}>
              {t(`governance.tabs.${tab}`)}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>

      <section className="flex flex-wrap items-end gap-3">
        <form
          className="flex items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            update({ q: searchDraft.trim() || undefined });
          }}
        >
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="governance-search">{t("governance.filters.search")}</Label>
            <Input
              id="governance-search"
              value={searchDraft}
              placeholder={t("governance.filters.searchPlaceholder")}
              className="w-64"
              onChange={(event) => setSearchDraft(event.target.value)}
            />
          </div>
          <Button type="submit" variant="outline">
            {t("governance.filters.apply")}
          </Button>
        </form>

        <FilterSelect
          label={t("governance.filters.category")}
          value={filters.category_id}
          options={(taxonomy?.categories ?? []).map((c) => ({ id: c.id, name: c.name }))}
          onChange={(value) => update({ category_id: value, folder_id: undefined })}
        />
        <FilterSelect
          label={t("governance.filters.folder")}
          value={filters.folder_id}
          options={(taxonomy?.folders ?? [])
            .filter((f) => !filters.category_id || f.category_id === filters.category_id)
            .map((f) => ({ id: f.id, name: f.name }))}
          onChange={(value) => update({ folder_id: value })}
        />
        <FilterSelect
          label={t("governance.filters.tag")}
          value={filters.tag_id}
          options={(taxonomy?.tags ?? []).map((tag) => ({ id: tag.id, name: tag.name }))}
          onChange={(value) => update({ tag_id: value })}
        />
        <FilterSelect
          label={t("governance.filters.status")}
          value={filters.status}
          options={["draft", "active", "archived"].map((status) => ({
            id: status,
            name: t(`governance.status.${status}`),
          }))}
          onChange={(value) =>
            update({ status: value as OverviewFilters["status"] })
          }
        />

        <Button
          variant={filters.need_review ? "default" : "outline"}
          onClick={() => update({ need_review: !filters.need_review })}
        >
          <CircleAlert className="size-3.5" />
          {t("governance.filters.needReview")}
        </Button>
        <Button
          variant={filters.owner_id === me.subject ? "default" : "outline"}
          onClick={() =>
            update({
              owner_id: filters.owner_id === me.subject ? undefined : me.subject,
            })
          }
        >
          {t("governance.filters.mine")}
        </Button>
        <Button
          variant={filters.has_workbench_draft ? "default" : "outline"}
          onClick={() =>
            update({ has_workbench_draft: !filters.has_workbench_draft })
          }
        >
          {t("governance.filters.hasDraft")}
        </Button>

        {hasActiveFilters(filters) && (
          <Button
            variant="ghost"
            onClick={() => setSearchParams(new URLSearchParams(), { replace: true })}
          >
            <X className="size-3.5" />
            {t("governance.filters.clear")}
          </Button>
        )}

        <Button variant="ghost" disabled={isFetching} onClick={() => void refetch()}>
          <RotateCcw className="size-3.5" />
          {t("governance.actions.refresh")}
        </Button>
      </section>

      {error && (
        <Alert variant="destructive">
          <CircleAlert />
          <AlertDescription>
            {errorMessage(error, t("governance.errors.overviewFailed"))}
          </AlertDescription>
        </Alert>
      )}

      {isPending ? (
        <div className="flex flex-col gap-2">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
        </div>
      ) : overview ? (
        <GovernanceTable
          items={items}
          taxonomy={taxonomy ?? null}
          filtered={hasActiveFilters(filters)}
          unverified={overview.total === null || overview.total === undefined}
          onClearFilters={() => setSearchParams(new URLSearchParams(), { replace: true })}
          onBind={(agentId) => {
            const native = items.find((row) => row.native?.agent_id === agentId)?.native;
            navigate("/experts/adopt", { state: { agentId, agentName: native?.name ?? "" } });
          }}
          onOpenDetail={(expertId) => openDetail({ expert_id: expertId })}
          onDebug={(agentId) => navigate(`/chat/${agentId}`)}
        />
      ) : null}

      {overview && (
        <nav className="flex items-center justify-end gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={overview.page <= 1 || isFetching}
            onClick={() => update({ page: overview.page - 1 })}
          >
            {t("governance.page.previous")}
          </Button>
          <span className="text-muted-foreground text-xs">
            {t("governance.page.current", { page: overview.page })}
          </span>
          <Button
            variant="outline"
            size="sm"
            // A short page is the only reliable end-of-list signal while
            // `total` may be null; missing a page is not an answer about
            // visibility, so the control stays available either way.
            disabled={overview.items.length < overview.page_size || isFetching}
            onClick={() => update({ page: overview.page + 1 })}
          >
            {t("governance.page.next")}
          </Button>
        </nav>
      )}

    </div>
  );
}

interface FilterSelectProps {
  label: string;
  value: string | undefined;
  options: Array<{ id: string; name: string }>;
  onChange: (value: string | undefined) => void;
}

function FilterSelect({ label, value, options, onChange }: FilterSelectProps) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col gap-1.5">
      <Label>{label}</Label>
      <Select
        value={value ?? ANY}
        onValueChange={(next) => onChange(next === ANY ? undefined : next)}
      >
        <SelectTrigger className="w-40">
          <SelectValue placeholder={t("governance.filters.any")} />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={ANY}>{t("governance.filters.any")}</SelectItem>
          {options.map((option) => (
            <SelectItem key={option.id} value={option.id}>
              {option.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
