import { expect, test } from "@playwright/test";

const SHARED_RUN = process.env.E2E_SHARED_RUN;

test.beforeEach(({ page }) => {
  page.on("pageerror", (error) => {
    throw error;
  });
});

test("landing page leads to the live examples", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("works in one client and fails in Kiro");
  await page.getByRole("main").getByRole("link", { name: "Run a live example" }).first().click();
  await expect(page).toHaveURL(/\/app\/examples/);
  await expect(page.getByText("Slow startup and a short connection timeout").first()).toBeVisible();
});

test("the examples page lists the live scenarios", async ({ page }) => {
  const response = await page.goto("/app/examples");
  expect(response?.status()).toBe(200);
  for (const title of ["Healthy stdio server", "Slow startup and a short connection timeout", "Server-side tool failure"]) {
    await expect(page.getByText(title).first()).toBeVisible();
  }
});

test("every documentation page opens", async ({ page }) => {
  for (const slug of ["setup", "architecture", "security", "crew", "verification", "compatibility"]) {
    const response = await page.goto(`/docs/${slug}`);
    expect(response?.status(), slug).toBe(200);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  }
});

test("the old limitations link still resolves", async ({ page }) => {
  await page.goto("/docs/limitations");
  await expect(page).toHaveURL(/\/docs\/compatibility/);
});

test("a shared run opens without an account", async ({ page }) => {
  test.skip(!SHARED_RUN, "set E2E_SHARED_RUN to a published run ID");
  await page.goto(`/runs/${SHARED_RUN}`);
  await expect(page.getByText("Reference SDK").first()).toBeVisible();
  await expect(page.getByText("Kiro CLI").first()).toBeVisible();
});

test("an unpublished run is not exposed", async ({ request }) => {
  const response = await request.get("/api/v1/public/runs/00000000-0000-4000-8000-000000000000");
  expect(response.status()).toBe(404);
});
