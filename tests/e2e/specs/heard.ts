import type { Page } from "@playwright/test";

/**
 * Every line the voice stage showed as "heard", in order.
 *
 * In turn-by-turn voice the heard line lives only until Hamroh answers and listens again
 * (listening clears it), so on a slow machine a polling assertion can miss it. The page
 * records each value instead, and the test checks the record.
 */
export async function recordHeard(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>;
    const lines: string[] = [];
    w.__ezoHeardLines = lines;
    const read = () => {
      const text = document.querySelector('[data-testid="voice-heard"]')?.textContent?.trim();
      if (text && lines[lines.length - 1] !== text) lines.push(text);
    };
    new MutationObserver(read).observe(document, { subtree: true, childList: true, characterData: true });
  });
}

export const heardLines = (page: Page) =>
  page.evaluate(() => ((window as unknown as { __ezoHeardLines?: string[] }).__ezoHeardLines ?? []).join("\n"));
