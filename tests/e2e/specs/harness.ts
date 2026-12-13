import type { APIRequestContext, Page } from "@playwright/test";
import { expect } from "@playwright/test";

/**
 * Shared access to the harness. Nothing here hardcodes an agent id: the stub
 * randomises them per run and hands out one record whose id is another's
 * nested `data.id`, so a spec has to read the seed and pick deliberately.
 */

export const STUB_URL = process.env.E2E_NATIVE_STUB_URL ?? "http://127.0.0.1:18092";
export const ENTRY_URL = process.env.E2E_BASE_URL ?? "http://127.0.0.1:18090";

export type HarnessRole = "admin" | "developer" | "employee";

export const NATIVE_USERS = {
  admin: "native-admin",
  developer: "native-dev",
  employee: "native-employee",
  peer: "native-peer",
} as const;

export interface NativeRecord {
  id: string;
  user_id: string;
  source: string | null;
  editable: boolean | null;
  shared_with?: string[];
  data: { id: string; name: string };
}

export interface NativeMetrics {
  counters: Record<string, number>;
  writes: {
    total: number;
    by_route: Record<string, number>;
    calls: Array<{ method: string; route: string; user_id: string; body: unknown }>;
  };
  identities: { by_user: Record<string, number>; missing_user_id: number };
  agents: { total: number };
}

export async function resetNativeMetrics(request: APIRequestContext): Promise<void> {
  const response = await request.post(`${STUB_URL}/__metrics/reset`);
  expect(response.ok(), "native stub should accept a metrics reset").toBeTruthy();
}

export async function nativeMetrics(request: APIRequestContext): Promise<NativeMetrics> {
  const response = await request.get(`${STUB_URL}/__metrics`);
  expect(response.ok(), "native stub should report metrics").toBeTruthy();
  return (await response.json()) as NativeMetrics;
}

export async function seededAgents(request: APIRequestContext): Promise<NativeRecord[]> {
  const response = await request.get(`${STUB_URL}/__agents`);
  expect(response.ok(), "native stub should expose its seed").toBeTruthy();
  const body = (await response.json()) as { agents: NativeRecord[] };
  return body.agents;
}

/** Records the given native user may see: their own, plus read-only shares. */
export function visibleTo(records: NativeRecord[], nativeUser: string): NativeRecord[] {
  return records.filter(
    (record) =>
      record.user_id === nativeUser || (record.shared_with ?? []).includes(nativeUser),
  );
}

export function ownedBy(
  records: NativeRecord[],
  nativeUser: string,
  name: string,
): NativeRecord {
  const match = records.find(
    (record) => record.user_id === nativeUser && record.data.name === name,
  );
  if (!match) {
    throw new Error(
      `seed has no agent named "${name}" owned by ${nativeUser}; ` +
        `found ${records.map((r) => `${r.user_id}/${r.data.name}`).join(", ")}`,
    );
  }
  return match;
}

/**
 * Pins the UI language. Detection order is localStorage then navigator, and
 * the init script runs before the app boots on every navigation.
 */
export async function useEnglish(page: Page): Promise<void> {
  await page.addInitScript(() => {
    window.localStorage.setItem("i18nextLng", "en");
  });
}

/** The entry is the only thing that can start a session. */
export async function loginAs(page: Page, role: HarnessRole): Promise<void> {
  const response = await page.goto(`/__harness/login?as=${role}`);
  expect(response?.ok(), `login as ${role} should land on a page`).toBeTruthy();
}

export function expectNoNativeWrites(metrics: NativeMetrics): void {
  expect(
    metrics.writes.total,
    `native writes were expected to be 0, got ${JSON.stringify(metrics.writes.by_route)}`,
  ).toBe(0);
  expect(metrics.counters["POST /agent/"] ?? 0).toBe(0);
  expect(metrics.counters["PATCH /agent/{agent_id}"] ?? 0).toBe(0);
  expect(metrics.counters["DELETE /agent/{agent_id}"] ?? 0).toBe(0);
}
