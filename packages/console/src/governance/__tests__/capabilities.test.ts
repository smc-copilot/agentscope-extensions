import { describe, expect, it } from "vitest";

import type { GovernanceItem, OverviewResponse } from "../api/types";
import {
  allows,
  bindableAgentIds,
  canBindRow,
  canDebugRow,
  canOpenDetail,
  visibleRowActions,
} from "../lib/capabilities";

function item(overrides: Partial<GovernanceItem> = {}): GovernanceItem {
  return { agent_id: "rec_1", relation: "unmanaged", capabilities: {}, ...overrides };
}

describe("capability gating", () => {
  it("treats a missing capability as a denial", () => {
    expect(allows(undefined, "bind")).toBe(false);
    expect(allows({}, "edit_metadata")).toBe(false);
    expect(allows({ can_edit_metadata: false }, "edit_metadata")).toBe(false);
    expect(allows({ can_edit_metadata: true }, "edit_metadata")).toBe(true);
  });

  it("does not infer bind rights from native edit rights", () => {
    const shared = item({
      native: { agent_id: "rec_1", name: "Shared", editable: true },
      relation: "restricted",
      reason_code: "SHARED_READ_ONLY",
      capabilities: { can_edit_native: true },
    });
    expect(canBindRow(shared)).toBe(false);
    expect(visibleRowActions(shared)).toEqual(["edit_native"]);
  });

  it("refuses to bind a row with no visible native record", () => {
    const governanceOnly = item({
      relation: "not_visible",
      native: null,
      capabilities: { can_bind: true },
    });
    expect(canBindRow(governanceOnly)).toBe(false);
  });

  it("allows binding when the server cleared it and a native record exists", () => {
    const bindable = item({
      native: { agent_id: "rec_1", name: "Analyst", editable: true },
      capabilities: { can_bind: true },
    });
    expect(canBindRow(bindable)).toBe(true);
  });

  it("needs an expert record before offering the detail route", () => {
    expect(canOpenDetail(item())).toBe(false);
    expect(
      canOpenDetail(
        item({
          expert: {
            expert_id: "exp_1",
            name: "Analyst",
            description: "",
            owner_id: "u1",
            status: "active",
            tag_ids: [],
            updated_at: "2026-01-01T00:00:00Z",
          },
        }),
      ),
    ).toBe(true);
  });

  it("needs a verified agent id before offering debug", () => {
    expect(canDebugRow(item({ agent_id: null, capabilities: { can_debug: true } }))).toBe(
      false,
    );
    expect(canDebugRow(item({ capabilities: { can_debug: true } }))).toBe(true);
  });

  it("lists actions in a stable order, capabilities only", () => {
    const managed = item({
      relation: "managed",
      native: { agent_id: "rec_1" },
      capabilities: {
        can_edit_metadata: true,
        can_debug: true,
        can_archive: true,
        can_view_resources: true,
      },
    });
    expect(visibleRowActions(managed)).toEqual([
      "edit_metadata",
      "debug",
      "archive",
      "view_resources",
    ]);
  });
});

describe("bind candidate intersection", () => {
  it("collects only the agents the server marked bindable", () => {
    const overview = {
      native: { state: "ok", complete: true, visible_count: 3 },
      governance: { state: "ok", complete: true, visible_count: 1 },
      page: 1,
      page_size: 20,
      total: 3,
      capabilities: {},
      items: [
        item({
          agent_id: "rec_1",
          native: { agent_id: "rec_1" },
          capabilities: { can_bind: true },
        }),
        item({
          agent_id: "rec_2",
          relation: "restricted",
          native: { agent_id: "rec_2", editable: true },
          capabilities: { can_edit_native: true },
        }),
        item({ agent_id: "rec_3", relation: "not_visible", capabilities: { can_bind: true } }),
      ],
    } as OverviewResponse;

    expect([...bindableAgentIds(overview)]).toEqual(["rec_1"]);
  });

  it("is empty when there is no overview to intersect with", () => {
    expect(bindableAgentIds(null).size).toBe(0);
  });
});
