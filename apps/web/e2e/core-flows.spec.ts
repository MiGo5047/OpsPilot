import { expect, test, type Page } from "@playwright/test";

const shots = process.env.E2E_SCREENSHOTS; // directory to save screenshots, optional

async function snap(page: Page, name: string) {
  if (shots) await page.screenshot({ path: `${shots}/${name}.png`, fullPage: true });
}

async function signInAs(page: Page, name: string) {
  await page.goto("/login");
  await page.getByRole("button", { name: new RegExp(name) }).click();
  await expect(page).toHaveURL(/\/dashboard/);
}

test("operator: dashboard, inventory, assistant proposal", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByText("Local development: sign in as")).toBeVisible();
  await snap(page, "01-login");

  await signInAs(page, "Mei Operator");
  await expect(page.getByText("Stock value by category")).toBeVisible();
  await expect(page.locator(".recharts-bar-rectangle").first()).toBeVisible();
  // Value labels appear once the bar entry animation ends.
  await expect(page.locator(".recharts-label-list text").first()).toBeVisible();
  await snap(page, "02-dashboard");

  // Operators cannot see the audit log in navigation.
  await expect(page.getByRole("link", { name: "Audit log" })).toHaveCount(0);

  await page.getByRole("link", { name: "Inventory" }).click();
  await expect(page.getByRole("cell", { name: /Cordless drill/ })).toBeVisible();
  await snap(page, "03-inventory");

  await page.getByRole("button", { name: "New product" }).click();
  await page.getByLabel("SKU").fill("bad sku!");
  await page.getByRole("button", { name: "Add product" }).click();
  await expect(page.getByText("Letters, digits, dot, dash and underscore only")).toBeVisible();
  await snap(page, "04-new-product-validation");
  await page.keyboard.press("Escape");

  await page.getByRole("link", { name: "Assistant" }).click();
  await page.getByRole("button", { name: "What is low on stock?" }).click();
  await expect(page.getByText(/need reordering/)).toBeVisible();
  await page.getByLabel("Message").fill("Add 12 units of NW-1008");
  await page.getByLabel("Send").click();
  await expect(page.getByText("Proposal awaiting approval").last()).toBeVisible();
  await snap(page, "05-assistant");
});

test("owner: approve the proposal, then see it in the audit log", async ({ page }) => {
  await signInAs(page, "Asha Owner");
  await page.getByRole("link", { name: "Approvals" }).click();
  const card = page.locator("[data-slot=card]").filter({ hasText: "NW-1008" }).first();
  await expect(card).toBeVisible();
  await snap(page, "06-approvals");
  await card.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Approved and applied")).toBeVisible();

  await page.getByRole("link", { name: "Audit log" }).click();
  await expect(page.getByText("proposal.approved").first()).toBeVisible();
  await snap(page, "07-audit");
});

test("operator: CSV import", async ({ page }) => {
  await signInAs(page, "Mei Operator");
  await page.getByRole("link", { name: "Imports" }).click();
  const csv = "sku,name,category,unit,unit_cost,reorder_point,quantity\nE2E-1,E2E torch,Tools,each,9.50,2,7\nBAD SKU,x,Tools,each,1,1,1\n";
  await page.locator("input[type=file]").setInputFiles({
    name: "e2e-stock.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(csv),
  });
  // The newest job (first row) must finish, then its skipped row is listed.
  const newest = page.getByRole("row").nth(1);
  await expect(newest).toContainText("e2e-stock.csv");
  await expect(newest).toContainText("completed", { ignoreCase: true, timeout: 15_000 });
  await expect(page.getByText("sku has invalid characters")).toBeVisible();
  await snap(page, "08-imports");
});
