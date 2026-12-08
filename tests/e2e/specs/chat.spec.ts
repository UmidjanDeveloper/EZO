import { expect, test } from "@playwright/test";

test("home shows only Optimus's humanoid face and conversation history", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("main").getByTestId("ezo-humanoid")).toBeVisible();
  await expect(page.getByText("Salom! Men Optimus.")).toBeVisible();
  await expect(page.getByTestId("new-chat")).toBeVisible();
  // No agent or module menus.
  for (const hidden of ["Taqdimot agenti", "Studiya", "Tadqiqot", "Vazifalar"]) {
    await expect(page.getByText(hidden)).toHaveCount(0);
  }
});

test("a deleted conversation's address opens a new chat instead of an error", async ({ page }) => {
  await page.goto("/chat/00000000-0000-4000-8000-000000000000");
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByText("Salom! Men Optimus.")).toBeVisible();
  await expect(page.getByText("Conversation not found.")).toHaveCount(0);
  await expect(page.getByTestId("composer-input")).toBeVisible();
});

test("chat: send a message, stream a reply, persist the conversation", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("offline-banner")).toBeVisible();

  await page.getByTestId("composer-input").fill("Salom, bugun nima qilamiz?");
  await page.keyboard.press("Enter");

  await expect(page.getByTestId("message-user")).toHaveText("Salom, bugun nima qilamiz?");
  await expect(page.getByTestId("message-assistant")).toContainText("oflayn rejimda");
  await expect(page).toHaveURL(/\/chat\/[0-9a-f-]{36}$/);
  await expect(page.getByTestId("chat-title")).toHaveText("Salom, bugun nima qilamiz?");
  await expect(page.getByTestId("conversation-list")).toContainText("Salom, bugun nima qilamiz?");

  // Reload: the conversation is loaded from the database.
  await page.reload();
  await expect(page.getByTestId("message-user")).toHaveText("Salom, bugun nima qilamiz?");
  await expect(page.getByTestId("message-assistant")).toContainText("oflayn rejimda");

  // Continue the same conversation.
  await page.getByTestId("composer-input").fill("Yana bir savol");
  await page.getByTestId("composer-send").click();
  await expect(page.getByTestId("message-user")).toHaveCount(2);
  await expect(page.getByTestId("message-assistant")).toHaveCount(2);

  // "New chat" starts fresh.
  await page.getByTestId("new-chat").click();
  await expect(page.getByTestId("message-user")).toHaveCount(0);
  await expect(page.getByText("Salom! Men Optimus.")).toBeVisible();
});

test("routing happens behind the scenes and is visible in the debug trace", async ({ page }) => {
  await page.goto("/settings");
  await page.getByLabel("Debug izlarini ko‘rsatish").check();
  await page.getByTestId("new-chat").click();

  await page.getByTestId("composer-input").fill("Ezo, 15 slide presentation tayyorla");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("message-assistant")).toContainText("oflayn");
  await expect(page.getByText("Taqdimot agenti")).toHaveCount(0); // no agent UI

  await page.getByTestId("show-trace").click();
  const trace = page.getByTestId("trace-panel");
  await expect(trace).toContainText("classify_intent");
  await expect(trace).toContainText("presentation");
});

test("leaving a chat while its reply streams: the reply stays in its own conversation", async ({ page }) => {
  // Hold the reply back so the user can leave before it arrives.
  let release: () => void = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/api/chat/stream", async (route) => {
    await held;
    await route.continue();
  });

  await page.goto("/");
  await page.getByTestId("composer-input").fill("Sekin javob bering");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("message-user")).toHaveText("Sekin javob bering");

  // "New chat" before the answer: a fresh, usable screen at "/".
  await page.getByTestId("new-chat").click();
  await expect(page.getByTestId("message-user")).toHaveCount(0);
  release();

  // The old reply finishes on the server (it shows up in the history) but neither
  // rewrites this address nor lands on this screen.
  await expect(page.getByTestId("conversation-list")).toContainText("Sekin javob bering");
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByTestId("message-assistant")).toHaveCount(0);

  // The new screen works as usual.
  await page.getByTestId("composer-input").fill("Yangi savol");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("message-user")).toHaveText("Yangi savol");
  await expect(page.getByTestId("message-assistant")).toContainText("oflayn");
  await expect(page).toHaveURL(/\/chat\/[0-9a-f-]{36}$/);
});
