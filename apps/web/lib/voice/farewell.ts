/**
 * "Yo'q, rahmat, hech narsa kerak emas": the user is done, so the live conversation can end
 * itself (microphone off, the humanoid at rest) once Optimus has said goodbye.
 *
 * Kept narrow on purpose: a bare "yo'q" answers "Yuboraymi?", so it never ends the session.
 * A plain "rahmat" ends it only when Optimus answers it with a goodbye, not with a question
 * (`isThanks` + `asksBack`). Speech recognition often writes Uzbek in Cyrillic ("Рахмат"),
 * so text is read in Latin letters first.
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
    // Russian (read in Latin letters, like Cyrillic Uzbek)
    "\\b(net,?\\s+spasibo|nichego\\s+ne\\s+nujno|bol'?she\\s+nichego|poka|do\\s+svidaniya)\\b",
  ].join("|"),
  "iu",
);

const MAX_WORDS = 10;

const CYRILLIC: Record<string, string> = {
  а: "a", б: "b", в: "v", г: "g", ғ: "g'", д: "d", е: "e", ё: "yo", ж: "j", з: "z", и: "i", й: "y",
  к: "k", қ: "q", л: "l", м: "m", н: "n", о: "o", ў: "o'", п: "p", р: "r", с: "s", т: "t", у: "u",
  ф: "f", х: "x", ҳ: "h", ц: "ts", ч: "ch", ш: "sh", щ: "sh", ъ: "'", ы: "i", ь: "", э: "e",
  ю: "yu", я: "ya",
};

/** Lowercase Latin letters with one apostrophe ("Йўқ, Рахмат" → "yo'q, raxmat"). */
export function latin(text: string): string {
  return text
    .normalize("NFC")
    .toLowerCase()
    .replace(/[\u0400-\u04ff]/g, (letter) => CYRILLIC[letter] ?? letter)
    .replace(/[ʻ’`‘ʼ]/g, "'")
    .trim();
}

export function isFarewell(text: string): boolean {
  const said = latin(text);
  if (!said || said.endsWith("?")) return false;
  if (said.split(/\s+/).length > MAX_WORDS) return false;
  return FAREWELL.test(said);
}

const THANKS = /^(katta\s+|ko'?p\s+)?(rahmat|raxmat|rahmet|tashakkur|spasibo|thanks?|thank\s+you)(\s+(sizga|senga|katta|ko'?p|ezo|optimus|hamroh))*[\s.!,]*$/u;

/** Just thanks ("Rahmat", "Katta rahmat", "Рахмат"). */
export function isThanks(text: string): boolean {
  return THANKS.test(latin(text));
}

/** Optimus's answer keeps the conversation going (it asks something). */
export function asksBack(reply: string): boolean {
  return reply.includes("?");
}

/** The exchange closes the conversation. */
export function closesConversation(heard: string, said: string): boolean {
  if (isFarewell(heard)) return true;
  return isThanks(heard) && said.trim() !== "" && !asksBack(said);
}

/** After the goodbye starts, the session closes at the latest this long after it. */
export const GOODBYE_GRACE_MS = 8_000;
