import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, governanceApi } from "../api/client";
import {
  emptyMetadata,
  hasErrors,
  toBindRequest,
  validateBindForm,
  validateMetadata,
  NAME_MAX_LENGTH,
} from "../lib/bindForm";
import { bindErrorKey } from "../lib/errors";

describe("bind form validation", () => {
  it("requires a governance name that is not just whitespace", () => {
    const errors = validateMetadata({ ...emptyMetadata(), name: "   " });
    expect(errors.name).toBe("governance.errors.nameRequired");
    expect(hasErrors(errors)).toBe(true);
  });

  it("rejects an over-long name", () => {
    const errors = validateMetadata({
      ...emptyMetadata(),
      name: "x".repeat(NAME_MAX_LENGTH + 1),
    });
    expect(errors.name).toBe("governance.errors.nameTooLong");
  });

  it("rejects a folder that belongs to another category", () => {
    const errors = validateMetadata(
      { ...emptyMetadata("Analyst"), categoryId: "cat_a", folderId: "fld_b" },
      { folderCategory: { fld_b: "cat_b" } },
    );
    expect(errors.folderId).toBe("governance.errors.folderCategoryMismatch");
  });

  it("accepts a folder with no owning category", () => {
    const errors = validateMetadata(
      { ...emptyMetadata("Analyst"), categoryId: "cat_a", folderId: "fld_free" },
      { folderCategory: { fld_free: null } },
    );
    expect(hasErrors(errors)).toBe(false);
  });

  it("requires a selected agent rather than a typed id", () => {
    const errors = validateBindForm({
      agentId: null,
      metadata: emptyMetadata("Analyst"),
    });
    expect(errors.agentId).toBe("governance.errors.agentRequired");
  });

  it("builds a bind_existing request with trimmed enterprise fields", () => {
    const request = toBindRequest({
      agentId: "rec_1",
      metadata: {
        name: "  Industry analyst  ",
        description: "  desc  ",
        status: "active",
        categoryId: "cat_a",
        folderId: null,
        tagIds: ["tag_1"],
      },
    });
    expect(request).toEqual({
      mode: "bind_existing",
      agent_id: "rec_1",
      name: "Industry analyst",
      description: "desc",
      status: "active",
      category_id: "cat_a",
      folder_id: null,
      tag_ids: ["tag_1"],
    });
  });

  it("refuses to build a request without a selected agent", () => {
    expect(() =>
      toBindRequest({ agentId: null, metadata: emptyMetadata("Analyst") }),
    ).toThrow();
  });
});

describe("bind submission against a mocked fetch", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function respond(status: number, body: unknown) {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      }),
    );
  }

  it("posts the bind request same-origin with the session, never a token", async () => {
    respond(201, { expert_id: "exp_1", agent_id: "rec_1", name: "Analyst" });

    await governanceApi.bindExisting(
      toBindRequest({ agentId: "rec_1", metadata: emptyMetadata("Analyst") }),
    );

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/experts");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");

    const headers = new Headers(init.headers);
    expect(headers.get("X-AS-Actor-Context")).toBe("admin");
    expect(headers.has("Authorization")).toBe(false);
    expect(JSON.parse(String(init.body))).toMatchObject({
      mode: "bind_existing",
      agent_id: "rec_1",
    });
  });

  it("surfaces a structured conflict as a typed error with its own message", async () => {
    respond(409, {
      detail: {
        message: "agent already bound",
        error_code: "BINDING_CONFLICT",
        agent_id: "rec_1",
      },
    });

    const error = await governanceApi
      .bindExisting(toBindRequest({ agentId: "rec_1", metadata: emptyMetadata("Analyst") }))
      .catch((err: unknown) => err);

    expect(error).toBeInstanceOf(ApiError);
    const apiError = error as ApiError;
    expect(apiError.status).toBe(409);
    expect(apiError.errorCode).toBe("BINDING_CONFLICT");
    expect(apiError.detail.agent_id).toBe("rec_1");
    expect(bindErrorKey(apiError)).toBe("governance.errors.bindingConflict");
  });

  it("keeps a shared read-only refusal distinct from a generic failure", async () => {
    respond(403, {
      detail: {
        message: "shared read-only agents cannot be taken under governance",
        error_code: "SHARED_AGENT_NOT_BINDABLE",
      },
    });

    const error = await governanceApi
      .bindExisting(toBindRequest({ agentId: "rec_2", metadata: emptyMetadata("Shared") }))
      .catch((err: unknown) => err);

    expect(bindErrorKey(error)).toBe("governance.errors.sharedReadOnly");
    expect(bindErrorKey(new Error("boom"))).toBe("governance.errors.bindFailed");
  });

  it("falls back to the plain-string detail shape", async () => {
    respond(400, { detail: "agent_id required when binding existing" });

    const error = (await governanceApi
      .bindExisting(toBindRequest({ agentId: "rec_3", metadata: emptyMetadata("X") }))
      .catch((err: unknown) => err)) as ApiError;

    expect(error.message).toBe("agent_id required when binding existing");
    expect(error.errorCode).toBeUndefined();
  });
});
