import { expect, test } from "@playwright/test";

test("governance: ordinary user receives 403 Forbidden with RBAC warning", async ({ page }) => {
  await page.route("**/api/admin/governance/status", (route) =>
    route.fulfill({
      status: 403,
      json: {
        error: {
          code: "forbidden",
          message: "Super Admin privileges required. Subscription status does not grant governance access.",
        },
      },
    })
  );

  await page.goto("/admin");
  await expect(page.getByText("Kirish taqiqlangan (403 Forbidden)")).toBeVisible();
  await expect(page.getByText(/Obuna maqomi \(pro, enterprise\) platforma boshqaruviga ruxsat bermaydi/)).toBeVisible();
});

test("governance: super admin accesses health, agent routing, proposals, and audit logs", async ({ page }) => {
  await page.route("**/api/admin/governance/status", (route) =>
    route.fulfill({
      json: {
        role: "super_admin",
        super_admin_verified: true,
        autonomous_code_modification: false,
        autonomous_pr_merge: false,
        autonomous_deployment: false,
        governance_mode: "human_governed",
        policies: {
          tenant_isolation: "enforced",
          memory_opt_in: "enforced",
          subscription_privilege_escalation: "blocked",
          k8_autonomous_modification: "disabled",
        },
      },
    })
  );

  await page.route("**/api/status", (route) =>
    route.fulfill({
      json: {
        deployment_profile: "full",
        disabled_capabilities: [],
        version: "0.2.0",
        environment: "development",
        database: "postgresql",
        offline_mode: false,
        providers: [{ name: "openai", display_name: "OpenAI", configured: true, capabilities: ["chat"] }],
        routing: {},
        agents: [
          {
            key: "student",
            names: { uz: "Optimus Student" },
            description: "Manba asosida o'rganish",
            available: true,
            maturity: "v1",
            phase: "stable",
          },
        ],
        debug_traces: true,
      },
    })
  );

  await page.route("**/api/health", (route) =>
    route.fulfill({
      json: {
        status: "ok",
        database: "ok",
      },
    })
  );

  await page.route("**/api/admin/governance/improvements", (route) =>
    route.fulfill({
      json: [
        {
          id: "prop-001",
          sha256: "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
          goal: "Upgrade Student durable parser to isolated worker pool v2",
          status: "proposal_only",
          sandbox_tested: false,
          execution_authorized: false,
        },
      ],
    })
  );

  await page.goto("/admin");
  await expect(page.getByText("Super Admin Autentifikatsiya Qilingan")).toBeVisible();
  await expect(page.getByText(/Ro[‘']yxatdan o[‘']tgan Agentlar katalogi/)).toBeVisible();
  await expect(page.getByText("Optimus Student")).toBeVisible();
  await expect(page.getByText("Upgrade Student durable parser to isolated worker pool v2")).toBeVisible();
});

test("governance: super admin creates an account and sees its token exactly once", async ({ page }) => {
  await page.route("**/api/admin/governance/status", (route) =>
    route.fulfill({
      json: {
        role: "super_admin",
        super_admin_verified: true,
        autonomous_code_modification: false,
        autonomous_pr_merge: false,
        autonomous_deployment: false,
        governance_mode: "human_governed",
        policies: {},
      },
    })
  );
  const accounts = [
    { id: "owner", email: "owner@example.com", display_name: "Egasi", role: "super_admin", tier: "free", status: "active" },
  ];
  const created: unknown[] = [];
  await page.route("**/api/admin/users", (route) => {
    if (route.request().method() === "POST") {
      const body = route.request().postDataJSON() as { email: string; display_name: string; tier: string };
      created.push(body);
      accounts.push({ id: "u1", email: body.email, display_name: body.display_name, role: "user", tier: body.tier, status: "active" });
      return route.fulfill({ status: 201, json: accounts[accounts.length - 1] });
    }
    return route.fulfill({ json: accounts });
  });
  await page.route("**/api/admin/users/u1/tokens", (route) =>
    route.request().method() === "POST"
      ? route.fulfill({
          status: 201,
          json: { token: "ezo_u_shown-once-secret", id: "t1", label: "Optimus", expires_at: "2027-01-22T00:00:00", last_used_at: null, revoked: false },
        })
      : route.fulfill({ json: [{ id: "t1", label: "Optimus", expires_at: "2027-01-22T00:00:00", last_used_at: null, revoked: false }] })
  );

  await page.goto("/admin");
  const panel = page.getByTestId("accounts-panel");
  await expect(panel.getByText("Egasi · cheklovsiz")).toBeVisible();
  await panel.getByLabel("Email").fill("dilnoza@example.com");
  await panel.getByLabel("Ism").fill("Dilnoza");
  await panel.getByLabel("Tarif").selectOption("pro");
  await panel.getByRole("button", { name: /Qo[‘']shish/ }).click();
  await expect(panel.getByText("dilnoza@example.com", { exact: false })).toBeVisible();
  expect(created).toEqual([{ email: "dilnoza@example.com", display_name: "Dilnoza", tier: "pro" }]);

  await panel.getByRole("button", { name: "Token berish" }).click();
  await expect(page.getByTestId("account-secret")).toContainText("ezo_u_shown-once-secret");
  await expect(panel.getByText(/muddati: 2027-01-22/)).toBeVisible();
  await page.getByRole("button", { name: "Yashirish" }).click();
  await expect(page.getByTestId("account-secret")).toHaveCount(0);
});

test("office: presentation maker and document workspace", async ({ page }) => {
  await page.goto("/presentations");
  await expect(page.getByRole("heading", { level: 1, name: /Taqdimotlar/ })).toBeVisible();
  await expect(page.getByLabel("Taqdimot mavzusi")).toBeVisible();
  // Offline (no AI provider): the plan is Optimus's fixed template and says so.
  await page.getByLabel("Taqdimot mavzusi").fill("Raqamli ta'lim");
  await page.getByLabel("Batafsil mazmun yoki maqsad").fill("Maktablarda raqamli ta'limni joriy etish");
  await page.getByRole("button", { name: "Reja tuzish" }).click();
  await expect(page.getByTestId("outline-source")).toHaveText("Andoza");
  await expect(page.getByTestId("outline-notice")).toContainText("tadqiq qilingan taqdimot emas");

  await page.goto("/office");
  await expect(page.getByRole("heading", { level: 1, name: /Hujjatlar va Ofis/ })).toBeVisible();
  await expect(page.getByText(/Makroslar va tashqi skriptlarsiz toza, xavfsiz ofis fayllari yaratiladi/)).toBeVisible();
});
