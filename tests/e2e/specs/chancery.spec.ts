import { expect, test } from "@playwright/test";

test("devonxona: register an appeal, answer it, add a task and finish it", async ({ page }) => {
  await page.goto("/chancery");
  await expect(page.getByRole("heading", { name: "Devonxona" })).toBeVisible();

  await page.getByTestId("appeal-new").click();
  await page.getByTestId("appeal-applicant").fill("Karimov Aziz");
  await page.getByTestId("appeal-summary").fill("Ko‘chadagi chiroqlar yonmayapti.");
  await page.getByTestId("appeal-add").click();
  const appeal = page.getByTestId("appeal-row").filter({ hasText: "Karimov Aziz" });
  await expect(appeal).toContainText(/M-\d{4}-0001/);
  await expect(appeal.getByTestId("chancery-state")).toHaveText("Yangi");
  await appeal.getByTestId("appeal-answered").click();
  await expect(appeal.getByTestId("chancery-state")).toHaveText("Javob berilgan");

  await page.getByTestId("chancery-tab-tasks").click();
  await page.getByTestId("task-title").fill("Chiroqlarni tiklash");
  await page.getByTestId("task-add").click();
  const task = page.getByTestId("task-row").filter({ hasText: "Chiroqlarni tiklash" });
  await expect(task).toContainText(/T-\d{4}-0001/);
  await task.getByTestId("task-done").click();
  await expect(task.getByTestId("chancery-state")).toHaveText("Bajarilgan");
});

test("devonxona: a pasted meeting transcript splits by speaker, gets names and becomes minutes", async ({ page }) => {
  await page.goto("/chancery");
  await page.getByTestId("chancery-tab-meetings").click();
  const panel = page.getByTestId("meeting-speakers");
  await expect(panel).toBeVisible();
  await panel.getByRole("tab", { name: "Matnni joylashtirish" }).click();
  await panel
    .getByTestId("meeting-text")
    .fill(
      [
        "SPEAKER_00: Gaz quvuri bo‘yicha ahvol qanday?",
        "SPEAKER_01: Juma kunigacha Farovon mahallasida quvur tortiladi, ishchilar yetarli.",
        "SPEAKER_00: Yaxshi. Har kuni hisobot bering.",
      ].join("\n"),
    );
  await panel.getByTestId("meeting-analyse").click();

  const cards = panel.getByTestId("speaker-card");
  await expect(cards).toHaveCount(2);
  await expect(panel.getByTestId("speaker-timeline").locator("span")).toHaveCount(3);
  // The most talkative speaker comes first.
  await expect(cards.nth(0)).toContainText("% · 10 so‘z");
  await panel.getByRole("textbox", { name: "Spiker 1 uchun ism" }).fill("Hokim");
  await panel.getByRole("textbox", { name: "Spiker 2 uchun ism" }).fill("Gaz bo‘limi");
  await expect(panel.getByTestId("speaker-transcript")).toContainText("Hokim");
  await expect(panel.getByTestId("speaker-transcript")).toContainText("Gaz bo‘limi");

  await panel.getByTestId("meeting-save").click();
  await expect(panel.getByRole("status")).toContainText("Bayonnoma saqlandi");
  await expect(page.getByText(/^Bayonnoma · \d{2}\.\d{2}\.\d{4}$/).first()).toBeVisible();

  // Clean up: the minutes were saved as an artifact, and later specs expect none.
  page.on("dialog", (dialog) => void dialog.accept());
  await page.goto("/artifacts");
  const minutes = page.getByTestId("artifact-row");
  await expect(minutes).toHaveCount(1);
  await minutes.getByRole("button", { expanded: false }).click();
  await minutes.getByTestId("artifact-delete").click();
  await expect(page.getByTestId("artifact-row")).toHaveCount(0);
});
