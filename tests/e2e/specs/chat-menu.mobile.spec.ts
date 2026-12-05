import { expect, test, type Page } from "@playwright/test";

/** The history "⋯" menu works on a phone, where there is no hover. */

async function newChat(page: Page, text: string) {
  await page.goto("/");
  await page.getByTestId("composer-input").fill(text);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/chat\/[0-9a-f-]{36}$/);
  await expect(page.getByTestId("message-assistant")).toBeVisible();
}

function drawer(page: Page) {
  return page.getByTestId("history-drawer");
}

function row(page: Page, title: string) {
  return page.getByTestId("history-drawer").getByTestId("conversation-item").filter({ hasText: title });
}

test("mobile: pin, rename, archive and delete a conversation from its menu", async ({ page }) => {
  await newChat(page, "Menyu sinovi bir");
  await newChat(page, "Menyu sinovi ikki");
  await page.getByTestId("open-history").click();

  // The menu button is visible without hovering.
  const menu = row(page, "Menyu sinovi bir").getByTestId("conversation-menu");
  await expect(menu).toBeVisible();
  expect(await menu.evaluate((el) => getComputedStyle(el).opacity)).toBe("1");

  // Pin: the conversation moves to the "Mahkamlangan" section.
  await menu.click();
  await page.getByTestId("conversation-pin").click();
  await expect(drawer(page).getByTestId("conversations-pinned")).toContainText("Menyu sinovi bir");

  // Rename.
  await row(page, "Menyu sinovi bir").getByTestId("conversation-menu").click();
  await page.getByTestId("conversation-rename").click();
  await page.getByTestId("conversation-rename-input").fill("Bandlik xatlovi");
  await page.keyboard.press("Enter");
  await expect(drawer(page).getByTestId("conversations-pinned")).toContainText("Bandlik xatlovi");

  // Archive: it leaves the history and appears in the archive.
  await row(page, "Menyu sinovi ikki").getByTestId("conversation-menu").click();
  await page.getByTestId("conversation-archive").click();
  await expect(drawer(page).getByTestId("conversation-list")).not.toContainText("Menyu sinovi ikki");
  await drawer(page).getByTestId("archive-toggle").click();
  await expect(drawer(page).getByTestId("archived-list")).toContainText("Menyu sinovi ikki");

  // Delete (after confirming).
  page.once("dialog", (dialog) => void dialog.accept());
  await row(page, "Bandlik xatlovi").getByTestId("conversation-menu").click();
  await page.getByTestId("conversation-delete").click();
  await expect(row(page, "Bandlik xatlovi")).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
});
