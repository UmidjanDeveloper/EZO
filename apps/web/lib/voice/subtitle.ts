/**
 * Film-style subtitles for what Optimus says: one short cue on screen at a time (a sentence,
 * or a piece of a long sentence), replaced by the next one instead of piling up.
 */

/** Longest cue (about two lines on a phone). Longer sentences are cut at words. */
export const SUBTITLE_MAX_CHARS = 110;
/** Roughly how fast Optimus's voice reads text (for replies spoken as one recording). */
export const SPOKEN_CHARS_PER_SECOND = 14;

export interface Subtitle {
  /** Where the cue starts in the reply; changes only when a new cue begins. */
  key: number;
  text: string;
}

/** The reply cut into cues. Earlier cues never change while the reply grows. */
export function subtitleCues(reply: string): Subtitle[] {
  const text = reply.replace(/\s+/g, " ").trim();
  if (!text) return [];
  const starts = [0];
  const boundary = /[.!?…]+["»”)]?\s+/g;
  for (let match = boundary.exec(text); match; match = boundary.exec(text)) {
    const next = match.index + match[0].length;
    if (next < text.length) starts.push(next);
  }
  const cues: Subtitle[] = [];
  starts.forEach((start, index) => {
    const end = starts[index + 1] ?? text.length;
    let from = start;
    // A long sentence becomes several cues, each cut after a whole word.
    while (end - from > SUBTITLE_MAX_CHARS) {
      const cut = text.lastIndexOf(" ", from + SUBTITLE_MAX_CHARS);
      const to = cut > from ? cut + 1 : from + SUBTITLE_MAX_CHARS;
      cues.push({ key: from, text: text.slice(from, to).trim() });
      from = to;
    }
    cues.push({ key: from, text: text.slice(from, end).trim() });
  });
  return cues;
}

/** The cue being said now when the words arrive as they are spoken (live voice). */
export function currentSubtitle(reply: string): Subtitle {
  return subtitleCues(reply).at(-1) ?? { key: 0, text: "" };
}

/** The cue being said `elapsedMs` after a recorded reply started playing. */
export function subtitleAt(reply: string, elapsedMs: number, charsPerSecond = SPOKEN_CHARS_PER_SECOND): Subtitle {
  const cues = subtitleCues(reply);
  const spoken = (Math.max(0, elapsedMs) / 1000) * charsPerSecond;
  let read = 0;
  for (const cue of cues) {
    read += cue.text.length + 1;
    if (read > spoken) return cue;
  }
  return cues.at(-1) ?? { key: 0, text: "" };
}
