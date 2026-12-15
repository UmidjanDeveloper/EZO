import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { dictionaries } from "@/lib/i18n/messages";
import { MemoryNotes } from "./MemoryNotes";

const texts = dictionaries.uz.recall;

describe("MemoryNotes", () => {
  it("shows a replaced memory and links each recalled record to its place", () => {
    const html = renderToStaticMarkup(
      <MemoryNotes
        language="uz"
        texts={texts}
        metadata={{
          memories_updated: [{ id: "m1", content: "Samarqandda yashayman", previous: "Toshkentda yashayman" }],
          recalled: [
            { kind: "meeting", id: "g1", title: "Gaz bo‘yicha yig‘ilish", on: "2026-12-10", snippet: "Juma kunigacha", score: 0.6, link: "/chancery" },
            { kind: "chat", id: "c1", title: "Quvur", on: "2026-12-09T10:00:00+05:00", snippet: "…", score: 0.4, link: "/chat/c1" },
          ],
        }}
      />,
    );
    expect(html).toContain("Xotira yangilandi: «Toshkentda yashayman» → «Samarqandda yashayman»");
    expect(html).toContain(texts.chat.recalled);
    expect(html).toContain('href="/chancery"');
    expect(html).toContain('href="/chat/c1"');
    expect(html).toContain("Gaz bo‘yicha yig‘ilish");
  });

  it("renders nothing for an ordinary answer", () => {
    expect(renderToStaticMarkup(<MemoryNotes language="uz" texts={texts} metadata={{}} />)).toBe("");
    expect(renderToStaticMarkup(<MemoryNotes language="uz" texts={texts} metadata={undefined} />)).toBe("");
  });
});
