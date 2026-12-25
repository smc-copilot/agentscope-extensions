import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useTranslation } from "@/i18n/useI18n";

import type { ExpertStatus, TaxonomySnapshot } from "../api/types";
import type { ExpertMetadataValues, MetadataErrors } from "../lib/bindForm";

/** Radix selects reject an empty value, so "no choice" needs its own token. */
const NONE = "__none__";

interface Props {
  values: ExpertMetadataValues;
  errors: MetadataErrors;
  taxonomy: TaxonomySnapshot | null;
  disabled?: boolean;
  draftOnly?: boolean;
  /** Owner is read-only: it comes from the trusted principal, never typed. */
  ownerLabel: string;
  onChange: (patch: Partial<ExpertMetadataValues>) => void;
}

const STATUSES: ExpertStatus[] = ["draft", "active"];

/**
 * Enterprise fields only. The native definition (name on the agent, system
 * prompt, tools) belongs to the native edit dialog — keeping a second copy
 * here is what let the two drift apart in the previous console.
 */
export function ExpertMetadataForm({
  values,
  errors,
  taxonomy,
  disabled,
  draftOnly,
  ownerLabel,
  onChange,
}: Props) {
  const { t } = useTranslation();
  const folders = taxonomy?.folders ?? [];
  const visibleFolders = values.categoryId
    ? folders.filter((f) => !f.category_id || f.category_id === values.categoryId)
    : folders;

  const toggleTag = (tagId: string) => {
    const next = values.tagIds.includes(tagId)
      ? values.tagIds.filter((id) => id !== tagId)
      : [...values.tagIds, tagId];
    onChange({ tagIds: next });
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="governance-name">{t("governance.form.name")}</Label>
        <Input
          id="governance-name"
          value={values.name}
          disabled={disabled}
          aria-invalid={!!errors.name}
          onChange={(event) => onChange({ name: event.target.value })}
        />
        {errors.name && (
          <p className="text-destructive text-xs">{t(errors.name)}</p>
        )}
      </div>

      <div className="flex flex-col gap-1.5">
        <Label htmlFor="governance-description">{t("governance.form.description")}</Label>
        <Input
          id="governance-description"
          value={values.description}
          disabled={disabled}
          onChange={(event) => onChange({ description: event.target.value })}
        />
      </div>

      <div className="flex flex-col gap-1.5">
        <Label>{t("governance.form.owner")}</Label>
        <p className="text-muted-foreground text-sm">{ownerLabel}</p>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div className="flex flex-col gap-1.5">
          <Label>{t("governance.form.category")}</Label>
          <Select
            value={values.categoryId ?? NONE}
            disabled={disabled}
            onValueChange={(value) =>
              onChange({
                categoryId: value === NONE ? null : value,
                // A folder that belongs to another category would otherwise
                // survive the switch and be rejected only on save.
                folderId: null,
              })
            }
          >
            <SelectTrigger>
              <SelectValue placeholder={t("governance.form.none")} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={NONE}>{t("governance.form.none")}</SelectItem>
              {(taxonomy?.categories ?? []).map((category) => (
                <SelectItem key={category.id} value={category.id}>
                  {category.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="flex flex-col gap-1.5">
          <Label>{t("governance.form.folder")}</Label>
          <Select
            value={values.folderId ?? NONE}
            disabled={disabled}
            onValueChange={(value) =>
              onChange({ folderId: value === NONE ? null : value })
            }
          >
            <SelectTrigger aria-invalid={!!errors.folderId}>
              <SelectValue placeholder={t("governance.form.none")} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={NONE}>{t("governance.form.none")}</SelectItem>
              {visibleFolders.map((folder) => (
                <SelectItem key={folder.id} value={folder.id}>
                  {folder.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {errors.folderId && (
            <p className="text-destructive text-xs">{t(errors.folderId)}</p>
          )}
        </div>
      </div>

      {!draftOnly && (
      <div className="flex flex-col gap-1.5">
        <Label>{t("governance.form.status")}</Label>
        <Select
          value={values.status}
          disabled={disabled}
          onValueChange={(value) => onChange({ status: value as ExpertStatus })}
        >
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {STATUSES.map((status) => (
              <SelectItem key={status} value={status}>
                {t(`governance.status.${status}`)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      )}


      <div className="flex flex-col gap-1.5">
        <Label>{t("governance.form.tags")}</Label>
        {(taxonomy?.tags ?? []).length === 0 ? (
          <p className="text-muted-foreground text-xs">{t("governance.form.noTags")}</p>
        ) : (
          <div className="flex flex-wrap gap-1.5">
            {(taxonomy?.tags ?? []).map((tag) => {
              const active = values.tagIds.includes(tag.id);
              return (
                <Badge
                  key={tag.id}
                  variant={active ? "default" : "outline"}
                  className={disabled ? "opacity-50" : "cursor-pointer"}
                  role="checkbox"
                  aria-checked={active}
                  tabIndex={disabled ? -1 : 0}
                  onClick={() => !disabled && toggleTag(tag.id)}
                  onKeyDown={(event) => {
                    if (!disabled && (event.key === "Enter" || event.key === " ")) {
                      event.preventDefault();
                      toggleTag(tag.id);
                    }
                  }}
                >
                  {tag.name}
                </Badge>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
