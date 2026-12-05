/**
 * Film-style subtitles for what EZO says: only the sentence being spoken is on screen,
 * at most two short lines. A new sentence replaces the previous one instead of piling up.
 */

/** Longest subtitle (about two lines on a phone); longer sentences show their end. */
export const SUBTITLE_MAX_CHARS = 120;

export interface Subtitle {
  /** Changes only when a new sentence starts (for the fade between sentences). */
  key: number;
  text: string;
}

/** The subtitle for a reply that grows while EZO speaks. */
export function currentSubtitle(reply: string): Subtitle {
  const text = reply.replace(/\s+/g, " ").trim();
  if (!text) return { key: 0, text: "" };
  // Sentence starts: the beginning and every position after ". ", "! ", "? ", "… ".
  const starts = [0];
  const boundary = /[.!?…]+["»”)]?\s+/g;
  for (let match = boundary.exec(text); match; match = boundary.exec(text)) {
    const next = match.index + match[0].length;
    if (next < text.length) starts.push(next);
  }
  const start = starts[starts.length - 1]!;
  let line = text.slice(start);
  if (line.length > SUBTITLE_MAX_CHARS) {
    const tail = line.slice(line.length - SUBTITLE_MAX_CHARS);
    const space = tail.indexOf(" ");
    line = `…${space > 0 && space < 20 ? tail.slice(space + 1) : tail}`;
  }
  return { key: start, text: line };
}
