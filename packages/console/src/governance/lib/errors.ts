import { ApiError } from "../api/client";

/**
 * Each refusal gets its own message because each one calls for a different
 * next step: a conflict means stop, an unverified native list means retry,
 * a shared read-only agent means this is not yours to govern. Collapsing
 * them into one "failed" string is what sent operators off to create a
 * duplicate expert in the previous console.
 */
export function bindErrorKey(error: unknown): string {
  if (!(error instanceof ApiError)) return "governance.errors.bindFailed";
  switch (error.errorCode) {
    case "AGENT_NOT_VISIBLE":
      return "governance.errors.agentNotVisible";
    case "SHARED_AGENT_NOT_BINDABLE":
      return "governance.errors.sharedReadOnly";
    case "BINDING_CONFLICT":
      return "governance.errors.bindingConflict";
    case "ARCHIVED_HISTORY":
      return "governance.errors.archivedHistory";
    case "NATIVE_UNVERIFIED":
      return "governance.errors.nativeUnverified";
    case "NATIVE_IDENTITY_UNMAPPED":
      return "governance.errors.nativeIdentityUnmapped";
    case "INVALID_CATEGORY":
    case "INVALID_FOLDER":
    case "INVALID_TAG":
      return "governance.errors.invalidTaxonomy";
    case "PERSIST_FAILED":
      return "governance.errors.persistFailed";
    case "AGENTSCOPE_UNAVAILABLE":
    case "AGENTSCOPE_TIMEOUT":
      return "governance.errors.nativeUnavailable";
    case "AGENTSCOPE_AUTH_FAILED":
      return "governance.errors.nativeForbidden";
    default:
      return error.isForbidden
        ? "governance.errors.forbidden"
        : "governance.errors.bindFailed";
  }
}

/** Taxonomy deletes answer 409 with the number of referencing experts. */
export function taxonomyErrorKey(error: unknown): string {
  if (error instanceof ApiError && error.errorCode === "TAXONOMY_IN_USE") {
    return "governance.errors.taxonomyInUse";
  }
  if (error instanceof ApiError && error.isConflict) {
    return "governance.errors.taxonomyConflict";
  }
  return "governance.errors.taxonomyFailed";
}

export function referenceCount(error: unknown): number | undefined {
  return error instanceof ApiError ? error.detail.reference_count : undefined;
}

/** Falls back to the server's own message when we have no mapping for it. */
export function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}
