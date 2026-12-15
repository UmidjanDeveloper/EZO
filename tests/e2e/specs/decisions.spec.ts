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

  // The test server has no AI provider: the text is kept and Hamroh says why it was not read.
  const row = page.getByTestId("decision-row").filter({ hasText: "Prezident videoselektori" });
  await expect(row).toBeVisible();
  await expect(row).toContainText("Qo‘lda qo‘shilgan");
  await expect(page.getByText(/AI provider/)).toBeVisible();
  await expect(row.getByTestId("decision-analyse")).toBeVisible();
});

test("morning agenda stays separate from the decision save status", async ({ page }) => {
  await page.clock.setFixedTime(new Date("2026-12-14T03:00:00Z"));
  await page.route("**/api/chancery/morning*", route => route.fulfill({
    json: {
      day: "2026-12-14", generated_at: "2026-12-14T08:00+05:00", greeting: "Assalomu alaykum.",
      items: [{
        kind: "meetings", count: 1, text: "Bugun bitta yig‘ilishingiz bor.", link: "/chancery",
        details: ["09:00 · Ertalabki yig‘ilish · A"],
      }],
      offer: null, speech: "Assalomu alaykum. Bugun bitta yig‘ilishingiz bor.",
    },
    headers: { "access-control-allow-origin": "http://localhost:3100" },
  }));
  await page.goto("/decisions");
  const report = page.getByRole("complementary", { name: "Kunlik brifing" });
  await expect(report).toContainText("Bugun bitta yig‘ilishingiz bor.");
  await page.getByRole("button", { name: "Kuzatuv sozlamalari" }).click();
  await page.getByTestId("decisions-region").fill("Navoiy viloyati, Xatirchi tumani");
  await page.getByTestId("decisions-save").click();
  await expect(page.getByRole("status")).toHaveText("Saqlandi");
  await report.getByRole("button", { name: "Yopish" }).click();
  await expect(report).toHaveCount(0);
});
