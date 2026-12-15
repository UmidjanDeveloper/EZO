import type { DoctorOverview } from "@ezo/shared";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { dictionaries, format } from "@/lib/i18n/messages";
import { Agents, Changes, Errors, healthIndex, Hero, SelfTest, seconds, suggestionFor } from "./DoctorPage";

const t = dictionaries.uz.doctor;
const noop = () => undefined;
const when = (iso: string) => iso.slice(0, 10);

const turns = { turns: 40, failed: 2, failure_rate: 0.05, p50_ms: 2400, p95_ms: 9100 };

const overview: DoctorOverview = {
  days: 7,
  turns,
  errors: [
    {
      kind: "rate_limit",
      source: "provider:openai",
      signature: "openai: rate_limit: quota exceeded <n>",
      count: 6,
      recovered: 6,
      first_seen: "2026-12-14T08:00:00Z",
      last_seen: "2026-12-15T09:00:00Z",
      sample_runs: ["a", "b"],
      cause: "x",
      fix: "y",
      remedy: "prefer_provider",
    },
    {
      kind: "bad_request",
      source: "provider:gemini",
      signature: "gemini: bad_request",
      count: 1,
      recovered: 0,
      first_seen: null,
      last_seen: null,
      sample_runs: [],
      cause: "x",
      fix: "y",
      remedy: null,
    },
  ],
  agents: [
    { agent: "general", runs: 30, failed: 0, success_rate: 1, fallback_rate: 0.1, p50_ms: 2000, p95_ms: 6000, avg_tokens: 900, score: 99, status: "ok", reasons: [], judged: true },
    { agent: "legal_research", runs: 10, failed: 2, success_rate: 0.8, fallback_rate: 0, p50_ms: 9000, p95_ms: 26000, avg_tokens: 3000, score: 62, status: "failing", reasons: ["20% xato"], judged: true },
  ],
  knowledge: {
    documents: 10, indexed: 9, partial: 1, failed: 0, pending: 0, readable_share: 0.9, sources: 3,
    stale_sources: [], stale_count: 0, failed_sources: [], stale_days: 30,
  },
  suggestions: [
    { kind: "prefer_provider", target: "gemini", reason: "openai: limit (6 marta)", evidence: { group: "openai: rate_limit: quota exceeded <n>", count: 6 } },
  ],
  changes: [
    {
      id: "c1", kind: "pause_provider", target: "openai", reason: "kalit rad etildi", evidence: null, status: "applied",
      origin: "doctor", baseline: turns, gate: { passed: true }, outcome: { verdict: "holding", after: { ...turns, failure_rate: 0.01 } },
      created_at: "2026-12-14T10:00:00Z", applied_at: "2026-12-14T10:01:00Z", ended_at: null,
    },
    {
      id: "c2", kind: "prefer_provider", target: "gemini", reason: "limit", evidence: null, status: "proposed",
      origin: "admin", baseline: null, gate: null, outcome: null,
      created_at: "2026-12-15T10:00:00Z", applied_at: null, ended_at: null,
    },
  ],
  watched: [],
  self_test: {
    id: "e1", trigger: "manual", passed: true, version: null, duration_ms: 84, created_at: "2026-12-15T10:00:00Z",
    suites: [
      { key: "agent_selection", total: 43, correct: 43, accuracy: 1, threshold: 0.98, required: true, skipped: false, passed: true, failures: [] },
      { key: "dialect", total: 12, correct: 11, accuracy: 0.9167, threshold: 0.95, required: true, skipped: false, passed: false, failures: [{ text: "boraman", expected: "a", got: "b" }] },
    ],
  },
  routing: { providers: ["gemini", "openai"], paused: ["openai"], preferred: "gemini" },
};

describe("Hamroh doctor", () => {
  it("weighs answered turns, the self-test, readable documents and healthy agents into one index", () => {
    // 0.5·0.95 + 0.2·1 + 0.15·0.9 + 0.15·0.5 = 0.885
    expect(healthIndex(overview)).toEqual({ score: 89, level: "watch" });
    expect(healthIndex({ ...overview, self_test: { ...overview.self_test!, passed: false } }).level).toBe("bad");
    expect(healthIndex({ ...overview, turns: { ...turns, turns: 0 }, self_test: null }).score).toBeNull();
  });

  it("formats seconds and finds the suggestion that treats an error group", () => {
    expect(seconds(2400)).toBe("2.4");
    expect(seconds(26000)).toBe("26");
    expect(suggestionFor(overview.errors[0]!, overview.suggestions)?.target).toBe("gemini");
    expect(suggestionFor(overview.errors[1]!, overview.suggestions)).toBeUndefined();
  });

  it("shows the health ring, the vitals and the level", () => {
    const html = renderToStaticMarkup(<Hero overview={overview} t={t} f={format} />);
    expect(html).toContain(">89<");
    expect(html).toContain(t.health.watch);
    expect(html).toContain("5%");
    expect(html).toContain("2.4 s");
  });

  it("explains each error with a cause and a fix, offers the treatment or says it is a code change", () => {
    const html = renderToStaticMarkup(<Errors overview={overview} t={t} f={format} when={when} busy={null} propose={noop} />);
    expect(html).toContain(t.kinds.rate_limit!.cause);
    expect(html).toContain(format(t.errors.recovered, { n: 6 }));
    expect(html).toContain(t.errors.propose);
    expect(html).toContain(t.errors.codeFix);
  });

  it("ranks the weakest agent first", () => {
    const html = renderToStaticMarkup(<Agents agents={overview.agents} t={t} f={format} />);
    expect(html.indexOf("legal_research")).toBeLessThan(html.indexOf("general"));
    expect(html).toContain(t.agents.status.failing);
    expect(html).toContain("20% xato");
  });

  it("shows every suite against its threshold with failing examples", () => {
    const html = renderToStaticMarkup(<SelfTest run={overview.self_test} t={t} f={format} when={when} busy={false} start={noop} />);
    expect(html).toContain(t.selfTest.suites.agent_selection);
    expect(html).toContain("43/43");
    expect(html).toContain("11/12");
    expect(html).toContain("«boraman»");
  });

  it("lets a proposal be applied or rejected and a live change be rolled back, with before and after", () => {
    const html = renderToStaticMarkup(
      <Changes overview={overview} t={t} f={format} when={when} busy={null} propose={noop} apply={noop} rollback={noop} reject={noop} />,
    );
    expect(html).toContain(format(t.changes.kind.pause_provider!, { target: "openai" }));
    expect(html).toContain(t.changes.apply);
    expect(html).toContain(t.changes.reject);
    expect(html).toContain(t.changes.rollback);
    expect(html).toContain(t.changes.verdict.holding);
    expect(html).toContain(format(t.changes.after, { rate: 1, p95: "9.1" }));
    expect(html).toContain(format(t.changes.paused, { names: "openai" }));
  });
});
