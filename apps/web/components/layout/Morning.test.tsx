import type { MorningBrief } from "@ezo/shared";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { BriefCard } from "./Morning";

const brief: MorningBrief = {
  day: "2026-12-15",
  generated_at: "2026-12-15T08:10+05:00",
  greeting: "Assalomu alaykum, Umidjon.",
  items: [
    { kind: "tasks_yesterday", count: 2, text: "Kecha muddati tugagan topshiriqlardan ikkita bajarilmagan.", link: "/chancery", details: ["T-1 · Maktab tomi"] },
    { kind: "employment", count: 2, text: "Ikkita mahallada bandlik ko‘rsatkichi pasaygan (ishsizlik oshgan).", link: "/district?project=p1", details: ["Farovon: 3% → 4%"] },
  ],
  offer: { question: "Ko‘rsatishimni xohlaysizmi?", link: "/decisions?open=d1", decision_id: "d1", drafts: 4 },
  speech: "Assalomu alaykum, Umidjon. …",
};

describe("BriefCard", () => {
  it("shows each fact with its details, links and the drafts offer", () => {
    const html = renderToStaticMarkup(<BriefCard brief={brief} close={() => undefined} speaking={false} setSpeaking={() => undefined} language="uz" />);
    expect(html).toContain("Assalomu alaykum, Umidjon.");
    expect(html).toContain("ikkita bajarilmagan");
    expect(html).toContain("Farovon: 3% → 4%");
    expect(html).toContain('href="/district?project=p1"');
    expect(html).toContain('href="/decisions?open=d1"');
    expect(html).toContain("Ko‘rsatishimni xohlaysizmi?");
  });

  it("says plainly when nothing is urgent", () => {
    const quiet = { ...brief, items: [], offer: null, speech: "Assalomu alaykum, Umidjon. Bugun shoshilinch masala yo‘q." };
    const html = renderToStaticMarkup(<BriefCard brief={quiet} close={() => undefined} speaking={false} setSpeaking={() => undefined} language="uz" />);
    expect(html).toContain("Bugun shoshilinch masala yo‘q.");
    expect(html).not.toContain("morning-offer");
  });
});
