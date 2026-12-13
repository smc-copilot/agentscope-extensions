import type { BindExistingRequest, ExpertStatus } from "../api/types";

/**
 * Shared shape and validation for the enterprise metadata captured when
 * binding an existing agent, creating-and-binding, or editing a governed
 * expert. One definition so the three entry points cannot drift.
 */
export interface ExpertMetadataValues {
  name: string;
  description: string;
  status: ExpertStatus;
  categoryId: string | null;
  folderId: string | null;
  tagIds: string[];
}

export const NAME_MAX_LENGTH = 128;

export function emptyMetadata(name = ""): ExpertMetadataValues {
  return {
    name,
    description: "",
    status: "draft",
    categoryId: null,
    folderId: null,
    tagIds: [],
  };
}

export type MetadataField = "name" | "folderId";

/** i18n keys under `governance.errors.*`, keyed by the field they belong to. */
export type MetadataErrors = Partial<Record<MetadataField, string>>;

export interface ValidationContext {
  /** Folder → owning category, so a folder cannot contradict the category. */
  folderCategory?: Record<string, string | null>;
}

export function validateMetadata(
  values: ExpertMetadataValues,
  context: ValidationContext = {},
): MetadataErrors {
  const errors: MetadataErrors = {};
  const name = values.name.trim();
  if (!name) {
    errors.name = "governance.errors.nameRequired";
  } else if (name.length > NAME_MAX_LENGTH) {
    errors.name = "governance.errors.nameTooLong";
  }
  if (values.folderId && values.categoryId) {
    const owning = context.folderCategory?.[values.folderId];
    if (owning && owning !== values.categoryId) {
      errors.folderId = "governance.errors.folderCategoryMismatch";
    }
  }
  return errors;
}

export interface BindFormState {
  agentId: string | null;
  metadata: ExpertMetadataValues;
}

export type BindErrors = MetadataErrors & { agentId?: string };

/**
 * The agent id always comes from a picked candidate — there is no manual
 * id field anywhere in this module, so an empty id means "nothing selected"
 * rather than "the operator typed something wrong".
 */
export function validateBindForm(
  state: BindFormState,
  context: ValidationContext = {},
): BindErrors {
  const errors: BindErrors = validateMetadata(state.metadata, context);
  if (!state.agentId) errors.agentId = "governance.errors.agentRequired";
  return errors;
}

export function hasErrors(errors: Record<string, string | undefined>): boolean {
  return Object.values(errors).some(Boolean);
}

export function toBindRequest(state: BindFormState): BindExistingRequest {
  if (!state.agentId) {
    throw new Error("toBindRequest called without a selected agent");
  }
  return {
    mode: "bind_existing",
    agent_id: state.agentId,
    name: state.metadata.name.trim(),
    description: state.metadata.description.trim(),
    status: state.metadata.status,
    category_id: state.metadata.categoryId,
    folder_id: state.metadata.folderId,
    tag_ids: state.metadata.tagIds,
  };
}
