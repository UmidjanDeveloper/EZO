/**
 * Other people in the room. The live voice hears everything the microphone hears, so people
 * talking near the owner used to cut Hamroh off: the provider cancelled the owner's order
 * when someone else spoke, then answered (or waited for) the room instead.
 *
 * Two rules live here as pure functions (unit-tested):
 *
 * - An order is not forgotten. Its result is said later ("Avvalgi buyrug'ingiz bo'yicha: …")
 *   unless the owner cancels it in so many words ("to'xta", "bekor qil", "отмена").
 * - In the noisy-room mode Hamroh answers only speech meant for it: words that name it
 *   ("Hamroh, …") or that follow its own answer within a short while. Anything else is the
 *   room talking: no answer, no action, and nothing is saved to the chat or memory.
 *
 * Speech recognition often writes Uzbek in Cyrillic, so text is read in Latin letters first.
 */

import { latin } from "./farewell";

/** After Hamroh answers, the owner may go on without naming it for this long. */
export const FOLLOW_UP_MS = 15_000;
/** A late result waits this long after Hamroh starts listening, so it does not cut in on the owner. */
export const LATE_RESULT_DELAY_MS = 700;

const NAME = /(^|[^a-z'])((h|x)amro(h|x|kh)?|optimus|ezo)(jon)?(?![a-z])/u;

/** The words name Hamroh ("Hamroh, ...", "Хамрох", "Hamrohjon"). */
export function mentionsHamroh(text: string): boolean {
  return NAME.test(latin(text));
}

const CANCEL = new RegExp(
  [
    "\\bto'?xta(ng|ting|sin)?\\b",
    "\\bbekor\\s+qil\\w*",
    "\\b(kerak|keragi)\\s*(emas|mas|yo'?q)\\b",
    "\\bqo'?y(ing)?\\s*,?\\s*(kerak|bo'?ldi)\\b",
    "\\b(stop|cancel|never\\s?mind)\\b",
    "\\b(otmena|otmeni\\w*|hvatit|xvatit|ostanovi\\w*|ne\\s+nado)\\b",
  ].join("|"),
  "iu",
);

/** A short, explicit "stop / cancel that" from the owner. */
export function cancelsOrder(text: string): boolean {
  const said = latin(text);
  if (!said || said.split(/\s+/).length > 6) return false;
  return CANCEL.test(said);
}

/** Whether the words of the current turn are for Hamroh (always, outside the noisy-room mode). */
export function isAddressed(options: { focus: boolean; heard: string; now: number; followUntil: number }): boolean {
  if (!options.focus) return true;
  if (!options.heard.trim()) return true; // nothing to judge yet: never ignore the owner by default
  return options.now < options.followUntil || mentionsHamroh(options.heard);
}

/** What the live model hears when the owner's interrupted order is finished: say it, add nothing. */
export function latePrompt(output: string): string {
  return (
    "[Hamroh tizimi javobi — foydalanuvchining oldingi buyrug'i bajarildi; atrofdagi gaplar " +
    "uni bo'lgan edi. Asbobni qayta chaqirma. Foydalanuvchiga o'z tilida qisqa ayt, " +
    "\"Avvalgi buyrug'ingiz bo'yicha\" deb boshla; o'zingdan hech narsa qo'shma.] " +
    output.slice(0, 4_000)
  );
}

/** Tool answer for words that were not meant for Hamroh. */
export const NOT_FOR_HAMROH =
  "Bu gap Hamrohga qaratilmagan (xonadagi boshqa odamlarning suhbati). Hech narsa qilma va javob berma.";

/** Hint for the model after it heard the room: those words were not for it. */
export const ROOM_HINT =
  "The last words came from other people in the room, not to Hamroh. They were not answered. Do not reply to them or act on them.";

/** Tool answer when the provider gave up on a call that is still running. */
export const ORDER_PENDING =
  "Buyruq hali bajarilmoqda. Natija tayyor bo'lganda Hamroh uni o'zi aytadi: hozir bu haqda gapirma va asbobni qayta chaqirma.";

/** Hint for the model after the owner said "yo'q, unaqa demadim": it misunderstood. */
export const CORRECTION_HINT =
  "The owner says you misunderstood them. Stop the previous answer and drop its task. Do not repeat it; " +
  "briefly ask, in their language, what they meant and listen.";

/** Hint for the model after the owner said "to'xta" over it: stop and wait. */
export const STOP_HINT =
  "The owner told you to stop. Do not continue or repeat the previous answer. Wait for their next words.";

/** Tool answer when the owner cancelled the order. */
export const ORDER_CANCELLED = "Foydalanuvchi buyruqni bekor qildi. Bajarildi dema.";
