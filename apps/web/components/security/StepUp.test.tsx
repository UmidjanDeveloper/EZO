import { ApiError } from "@ezo/shared";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { RecallHits } from "@/components/pages/RecallSearch";
import { MemoryHistoryLine } from "@/components/pages/MemoryList";
import { dictionaries } from "@/lib/i18n/messages";
import { needsStepUp, StepUpDialog } from "./StepUp";

const recall = dictionaries.uz.recall;

describe("step-up", () => {
  it("recognises only the API's step-up refusals", () => {
    expect(needsStepUp(new ApiError(403, "step_up_required", "x"))).toBe(true);
    expect(needsStepUp(new ApiError(403, "step_up_unavailable", "x"))).toBe(true);
    expect(needsStepUp(new ApiError(403, "forbidden", "x"))).toBe(false);
    expect(needsStepUp(new ApiError(401, "step_up_required", "x"))).toBe(false);
    expect(needsStepUp(new Error("step_up_required"))).toBe(false);
  });

  it("asks for a one-time code or the password as the account allows", () => {
    const totp = renderToStaticMarkup(<StepUpDialog method="totp" texts={recall.stepUp} why="10" submit={async () => undefined} cancel={() => undefined} />);
    expect(totp).toContain('role="dialog"');
    expect(totp).toContain('autoComplete="one-time-code"');
    expect(totp).toContain(recall.stepUp.otp);
    const password = renderToStaticMarkup(<StepUpDialog method="password" texts={recall.stepUp} why="10" submit={async () => undefined} cancel={() => undefined} />);
    expect(password).toContain('type="password"');
    expect(password).toContain(recall.stepUp.password);
  });
});

describe("memory versions and recall", () => {
  it("shows the replaced text with its reason", () => {
    const memory = {
      id: "m1", content: "Samarqandda yashayman", category: "personal", importance: 0.5, memory_type: "profile",
      sensitive: false, source: "auto", project_id: null, last_accessed: null, created_at: "", updated_at: "",
      history: [{ content: "Toshkentda yashayman", until: "2026-12-14T10:00:00Z", reason: "lives_in" }],
    } as const;
    const html = renderToStaticMarkup(
      <MemoryHistoryLine memory={memory as never} label={recall.versions.before} reason={recall.versions.reasons.lives_in} revertLabel={recall.versions.revert} onRevert={() => undefined} />,
    );
    expect(html).toContain("«Toshkentda yashayman»");
    expect(html).toContain("yashash joyi o‘zgardi");
    expect(html).toContain(recall.versions.revert);
  });

  it("lists recall hits with kind and link, and explains an empty or disabled search", () => {
    const hits = renderToStaticMarkup(
      <RecallHits language="uz" texts={recall.search} result={{ enabled: true, hits: [{ kind: "decision", id: "d1", title: "PQ-12", on: "2026-12-01", snippet: "Suv", score: 0.5, link: "/decisions" }] }} />,
    );
    expect(hits).toContain("Qaror");
    expect(hits).toContain('href="/decisions"');
    expect(renderToStaticMarkup(<RecallHits language="uz" texts={recall.search} result={{ enabled: true, hits: [] }} />)).toContain(recall.search.empty);
    expect(renderToStaticMarkup(<RecallHits language="uz" texts={recall.search} result={{ enabled: false, hits: [] }} />)).toContain(recall.search.off);
  });
});
