import type { Dispatch } from "@ezo/shared";
import { describe, expect, it } from "vitest";
import { answerLabel, names } from "./DispatchCard";

type Row = Dispatch["recipients"][number];

function row(label: string, extra: Partial<Row> = {}): Row {
  return { label, status: "sent", response: null, reason: null, ...extra } as Row;
}

const t = {
  notDelivered: "not delivered",
  attending: "coming",
  declined: "not coming",
  accepted: "accepted",
  answered: "answered",
  waiting: "waiting",
} as Parameters<typeof answerLabel>[1];

describe("DispatchCard helpers", () => {
  it("lists a few names, then how many more (group messages)", () => {
    expect(names([row("A"), row("B")])).toBe("A, B");
    const many = Array.from({ length: 70 }, (_, i) => row(`P${i + 1}`));
    expect(names(many)).toBe("P1, P2, P3, P4, P5, P6 +64");
  });

  it("shows each answer as the server reported it, with the decline reason", () => {
    expect(answerLabel(row("A", { status: "failed" }), t)).toBe("not delivered");
    expect(answerLabel(row("A", { response: "declined", reason: "Kasalman" }), t)).toBe("not coming — Kasalman");
    expect(answerLabel(row("A"), t)).toBe("waiting");
    expect(answerLabel(row("A", { response: "answered", reason: "Ertaga tugataman" }), t)).toBe(
      "answered — Ertaga tugataman",
    );
  });
});
