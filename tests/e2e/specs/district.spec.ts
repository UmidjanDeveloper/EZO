import { expect, test } from "@playwright/test";

const today = new Date();
const iso = (d: Date) => d.toISOString().slice(0, 10);
const start = new Date(today.getTime() - 10 * 86_400_000);
const deadline = new Date(today.getTime() + 10 * 86_400_000);

const TABLE = [
  "F.I.Sh;Telefon;Mahalla;Reja;Bajarildi",
  "Aliyev Botir;;Navbahor;100;5",
  "Karimova Dilnoza;;Guliston;100;70",
].join("\n");

test("district center: add a project, import a table, see who is behind, draft a warning", async ({ page }) => {
  page.on("dialog", (dialog) => void dialog.accept());
  await page.goto("/district");
  await expect(page.getByRole("heading", { name: "Tuman markazi" })).toBeVisible();
  const channels = page.getByTestId("district-channels");
  await expect(channels).toContainText("SMS ulanmagan");

  await page.getByTestId("district-new").click();
  await page.getByTestId("district-name").fill("Xatlov E2E");
  await page.getByLabel("O‘lchov birligi").fill("xonadon");
  await page.getByLabel("Boshlanish").fill(iso(start));
  await page.getByLabel("Muddat").fill(iso(deadline));
  await page.getByTestId("district-create").click();

  const detail = page.getByTestId("district-detail");
  await expect(detail).toContainText("Xatlov E2E");
  await detail.getByTestId("district-import").setInputFiles({
    name: "xatlov.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(TABLE, "utf-8"),
  });
  await expect(detail.getByTestId("district-message")).toContainText("2 qator o‘qildi");
  await expect(detail.getByTestId("district-summary")).toContainText("75 / 200 xonadon (37.5%)");

  const aliyev = detail.getByTestId("district-person").filter({ hasText: "Aliyev Botir" });
  await expect(aliyev).toContainText("Orqada");
  await expect(detail.getByTestId("district-person").filter({ hasText: "Karimova" })).not.toContainText("Orqada");
  await expect(page.getByTestId("district-project").filter({ hasText: "Xatlov E2E" })).toContainText("Orqada: 1");

  // A warning is a draft with its exact text; with no phone or Telegram it cannot be sent.
  await aliyev.getByTestId("district-warn").click();
  const card = detail.getByTestId("district-notice");
  await expect(card.getByTestId("notice-status")).toHaveText("Qoralama — hali yuborilmagan");
  await expect(card.getByTestId("notice-text")).toHaveValue(/rejangiz 100 xonadon, bajarilgani 5 \(5%\)/);
  await expect(card).toContainText("Aloqa yo‘q");
  await expect(card.getByTestId("notice-send")).toBeDisabled();
});

test("district center: connect a platform's statistics and add the person to write to", async ({ page }) => {
  await page.goto("/district");
  await page.getByTestId("district-new").click();
  await page.getByTestId("district-name").fill("Bandlik E2E");
  await page.getByTestId("district-create").click();
  const detail = page.getByTestId("district-detail");
  await expect(detail).toContainText("Bandlik E2E");

  // Source: a connected platform in the Optimus statistics format (here a fixture file, no key).
  const source = detail.getByTestId("district-source");
  await source.locator("summary").click();
  await source.getByLabel("Ma’lumot manbai").selectOption("api");
  await source.getByTestId("district-format").selectOption("platform");
  await source.getByLabel("API manzili (https://…)").fill("http://localhost:8200/ezo/stats.json");
  await source.getByLabel("Token o‘zgaruvchisi (.env da)").fill("");
  await source.getByRole("button", { name: "Manbani saqlash" }).click();
  await expect(detail.getByTestId("district-message")).toContainText("✓");
  await expect(detail.getByTestId("district-platform")).toHaveCount(0);
  await expect(detail).toContainText("hali o‘qilmagan");

  await detail.getByRole("button", { name: "API’dan yangilash" }).click();
  await expect(detail.getByTestId("district-message")).toContainText("Platformadan o‘qildi: 2 ta ko‘rsatkich.");
  const indicators = detail.getByTestId("district-indicator");
  await expect(indicators).toHaveCount(2);
  await expect(indicators.filter({ hasText: "Xatlov qamrovi" })).toContainText("7,5%");
  await expect(detail.getByTestId("district-summary")).toHaveCount(0);

  // The person Optimus will write to is added by hand (the platform has no names).
  const contacts = detail.getByTestId("district-contacts");
  await contacts.locator("summary").click();
  const form = contacts.getByTestId("district-add-person");
  await form.getByLabel("F.I.Sh. (familiya, ism)").fill("Qodirov Madamin");
  await form.getByLabel("Telefon").fill("+998 91 555 66 77");
  await form.getByRole("button", { name: "Qo‘shish" }).click();
  await expect(form).toContainText("Qodirov Madamin qo‘shildi.");
  await expect(contacts).toContainText("Qodirov Madamin");
});
