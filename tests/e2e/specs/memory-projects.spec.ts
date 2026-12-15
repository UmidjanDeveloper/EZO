import { expect, test } from "@playwright/test";

test("memory: Hamroh remembers explicit facts and the user can delete them", async ({ page }) => {
  // Consent-first: opt in to explicit memory consent in the Memory hub first
  await page.goto("/memory");
  const consentToggle = page.getByTestId("memory-consent-toggle");
  await expect(consentToggle).toBeVisible();
  await consentToggle.click();
  await expect(page.getByTestId("memory-consent-badge")).toBeVisible();

  await page.goto("/");
  await page.getByTestId("composer-input").fill("Eslab qol: men yashil choyni yaxshi ko‘raman.");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("message-assistant")).toContainText("oflayn");
  await expect(page.getByText("Eslab qoldim")).toBeVisible();

  await page.goto("/memory");
  const list = page.getByTestId("memory-list");
  await expect(list).toContainText("men yashil choyni yaxshi ko‘raman.");

  // Recall searches the user's own earlier chats, each hit linked back to its place.
  const recall = page.getByTestId("recall-search");
  await recall.getByRole("textbox").fill("yashil choy haqida nima degan edim?");
  await recall.getByRole("button", { name: "Qidirish" }).click();
  const hits = recall.getByTestId("recall-hits");
  await expect(hits).toContainText("Suhbat");
  await expect(hits).toContainText("yashil choy");
  await expect(hits.getByRole("link", { name: "Ochish" }).first()).toHaveAttribute("href", /^\/chat\//);

  // Add one manually, then delete both.
  await page.getByLabel("Qo‘shish").fill("Men qisqa javoblarni afzal ko‘raman");
  await page.getByTestId("memory-form").getByRole("button", { name: "Qo‘shish" }).click();
  await expect(list.locator("li")).toHaveCount(2);

  page.on("dialog", (dialog) => void dialog.accept());
  await page.getByRole("button", { name: "Hammasini o‘chirish" }).click();
  await expect(page.getByText("Hozircha xotira bo‘sh.")).toBeVisible();
});

test("projects: create a project and chat inside it", async ({ page }) => {
  await page.goto("/projects");
  await page.getByLabel("Nomi").fill("Hamroh veb-sayti");
  await page.getByLabel("Tavsif").fill("Landing page loyihasi");
  await page.getByRole("button", { name: "Loyiha yaratish" }).click();

  const card = page.getByTestId("project-list").getByRole("link", { name: /Hamroh veb-sayti/ });
  await expect(card).toBeVisible();
  await card.click();
  await expect(page.getByRole("heading", { name: "Hamroh veb-sayti" })).toBeVisible();

  await page.getByTestId("project-new-chat").click();
  await expect(page.getByText("Hamroh veb-sayti").first()).toBeVisible(); // project badge
  await page.getByTestId("composer-input").fill("Biz to‘q ko‘k rangni tanlashga qaror qildik.");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("message-assistant")).toContainText("oflayn");

  await page.goto("/projects");
  await page.getByTestId("project-list").getByRole("link", { name: /Hamroh veb-sayti/ }).click();
  await expect(page.getByText("Biz to‘q ko‘k rangni tanlashga qaror qildik.").first()).toBeVisible();
});
