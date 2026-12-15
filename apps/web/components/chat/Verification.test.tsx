import type { AnswerVerification } from "@ezo/shared";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "@/lib/i18n/context";
import { Verification } from "./Verification";

const render = (data: AnswerVerification) =>
  renderToStaticMarkup(
    <I18nProvider>
      <Verification data={data} />
    </I18nProvider>,
  );

describe("Verification", () => {
  it("renders nothing when nothing was checked", () => {
    expect(render({})).toBe("");
  });

  it("shows the parts each specialist answered, and one that failed", () => {
    const html = render({
      parts: [
        { question: "Ishsizlik darajasi", agent: "research", ok: true, seconds: 4.2, sources: 3 },
        { question: "Muddati o'tgan murojaatlar", agent: "chancery", ok: false, seconds: 55, sources: 0, error: "timeout" },
      ],
    });
    expect(html).toContain("2 qism parallel");
    expect(html).toContain("Tadqiqot");
    expect(html).toContain("4.2s · 3 manba");
    expect(html).toContain("Devonxona");
    expect(html).toContain("bajarilmadi");
  });

  it("flags figures the sources do not hold, and sources that disagree", () => {
    const html = render({
      facts: { checked: 3, supported: 2, unsupported: ["12,4%"] },
      conflicts: [
        {
          question: "ishsizlik darajasi",
          readings: [
            { n: 1, site: "stat.uz", figure: "5,8%" },
            { n: 2, site: "kun.uz", figure: "7,1%" },
          ],
        },
      ],
    });
    expect(html).toContain("2/3");
    expect(html).toContain("12,4%");
    expect(html).toContain("Manbalar bir-biriga zid");
    expect(html).toContain("[1] stat.uz — 5,8%");
    expect(html).toContain("[2] kun.uz — 7,1%");
  });

  it("is quietly green when every figure is found", () => {
    const html = render({ facts: { checked: 2, supported: 2, unsupported: [] } });
    expect(html).toContain("2/2");
    expect(html).toContain("text-accent");
    expect(html).not.toContain("Manbada aynan");
  });
});

describe("Verification — legal", () => {
  it("shows the act's passport, the district clauses, the drafts link and uncited statements", () => {
    const html = render({
      legal: {
        acts: [
          {
            id: "a1",
            n: 1,
            title: "Bandlik farmoni",
            number: "PF-77",
            type: "presidential_decree",
            adopted_on: "2026-02-02",
            status: "repealed",
            status_source: "source_text",
            check: "fresh",
            checked_at: "2026-12-15T07:43:52Z",
            retrieved_at: "2026-12-15T07:43:52Z",
            editions: 2,
            comparison: { before: 1, after: 2, total: 1, rows: [{ old: "10 kun", new: "15 kun" }] },
            url: "https://lex.uz/docs/9100",
            repeal_notice: "Hujjat PF-120 bilan kuchini yo'qotgan.",
          },
        ],
        clauses: [
          {
            n: 2,
            label: "3-band",
            excerpt: "Xatirchi tumanida markaz tashkil etilsin.",
            reasons: ["hududingiz nomi: xatirchi"],
            responsible: "Bandlik vazirligi",
            deadline: "",
          },
        ],
        clauses_total: 4,
        drafts: { decision_id: "d1", count: 1 },
        coverage: { claims: 3, cited: 2, uncited: ["Jarima belgilanadi."] },
      },
    });
    expect(html).toContain("Kuchini yo‘qotgan");
    expect(html).toContain("2 tahrir saqlangan");
    expect(html).toContain("<del>10 kun</del>");
    expect(html).toContain("15 kun</ins>");
    expect(html).toContain("PF-120");
    expect(html).toContain("Tumanga tegishli bandlar: 1 / 4");
    expect(html).toContain("Bandlik vazirligi");
    expect(html).toContain("Muddat: ko‘rsatilmagan");
    expect(html).toContain('href="/decisions?open=d1"');
    expect(html).toContain("Huquqiy xulosalar manbasi bilan: 2/3");
    expect(html).toContain("«Jarima belgilanadi.»");
    expect(html).toContain('href="https://lex.uz/docs/9100"');
  });
});
