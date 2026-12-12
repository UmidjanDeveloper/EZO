import type { SourceCitation } from "@ezo/shared";

export type StageCitation = Pick<SourceCitation, "url" | "title" | "excerpt" | "location" | "heading">;
export type Article = { heading: string; text: string; url: string; title: string };

function lexLink(value: string | null) {
  if (!value) return;
  try {
    const url = new URL(value);
    if (
      url.protocol === "https:" &&
      !url.username &&
      !url.password &&
      !url.port &&
      ["lex.uz", "www.lex.uz"].includes(url.hostname) &&
      /^\/(?:[a-z]{2}\/)?docs\/-?\d+\/?$/i.test(url.pathname)
    )
      return url.href;
  } catch {
    return;
  }
}

export function articleNumbers(text: string) {
  return [
    ...text.matchAll(
      /(?:^|[^\d])(\d+(?:[¹²³⁴⁵⁶⁷⁸⁹⁰]+)?)\s*[-–‑]?\s*(?:modda|модда)|(?:стать[яеию]|article)\s+(\d+)/giu,
    ),
  ].map((m) => m[1] || m[2]);
}

// Prefer the verbatim blocks produced by legal_research. A model's spoken
// paraphrase must never become the text attributed to a specific article.
export function articlesFor(answer: string, citations: StageCitation[]): Article[] {
  const result: Article[] = [];
  const blocks = /\*\*([^\n]+)\*\*[^\n]*\n+(`{3,})lexuz\r?\n([\s\S]*?)\r?\n\2\r?\n\s*[^\n:]*:\s*(https:\/\/[^\s]+)/gi;
  for (const match of answer.matchAll(blocks)) {
    const url = lexLink(match[4]);
    const number = articleNumbers(match[1]).at(-1);
    if (url && number && !citations.some((c) => lexLink(c.url) && c.excerpt) && match[3].trim())
      result.push({ url, title: match[1].split(" — ")[0], heading: number + "-modda", text: match[3] });
  }
  if (result.length) return result;
  const requested = articleNumbers(answer);
  for (const citation of citations) {
    const url = lexLink(citation.url);
    if (!url || !citation.excerpt) continue;
    const numbers = new Set(articleNumbers([citation.heading, citation.location, citation.excerpt].join(" ")));
    if (numbers.size !== 1) continue;
    const [number] = numbers;
    if (requested.length && !requested.includes(number)) continue;
    if (!result.some((r) => r.url === url && r.heading === number + "-modda" && r.text === citation.excerpt))
      result.push({ url, title: citation.title, heading: number + "-modda", text: citation.excerpt });
  }
  return result;
}
