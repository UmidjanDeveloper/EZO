import type { SourceCitation } from "@ezo/shared";

export type StageCitation = Pick<
  SourceCitation,
  "official_part" | "url" | "title" | "excerpt" | "location" | "heading"
>;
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

export function clauseNumbers(text: string) {
  return [
    ...text.matchAll(
      /(?:^|[^\d])(\d+(?:\.\d+)?)\s*[-–‑]?\s*(?:band|банд)|(?:пункт[аеу]?|clause)\s+(\d+(?:\.\d+)?)/giu,
    ),
  ].map((m) => m[1] || m[2]);
}

// Model text can select a source, but can never supply the quotation.
export function articlesFor(answer: string, citations: StageCitation[]): Article[] {
  const result: Article[] = [];
  const official = citations.filter((c) => c.official_part);
  const fromConnector = official.length > 0;
  const requested = articleNumbers(answer);
  const clauses = clauseNumbers(answer);
  for (const citation of fromConnector ? official : citations) {
    const url = lexLink(citation.url);
    if (!url || !citation.excerpt || (!fromConnector && citation.title.endsWith(citation.excerpt))) continue;
    const label = fromConnector
      ? (citation.heading ?? "")
      : [citation.heading, citation.location, citation.excerpt].join(" ");
    const articles = new Set(articleNumbers(label));
    const bands = new Set(clauseNumbers(label));
    if (articles.size + bands.size !== 1) continue;
    const [number] = articles.size ? articles : bands;
    if (
      !fromConnector &&
      (requested.length || clauses.length) &&
      !(articles.size ? requested : clauses).includes(number)
    )
      continue;
    const heading = number + (articles.size ? "-modda" : "-band");
    if (!result.some((r) => r.url === url && r.heading === heading && r.text === citation.excerpt))
      result.push({ url, title: citation.title, heading, text: citation.excerpt });
  }
  return result;
}

// A decision may have no numbered excerpt. Keep the original link and title,
// without converting a generated summary into a statutory quotation.
export function legalDocuments(sources: Pick<StageCitation, "url" | "title">[]) {
  const seen = new Set<string>();
  return sources.flatMap(({ url, title }) => {
    const href = lexLink(url);
    if (!href || seen.has(href)) return [];
    seen.add(href);
    return [{ href, title: title.trim() || href }];
  });
}
