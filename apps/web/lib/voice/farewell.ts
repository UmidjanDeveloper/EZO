/**
 * "Yo'q, rahmat, hech narsa kerak emas": the user is done, so the live conversation can end
 * itself (microphone off, the humanoid at rest) once EZO has said goodbye.
 *
 * Kept narrow on purpose: a bare "yo'q" answers "Yuboraymi?" and a bare "rahmat" is just
 * thanks, so neither ends the session; only a clear closing does.
 */

const FAREWELL = new RegExp(
  [
    // Uzbek
    "\\bhech\\s+(narsa|nima)\\s+(ham\\s+)?kerak\\s*(emas|mas)\\b",
    "\\bboshqa\\s+(narsa|nima)\\s+(ham\\s+)?kerak\\s*(emas|mas)\\b",
    "\\b(yo'?q|yoq),?\\s+(rahmat|raxmat|kerak\\s*(emas|mas))\\b",
    "\\bkerak\\s*(emas|mas),?\\s+(rahmat|raxmat)\\b",
    "\\b(rahmat|raxmat),?\\s+(bo'?ldi|hozircha\\s+shu|hammasi\\s+shu|kerak\\s*(emas|mas))\\b",
    "\\bbo'?ldi,?\\s+(rahmat|raxmat|yetarli)\\b",
    "\\bhozircha\\s+(shu|yo'?q|hech\\s+narsa)\\b",
    "\\b(xayr|hayr|ko'?rishguncha|sog'?\\s+bo'?ling)\\b",
    "\\bsuhbatni\\s+(tugat|yop|to'?xtat)\\w*",
    // English
    "\\b(no,?\\s+thanks?|no\\s+thank\\s+you|that'?s\\s+all|nothing\\s+else|good\\s?bye|bye)\\b",
    // Russian
    "(нет,?\\s+спасибо|ничего\\s+не\\s+нужно|больше\\s+ничего|пока|до\\s+свидания)",
  ].join("|"),
  "iu",
);

const MAX_WORDS = 10;

export function isFarewell(text: string): boolean {
  const said = text
    .normalize("NFC")
    .toLowerCase()
    .replace(/[ʻ’`‘ʼ]/g, "'")
    .trim();
  if (!said || said.endsWith("?")) return false;
  if (said.split(/\s+/).length > MAX_WORDS) return false;
  return FAREWELL.test(said);
}

/** After the goodbye starts, the session closes at the latest this long after it. */
export const GOODBYE_GRACE_MS = 8_000;
