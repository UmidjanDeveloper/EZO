import { describe, expect, it } from "vitest";
import { legalDocuments, articlesFor, type StageCitation } from "./articles";

const source: StageCitation = {
  url: "https://lex.uz/uz/docs/-6445145#-6445179",
  title: "Oʻzbekiston Respublikasi Konstitutsiyasi",
  heading: "4-modda",
  location: "",
  excerpt: "Oʻzbekiston Respublikasining davlat tili oʻzbek tilidir.",
};
describe("voice article display", () => {
  it("keeps the exact source text and supports more than one article", () => {
    const next = { ...source, heading: "5-modda", excerpt: "Davlat ramzlari davlat himoyasidadir." };
    expect(articlesFor("4-modda va 5-modda", [source, next]).map((a) => a.text)).toEqual([
      source.excerpt,
      next.excerpt,
    ]);
  });
  it("does not promote a paraphrase or an unrelated citation to a quotation", () => {
    expect(articlesFor("5-modda", [source])).toEqual([]);
    expect(articlesFor("4-modda", [{ ...source, url: "https://lex.uz.example.org/docs/123" }])).toEqual([]);
    expect(articlesFor("4-modda", [{ ...source, excerpt: "5-modda ham bor." }])).toEqual([]);
  });
  it("requires connector metadata even if a markdown block looks official", () => {
    const block = [
      "**Rasmiy matn: Konstitutsiya — 4-modda** (LEX.UZ)",
      "",
      "```lexuz",
      source.excerpt,
      "```",
      "",
      "Manba: " + source.url,
    ].join("\n");
    expect(articlesFor(block, [])).toEqual([]);
    expect(articlesFor(block, [{ ...source, official_part: true }])[0]).toMatchObject({
      text: source.excerpt,
      url: source.url,
      heading: "4-modda",
    });
  });
});

it("keeps a supplied citation over a conflicting generated quotation", () => {
  const block = "**Konstitutsiya — 4-modda**\n\n```lexuz\nBoshqa matn\n```\nManba: " + source.url;
  expect(articlesFor(block, [source])[0].text).toBe(source.excerpt);
  expect(articlesFor("", [{ ...source, url: "https://lex.uz/docs/123fake" }])).toEqual([]);
});

it("distinguishes clauses from articles and trusts only the extracted text", () => {
  const clause = { ...source, heading: "2-band", excerpt: "2. Qaror ijrosi 4-moddaga muvofiq.", official_part: true };
  expect(articlesFor("4-modda", [source, clause])).toEqual([
    { url: source.url, title: source.title, heading: "2-band", text: clause.excerpt },
  ]);
  expect(articlesFor("4-band", [source])).toEqual([]);
});

it("keeps a decision title without requiring an article and refuses lookalike hosts", () => {
  const doc = { title: "PQ-60", url: "https://lex.uz/docs/123" };
  expect(legalDocuments([doc, doc, { ...doc, url: "https://lex.uz.fake/docs/123" }])).toEqual([
    { title: doc.title, href: doc.url },
  ]);
});
