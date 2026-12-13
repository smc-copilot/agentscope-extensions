import { describe, expect, it } from "vitest";

import type { GovernanceItem, RelationState, SourceStatus } from "../api/types";
import {
  healthDisplay,
  matchesTab,
  needsReview,
  relationDisplay,
  rowNames,
  sourceCount,
  tabForRelation,
} from "../lib/relation";

const ALL_RELATIONS: RelationState[] = [
  "unmanaged",
  "managed",
  "archived",
  "restricted",
  "not_visible",
  "unverified",
  "conflict",
];

function item(overrides: Partial<GovernanceItem> = {}): GovernanceItem {
  return {
    agent_id: "rec_1",
    relation: "managed",
    binding_health: "HEALTHY",
    capabilities: {},
    ...overrides,
  };
}

describe("relation display mapping", () => {
  it("maps every relation the contract allows", () => {
    for (const relation of ALL_RELATIONS) {
      const display = relationDisplay(relation);
      expect(display.labelKey).toBe(`governance.relation.${relation}`);
      expect(display.variant).toBeTruthy();
    }
  });

  it("gives conflict a destructive treatment distinct from archived", () => {
    expect(relationDisplay("conflict").variant).toBe("destructive");
    expect(relationDisplay("archived").variant).not.toBe("destructive");
  });

  it("keeps unknown health apart from unhealthy", () => {
    expect(healthDisplay("UNKNOWN")?.labelKey).toBe("governance.health.unknown");
    expect(healthDisplay("UNHEALTHY")?.labelKey).toBe("governance.health.unhealthy");
    expect(healthDisplay(null)).toBeNull();
  });
});

describe("tab bucketing", () => {
  it("only buckets the three relations a tab stands for", () => {
    expect(tabForRelation("unmanaged")).toBe("unmanaged");
    expect(tabForRelation("managed")).toBe("managed");
    expect(tabForRelation("archived")).toBe("archived");
  });

  it("never files a degraded relation under 'not managed'", () => {
    for (const relation of ["restricted", "not_visible", "unverified", "conflict"] as const) {
      expect(tabForRelation(relation)).toBeNull();
      expect(matchesTab(relation, "unmanaged")).toBe(false);
      expect(matchesTab(relation, "all")).toBe(true);
    }
  });
});

describe("needs-review filter", () => {
  it("flags conflicts, unverified relations and invisible bindings", () => {
    expect(needsReview(item({ relation: "conflict", binding_health: "UNKNOWN" }))).toBe(true);
    expect(needsReview(item({ relation: "unverified", binding_health: "UNKNOWN" }))).toBe(true);
    expect(needsReview(item({ relation: "not_visible", binding_health: "UNHEALTHY" }))).toBe(
      true,
    );
    expect(needsReview(item({ relation: "managed", binding_health: "UNKNOWN" }))).toBe(true);
  });

  it("leaves a healthy managed row alone", () => {
    expect(needsReview(item())).toBe(false);
    expect(needsReview(item({ relation: "unmanaged" }))).toBe(false);
  });
});

describe("row names", () => {
  it("reports both names only when they disagree", () => {
    const differing = rowNames(
      item({
        native: { agent_id: "rec_1", name: "Analyst" },
        expert: {
          expert_id: "exp_1",
          name: "Industry analyst",
          description: "",
          owner_id: "u1",
          status: "active",
          tag_ids: [],
          updated_at: "2026-01-01T00:00:00Z",
        },
      }),
    );
    expect(differing.differs).toBe(true);

    const same = rowNames(item({ native: { agent_id: "rec_1", name: "Analyst" } }));
    expect(same.differs).toBe(false);
    expect(same.governanceName).toBeNull();
  });
});

describe("source counts", () => {
  it("reports a count only when the source is complete", () => {
    const ok: SourceStatus = { state: "ok", complete: true, visible_count: 3 };
    expect(sourceCount("governance.counts.native", ok)).toEqual({
      labelKey: "governance.counts.native",
      count: 3,
      complete: true,
      reasonKey: null,
    });
  });

  it("replaces a truncated count with the reason it is missing", () => {
    const partial: SourceStatus = { state: "partial", complete: false, visible_count: 20 };
    const result = sourceCount("governance.counts.native", partial);
    expect(result.count).toBeNull();
    expect(result.reasonKey).toBe("governance.source.partial");
  });

  it("does not turn a refusal into a zero", () => {
    const forbidden: SourceStatus = { state: "forbidden", complete: false };
    const result = sourceCount("governance.counts.native", forbidden);
    expect(result.count).toBeNull();
    expect(result.reasonKey).toBe("governance.source.forbidden");
  });
});
