import { expect, test } from "@playwright/test";

const day = (offset: number) => {
  const d = new Date();
  d.setDate(d.getDate() - offset);
  return d.toLocaleDateString("en-CA");
};

test("digital twin: confirmed imports draw the 3D map, flag problem areas and replay history", async ({ page }) => {
  await page.goto("/twin");
  await expect(page.getByRole("heading", { name: "Xatirchi raqamli egizagi" })).toBeVisible();
  await expect(page.getByTestId("twin-empty")).toBeVisible();
  await expect(page.getByTestId("twin-3d").or(page.getByTestId("twin-flat"))).toBeVisible();

  const panel = page.getByTestId("twin-import");
  await expect(panel).toBeVisible(); // an empty twin opens the import for the administrator
  const save = panel.getByRole("button", { name: "Saqlash" });

  // First report, a month ago.
  await panel.getByLabel("Hisobot sanasi").fill(day(30));
  await panel.getByRole("textbox", { name: /Manba/ }).fill("Tuman statistika bo‘limi");
  await panel.getByLabel("Har qatorda: Mahalla;Qiymat").fill("Mustaqillik;3\nNavbahor;2\nGuliston;2,5\nUyshun;4\nSaroy;1\nAtlantida;9");
  await expect(panel).toContainText("5 ta qator tanildi");
  await expect(panel).toContainText("Tanilmagan qatorlar: 6");
  await expect(save).toBeDisabled(); // not confirmed yet
  await panel.getByLabel(/Manba va sanani tekshirdim/).check();
  await save.click();
  await expect(page.getByTestId("twin-notice")).toHaveText("5 ta qator saqlandi.");

  // Second report, yesterday: Mustaqillik jumps.
  await panel.getByLabel("Hisobot sanasi").fill(day(1));
  await panel.getByLabel("Har qatorda: Mahalla;Qiymat").fill("Mustaqillik;9\nNavbahor;2\nGuliston;2,5\nUyshun;4,2\nSaroy;1");
  await panel.getByLabel(/Manba va sanani tekshirdim/).check();
  await save.click();
  await expect(page.getByTestId("twin-empty")).toHaveCount(0);

  // An object reported as broken.
  await panel.getByRole("tab", { name: "Obyektlar" }).click();
  await panel.getByLabel(/Mahalla;Turi;Nomi;Holat;Izoh/).fill("Guliston;gaz;Gaz tarmog‘i;muammo;Bosim past");
  await panel.getByLabel(/Manba va sanani tekshirdim/).check();
  await save.click();
  await expect(page.getByTestId("twin-notice")).toHaveText("1 ta qator saqlandi.");

  const kpis = page.getByTestId("twin-kpis");
  await expect(kpis).toContainText("Mustaqillik · 9%");
  const problems = page.getByTestId("twin-problem");
  await expect(problems.first()).toContainText("Mustaqillik");
  await expect(problems.first()).toContainText("Ishsizlik 3% → 9%");
  await expect(page.getByText("Gaz: Gaz tarmog‘i — muammo (Bosim past)").first()).toBeVisible();

  await problems.first().click();
  const area = page.getByTestId("twin-area");
  await expect(area.getByRole("heading", { name: "Mustaqillik" })).toBeVisible();
  await expect(page.getByTestId("twin-ask")).toHaveAttribute("href", /ask=Mustaqillik/);

  // History: back to the first report, then play forward to the latest.
  const slider = page.getByRole("slider", { name: "Vaqt shkalasi" });
  await slider.fill("0");
  const [y, mo, d] = day(30).split("-");
  await expect(page.getByTestId("twin-day")).toHaveText(`${d}.${mo}.${y}`);
  await page.getByTestId("twin-play").click();
  const [y2, mo2, d2] = day(1).split("-");
  await expect(page.getByTestId("twin-day")).toHaveText(`${d2}.${mo2}.${y2}`, { timeout: 5_000 });
});
