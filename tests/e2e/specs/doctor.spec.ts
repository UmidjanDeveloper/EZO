import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

// The real API gives this page only to a super admin; the e2e user is not one, so the
// API is mocked here (the backend flow is covered by tests/integration/test_self_improvement.py).

const turns = { turns: 120, failed: 3, failure_rate: 0.025, p50_ms: 2100, p95_ms: 8400 };

const suites = [
  ["agent_selection", 43, 0.98],
  ["recurring_jobs", 8, 0.98],
  ["dialect", 12, 0.95],
  ["recall", 10, 0.95],
  ["web_routing", 146, 0.95],
].map(([key, total, threshold]) => ({
  key,
  total,
  correct: total,
  accuracy: 1,
  threshold,
  required: true,
  skipped: false,
  passed: true,
  failures: [],
}));

function overview(changes: object[], suggestions: object[]) {
  return {
    days: 7,
    turns,
    errors: [
      {
        kind: "rate_limit",
        source: "provider:openai",
        signature: "openai: rate_limit: quota exceeded",
        count: 5,
        recovered: 5,
        first_seen: "2026-12-14T08:00:00Z",
        last_seen: "2026-12-15T09:00:00Z",
        sample_runs: ["r1"],
        cause: "",
        fix: "",
        remedy: "prefer_provider",
      },
    ],
    agents: [
      { agent: "general", runs: 90, failed: 1, success_rate: 0.989, fallback_rate: 0.05, p50_ms: 2000, p95_ms: 7000, avg_tokens: 800, score: 97, status: "ok", reasons: [], judged: true },
      { agent: "legal_research", runs: 30, failed: 2, success_rate: 0.933, fallback_rate: 0.1, p50_ms: 9000, p95_ms: 24000, avg_tokens: 3000, score: 81, status: "slow", reasons: ["p95 24.0 s"], judged: true },
    ],
    knowledge: {
      documents: 12, indexed: 12, partial: 0, failed: 0, pending: 0, readable_share: 1, sources: 4,
      stale_sources: [], stale_count: 0, failed_sources: [], stale_days: 30,
    },
    suggestions,
    changes,
    watched: [],
    self_test: null,
    routing: { providers: ["gemini", "openai"], paused: [], preferred: changes.length ? "gemini" : "openai" },
  };
}

async function mockDoctor(page: Page) {
  const suggestion = {
    kind: "prefer_provider",
    target: "gemini",
    reason: "openai: limit tugagan (5 marta)",
    evidence: { group: "openai: rate_limit: quota exceeded", count: 5 },
  };
  const change = {
    id: "c1", kind: "prefer_provider", target: "gemini", reason: suggestion.reason, evidence: suggestion.evidence,
    status: "proposed", origin: "doctor", baseline: null, gate: null, outcome: null,
    created_at: "2026-12-15T10:00:00Z", applied_at: null, ended_at: null,
  };
  let state: { changes: object[]; suggestions: object[] } = { changes: [], suggestions: [suggestion] };
  let lastSelfTest: object | null = null;

  await page.route("**/api/admin/doctor**", async (route) => {
    const url = new URL(route.request().url());
    const method = route.request().method();
    if (method === "GET") return route.fulfill({ json: { ...overview(state.changes, state.suggestions), self_test: lastSelfTest } });
    if (url.pathname.endsWith("/self-test")) {
      lastSelfTest = { id: "e1", trigger: "manual", passed: true, suites, version: null, duration_ms: 91, created_at: "2026-12-15T10:05:00Z" };
      return route.fulfill({ json: lastSelfTest });
    }
    if (url.pathname.endsWith("/changes")) {
      state = { changes: [change], suggestions: [] };
      return route.fulfill({ status: 201, json: change });
    }
    if (url.pathname.endsWith("/apply")) {
      const applied = { ...change, status: "applied", baseline: turns, gate: { passed: true, suites }, applied_at: "2026-12-15T10:06:00Z", outcome: { verdict: "watching" } };
      state = { changes: [applied], suggestions: [] };
      return route.fulfill({ json: applied });
    }
    if (url.pathname.endsWith("/rollback")) {
      const ended = { ...change, status: "rolled_back", baseline: turns, ended_at: "2026-12-15T10:09:00Z", outcome: { ended: "admin" } };
      state = { changes: [ended], suggestions: [] };
      return route.fulfill({ json: ended });
    }
    return route.fallback();
  });
}

test("doctor: errors with causes, the self-test, then a suggested change approved and rolled back", async ({ page }) => {
  await mockDoctor(page);
  await page.goto("/doctor");
  await expect(page.getByRole("heading", { name: "Hamroh doktori" })).toBeVisible();

  const health = page.getByTestId("doctor-health");
  await expect(health).toContainText("2.5%");
  // Not tested yet and one slow agent: under watch until the self-test passes.
  await expect(page.getByTestId("doctor-level")).toHaveText("Kuzatuvda");

  const error = page.getByTestId("doctor-error");
  await expect(error).toContainText("Limit yoki kredit tugagan");

  const scan = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const serious = scan.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
  await expect(error).toContainText("5 tasi zaxira provayder bilan tiklangan");
  await expect(page.getByTestId("doctor-agent").first()).toContainText("legal_research");

  await page.getByTestId("doctor-run-self-test").click();
  await expect(page.getByTestId("doctor-self-test-result")).toHaveText("O‘tdi");
  await expect(page.getByTestId("doctor-notice")).toContainText("O‘z-o‘zini sinash: O‘tdi");
  await expect(page.getByTestId("doctor-level")).toHaveText("Sog‘lom");
  await expect(page.getByTestId("doctor-suite")).toHaveCount(5);
  await expect(page.getByTestId("doctor-suite").filter({ hasText: "Internet yo‘naltirish" })).toContainText("146/146");

  // Propose the treatment straight from the error card.
  await error.getByRole("button", { name: "Tuzatishni taklif qilish" }).click();
  await expect(page.getByTestId("doctor-notice")).toContainText("Taklif saqlandi");
  const row = page.getByTestId("doctor-change");
  await expect(row).toHaveAttribute("data-status", "proposed");
  await expect(row).toContainText("gemini provayderini birinchi qo‘yish");

  await row.getByTestId("doctor-apply").click();
  await expect(page.getByTestId("doctor-notice")).toContainText("O‘zgarish qo‘llandi");
  await expect(row).toHaveAttribute("data-status", "applied");
  await expect(row).toContainText("Kuzatilmoqda");
  await expect(page.getByTestId("doctor-routing")).toContainText("Birinchi: gemini");

  await row.getByTestId("doctor-rollback").click();
  await expect(page.getByTestId("doctor-notice")).toContainText("O‘zgarish qaytarildi");
  await expect(row).toHaveAttribute("data-status", "rolled_back");

  await page.getByRole("button", { name: "30 kun" }).click();
  await expect(page.getByRole("button", { name: "30 kun" })).toHaveAttribute("aria-pressed", "true");
});

test("doctor: a non-admin is told the page is for the super admin", async ({ page }) => {
  await page.route("**/api/admin/doctor**", (route) =>
    route.fulfill({ status: 403, json: { error: { code: "forbidden", message: "Super Admin privileges required." } } }),
  );
  await page.goto("/doctor");
  await expect(page.getByRole("alert").filter({ hasText: "Bu sahifa faqat super admin uchun." })).toBeVisible();
});
