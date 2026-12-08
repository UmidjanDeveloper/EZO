import { expect, test } from "@playwright/test";

test("yangi qarorlar: set the district, paste meeting minutes, see them kept without an AI key", async ({ page }) => {
  await page.goto("/decisions");
  await expect(page.getByRole("heading", { name: "Yangi qarorlar" })).toBeVisible();

  await page.getByRole("button", { name: "Kuzatuv sozlamalari" }).click();
  await page.getByTestId("decisions-region").fill("Navoiy viloyati, Xatirchi tumani");
  await page.getByTestId("decisions-save").click();
  await expect(page.getByRole("status")).toHaveText("Saqlandi");

  await page.getByTestId("decisions-paste-toggle").click();
  await page.getByTestId("decisions-paste-title").fill("Prezident videoselektori, 3-dekabr");
  await page
    .getByTestId("decisions-paste-text")
    .fill("Tuman hokimlari bir oy ichida yo‘llarni taʼmirlash rejasini tayyorlasin va hisobot bersin.");
  await page.getByTestId("decisions-paste-add").click();

  // The test server has no AI provider: the text is kept and Optimus says why it was not read.
  const row = page.getByTestId("decision-row").filter({ hasText: "Prezident videoselektori" });
  await expect(row).toBeVisible();
  await expect(row).toContainText("Qo‘lda qo‘shilgan");
  await expect(page.getByText(/AI provider/)).toBeVisible();
  await expect(row.getByTestId("decision-analyse")).toBeVisible();
});
