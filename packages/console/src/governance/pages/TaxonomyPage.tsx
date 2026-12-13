import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CircleAlert, Loader2, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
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
import type { Category, Folder, Tag } from "../api/types";
import { TAXONOMY_QUERY_KEY, useTaxonomy } from "../hooks/useTaxonomy";
import { referenceCount, taxonomyErrorKey } from "../lib/errors";

const NONE = "__none__";

type Kind = "category" | "folder" | "tag";

/**
 * Categories, folders and tags. Deletes are refused with 409 while
 * something still references the entry, and that refusal is shown with
 * the reference count rather than retried or forced — the classification
 * already saved on an expert must not disappear underneath it.
 */
export function TaxonomyPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { data: taxonomy, isPending } = useTaxonomy();

  const [failure, setFailure] = useState<{ key: string; count?: number } | null>(null);

  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: TAXONOMY_QUERY_KEY });

  const mutate = useMutation({
    mutationFn: (action: () => Promise<unknown>) => action(),
    onSuccess: () => {
      setFailure(null);
      toast.success(t("governance.taxonomy.saved"));
      void refresh();
    },
    onError: (error: unknown) => {
      setFailure({ key: taxonomyErrorKey(error), count: referenceCount(error) });
      // The dictionary may have moved on under us; re-read before the
      // operator decides what to do next.
      void refresh();
    },
  });

  const run = (action: () => Promise<unknown>) => mutate.mutate(action);

  if (isPending) {
    return (
      <div className="flex flex-col gap-3 p-6">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col gap-4 overflow-auto p-6">
      <Button variant="ghost" className="self-start" onClick={() => navigate("/experts")}>
        <ArrowLeft className="size-3.5" />
        {t("governance.taxonomy.back")}
      </Button>

      <h1 className="text-xl font-semibold">{t("governance.taxonomy.title")}</h1>

      {failure && (
        <Alert variant="destructive">
          <CircleAlert />
          <AlertDescription>
            {t(failure.key, { count: failure.count ?? 0 })}
          </AlertDescription>
        </Alert>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <TaxonomySection
          kind="category"
          entries={taxonomy?.categories ?? []}
          busy={mutate.isPending}
          onCreate={(name) => run(() => governanceApi.createCategory(name))}
          onDelete={(id) => run(() => governanceApi.deleteCategory(id))}
        />

        <FolderSection
          folders={taxonomy?.folders ?? []}
          categories={taxonomy?.categories ?? []}
          busy={mutate.isPending}
          onCreate={(name, categoryId) =>
            run(() => governanceApi.createFolder(name, categoryId))
          }
          onDelete={(id) => run(() => governanceApi.deleteFolder(id))}
        />

        <TaxonomySection
          kind="tag"
          entries={taxonomy?.tags ?? []}
          busy={mutate.isPending}
          onCreate={(name) => run(() => governanceApi.createTag(name))}
          onDelete={(id) => run(() => governanceApi.deleteTag(id))}
        />
      </div>
    </div>
  );
}

interface SectionProps {
  kind: Kind;
  entries: Array<Category | Tag>;
  busy: boolean;
  onCreate: (name: string) => void;
  onDelete: (id: string) => void;
}

function TaxonomySection({ kind, entries, busy, onCreate, onDelete }: SectionProps) {
  const { t } = useTranslation();
  const [name, setName] = useState("");
  const duplicate = entries.some(
    (entry) => entry.name.trim().toLowerCase() === name.trim().toLowerCase(),
  );

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{t(`governance.taxonomy.${kind}`)}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <form
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (!name.trim() || duplicate) return;
            onCreate(name.trim());
            setName("");
          }}
        >
          <Input
            value={name}
            placeholder={t("governance.taxonomy.newName")}
            onChange={(event) => setName(event.target.value)}
          />
          <Button type="submit" disabled={busy || !name.trim() || duplicate}>
            {busy ? <Loader2 className="size-3.5 animate-spin" /> : <Plus className="size-3.5" />}
          </Button>
        </form>
        {duplicate && (
          <p className="text-destructive text-xs">{t("governance.errors.duplicateName")}</p>
        )}
        <EntryTable entries={entries} busy={busy} onDelete={onDelete} />
      </CardContent>
    </Card>
  );
}

interface FolderSectionProps {
  folders: Folder[];
  categories: Category[];
  busy: boolean;
  onCreate: (name: string, categoryId: string | null) => void;
  onDelete: (id: string) => void;
}

function FolderSection({
  folders,
  categories,
  busy,
  onCreate,
  onDelete,
}: FolderSectionProps) {
  const { t } = useTranslation();
  const [name, setName] = useState("");
  const [categoryId, setCategoryId] = useState<string>(NONE);
  const duplicate = folders.some(
    (folder) =>
      folder.name.trim().toLowerCase() === name.trim().toLowerCase() &&
      (folder.category_id ?? NONE) === categoryId,
  );

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{t("governance.taxonomy.folder")}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <form
          className="flex flex-col gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (!name.trim() || duplicate) return;
            onCreate(name.trim(), categoryId === NONE ? null : categoryId);
            setName("");
          }}
        >
          <Input
            value={name}
            placeholder={t("governance.taxonomy.newName")}
            onChange={(event) => setName(event.target.value)}
          />
          <div className="flex gap-2">
            <Select value={categoryId} onValueChange={setCategoryId}>
              <SelectTrigger className="flex-1">
                <SelectValue placeholder={t("governance.form.none")} />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={NONE}>{t("governance.form.none")}</SelectItem>
                {categories.map((category) => (
                  <SelectItem key={category.id} value={category.id}>
                    {category.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Button type="submit" disabled={busy || !name.trim() || duplicate}>
              {busy ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <Plus className="size-3.5" />
              )}
            </Button>
          </div>
        </form>
        {duplicate && (
          <p className="text-destructive text-xs">{t("governance.errors.duplicateName")}</p>
        )}
        <EntryTable
          entries={folders}
          busy={busy}
          onDelete={onDelete}
          secondary={(entry) =>
            categories.find((c) => c.id === (entry as Folder).category_id)?.name ?? "—"
          }
        />
      </CardContent>
    </Card>
  );
}

interface EntryTableProps {
  entries: Array<Category | Folder | Tag>;
  busy: boolean;
  onDelete: (id: string) => void;
  secondary?: (entry: Category | Folder | Tag) => string;
}

function EntryTable({ entries, busy, onDelete, secondary }: EntryTableProps) {
  const { t } = useTranslation();
  if (entries.length === 0) {
    return <p className="text-muted-foreground text-xs">{t("governance.taxonomy.empty")}</p>;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>{t("governance.taxonomy.name")}</TableHead>
          {secondary && <TableHead>{t("governance.taxonomy.category")}</TableHead>}
          <TableHead className="w-10" />
        </TableRow>
      </TableHeader>
      <TableBody>
        {entries.map((entry) => (
          <TableRow key={entry.id}>
            <TableCell>{entry.name}</TableCell>
            {secondary && (
              <TableCell className="text-muted-foreground text-xs">
                {secondary(entry)}
              </TableCell>
            )}
            <TableCell>
              <Button
                size="sm"
                variant="ghost"
                disabled={busy}
                aria-label={t("common.delete")}
                onClick={() => onDelete(entry.id)}
              >
                <Trash2 className="size-3.5" />
              </Button>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
