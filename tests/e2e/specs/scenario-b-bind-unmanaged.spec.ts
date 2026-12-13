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
  visibleTo,
  type NativeRecord,
} from "./harness";

/**
 * Scenario B — take an agent the admin can already see under governance.
 *
 * The point of the scenario is what must *not* happen: binding is a
 * governance-side record, so the native service may be read but never
 * written. The stub counts every call, so "no native write" is an assertion
 * rather than a claim.
 *
 * Serial on purpose: the later cases are about what the first bind left
 * behind, and a fresh database per case would have nothing to look at.
 */
test.describe.serial("scenario B — bind an unmanaged native agent", () => {
  let seed: NativeRecord[];
  let target: NativeRecord;

  test.beforeEach(async ({ request }) => {
    await resetNativeMetrics(request);
    seed = await seededAgents(request);
    target = ownedBy(seed, NATIVE_USERS.admin, "Sales Analyst");
  });

  test("binds the record the operator picked, and writes nothing natively", async ({
    page,
    request,
  }) => {
    await useEnglish(page);
    await loginAs(page, "admin");

    await expect(page).toHaveURL(/\/experts$/);
    await expect(page.getByRole("heading", { name: "Expert governance" })).toBeVisible();

    // The seed holds a second agent with the same display name, owned by
    // someone else and shared read-only. Both rows are expected; only one of
    // them may be bound, and the relation badge is what tells them apart.
    const sameName = page.getByRole("row").filter({ hasText: "Sales Analyst" });
    await expect(sameName).toHaveCount(2);

    const unmanaged = sameName.filter({ hasText: "Not managed" });
    const restricted = sameName.filter({ hasText: "Cannot be managed" });
    await expect(unmanaged).toHaveCount(1);
    await expect(restricted).toHaveCount(1);
    await expect(restricted.getByRole("button", { name: "Bind", exact: true })).toHaveCount(
      0,
    );

    await unmanaged.getByRole("button", { name: "Bind", exact: true }).click();

    const dialog = page.getByRole("dialog");
    await expect(
      dialog.getByRole("heading", { name: "Bind an existing agent" }),
    ).toBeVisible();

    // The governance name defaults to the native name and is independent
    // afterwards, so the spec renames it to tell the two apart later.
    const nameField = dialog.getByLabel("Governance name");
    await expect(nameField).toHaveValue("Sales Analyst");
    await nameField.fill("Sales Analyst (governed)");

    await dialog.getByRole("button", { name: "Bind", exact: true }).click();

    await expect(page).toHaveURL(/\/experts\/exp_[A-Za-z0-9_-]+$/);
    await expect(
      page.getByRole("heading", { name: "Sales Analyst (governed)" }),
    ).toBeVisible();

    // Exact match matters: the decoy's record id contains this one as a
    // substring, so a loose assertion would pass for the wrong agent.
    await expect(page.getByText(target.id, { exact: true })).toBeVisible();

    const metrics = await nativeMetrics(request);
    expectNoNativeWrites(metrics);
    // The Extension did read the native list, and did so as the admin the
    // entry forwarded — never as an anonymous or browser-chosen user.
    expect(metrics.counters["GET /agent/"] ?? 0).toBeGreaterThan(0);
    expect(metrics.identities.missing_user_id).toBe(0);
    expect(Object.keys(metrics.identities.by_user)).toEqual([NATIVE_USERS.admin]);
  });

  test("the bound agent is reported as managed on the next load", async ({ page }) => {
    await useEnglish(page);
    await loginAs(page, "admin");

    const row = page
      .getByRole("row")
      .filter({ hasText: "Sales Analyst (governed)" });
    await expect(row).toHaveCount(1);
    await expect(row.getByText("Managed")).toBeVisible();
    // Managed rows are not bind candidates; offering one is how a second
    // relation for the same agent gets created.
    await expect(row.getByRole("button", { name: "Bind", exact: true })).toHaveCount(0);
  });

  test("binding the same agent again replays instead of duplicating", async ({
    page,
    request,
  }) => {
    await useEnglish(page);
    await loginAs(page, "admin");

    const replay = await page.request.post("/api/v1/experts", {
      data: {
        mode: "bind_existing",
        agent_id: target.id,
        name: "Sales Analyst (governed)",
        description: "",
        status: "draft",
        category_id: null,
        folder_id: null,
        tag_ids: [],
      },
    });
    // 200 is the replay of an identical intent; 201 would mean a second
    // relation was created for the same agent.
    expect(replay.status()).toBe(200);
    expectNoNativeWrites(await nativeMetrics(request));
  });

  test("the nested data.id is not an agent the server will bind", async ({ page }) => {
    await useEnglish(page);
    await loginAs(page, "admin");

    const response = await page.request.post("/api/v1/experts", {
      data: {
        mode: "bind_existing",
        agent_id: target.data.id,
        name: "Bound by nested id",
      },
    });
    // The decoy record carrying this id is a read-only share, so the refusal
    // is about ownership rather than visibility — either way it is a refusal.
    expect(response.status()).toBeGreaterThanOrEqual(400);
    expect(response.status()).toBeLessThan(500);
  });

  test("the entry decides the native identity, not the browser", async ({
    page,
    request,
  }) => {
    await useEnglish(page);
    await loginAs(page, "admin");

    const smuggled = await page.request.get("/native-api/agent/", {
      headers: { "X-User-ID": NATIVE_USERS.employee },
    });
    expect(smuggled.ok()).toBeTruthy();
    const body = (await smuggled.json()) as { agents: Array<{ id: string }> };
    const returned = body.agents.map((agent) => agent.id).sort();
    const expected = visibleTo(seed, NATIVE_USERS.admin)
      .map((record) => record.id)
      .sort();
    expect(returned).toEqual(expected);

    // Without the entry's session there is no identity to forward at all.
    // `request` is a separate context, so it carries no harness cookie.
    const anonymous = await request.get("/native-api/agent/");
    expect(anonymous.status()).toBe(401);
    // The 401 was the entry's: the stub never saw a call without an identity.
    const metrics = await nativeMetrics(request);
    expect(metrics.identities.missing_user_id).toBe(0);
  });
});
