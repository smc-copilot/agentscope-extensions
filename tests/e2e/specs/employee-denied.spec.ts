import { expect, test } from "@playwright/test";

import {
  NATIVE_USERS,
  expectNoNativeWrites,
  loginAs,
  nativeMetrics,
  ownedBy,
  resetNativeMetrics,
  seededAgents,
  useEnglish,
  type NativeRecord,
} from "./harness";

/**
 * An employee session reaches the governance URLs and is refused — by the
 * server, on every call, not by a hidden nav item. The employee is on the
 * runtime chain, so even a forged management role would not help: the two
 * PRD-02 chains never substitute for one another.
 */
test.describe("employee is denied expert governance", () => {
  let seed: NativeRecord[];

  test.beforeEach(async ({ request }) => {
    await resetNativeMetrics(request);
    seed = await seededAgents(request);
  });

  test("the governance screen renders the refusal, not an empty table", async ({
    page,
  }) => {
    await useEnglish(page);
    await loginAs(page, "employee");

    await expect(page).toHaveURL(/\/experts$/);
    await expect(
      page.getByText("Expert governance is not available for this identity"),
    ).toBeVisible();
    await expect(
      page.getByText("Your account does not carry an expert management role."),
    ).toBeVisible();
    // An empty table would read as "nothing is governed" rather than
    // "you may not look".
    await expect(page.getByRole("table")).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: "Bind existing agent" }),
    ).toHaveCount(0);
  });

  test("the detail URL is gated too, not just the list", async ({ page }) => {
    await useEnglish(page);
    await loginAs(page, "employee");

    await page.goto("/experts/exp_whatever");
    await expect(
      page.getByText("Expert governance is not available for this identity"),
    ).toBeVisible();
  });

  test("governance reads and writes are refused with 403", async ({ page }) => {
    await useEnglish(page);
    await loginAs(page, "employee");

    const overview = await page.request.get("/api/v1/expert-governance/overview");
    expect(overview.status()).toBe(403);

    const list = await page.request.get("/api/v1/experts");
    expect(list.status()).toBe(403);

    const target = ownedBy(seed, NATIVE_USERS.admin, "Sales Analyst");
    const bind = await page.request.post("/api/v1/experts", {
      data: {
        mode: "bind_existing",
        agent_id: target.id,
        name: "Smuggled by employee",
      },
      // The entry strips every identity-shaped header before forwarding, so
      // these are a test of the proxy as much as of the role check.
      headers: {
        "X-AS-Actor-Context": "admin",
        "X-AS-User-Roles": "platform_admin",
        "X-AS-User-Subject": "admin@corp.example",
        "X-AS-Native-User-Id": NATIVE_USERS.admin,
      },
    });
    expect(bind.status()).toBe(403);
  });

  test("the refusal costs the native service nothing", async ({ page, request }) => {
    await useEnglish(page);
    await loginAs(page, "employee");
    await page.goto("/experts");
    await expect(
      page.getByText("Expert governance is not available for this identity"),
    ).toBeVisible();

    const metrics = await nativeMetrics(request);
    expectNoNativeWrites(metrics);
    // A request refused before any business logic ran must not have reached
    // the native service as anybody, least of all as the admin.
    expect(metrics.identities.by_user[NATIVE_USERS.admin] ?? 0).toBe(0);
  });
});
