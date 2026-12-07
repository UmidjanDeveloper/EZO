import { describe, expect, it } from "vitest";
import { fileFormat } from "./ArtifactCard";

describe("fileFormat", () => {
  it("shows the result's own format, not the source's", () => {
    expect(fileFormat("Navoiy_viloyati.docx")).toBe("DOCX");
    expect(fileFormat("Navoiy viloyati.pdf")).toBe("PDF");
  });

  it("shows nothing without a usable extension", () => {
    expect(fileFormat(undefined)).toBeNull();
    expect(fileFormat("hisobot")).toBeNull();
    expect(fileFormat(".env")).toBeNull();
    expect(fileFormat("file.")).toBeNull();
    expect(fileFormat("a.verylongext")).toBeNull();
  });
});
