/**
 * Calling Hamroh back while it talks or works. Short words from the owner, said over Hamroh's
 * voice or while it waits on a tool, stop it and make it listen:
 *
 * - "call"    — its name: "Hamroh", "Hamroh, eshit", "Хамрох"
 * - "stop"    — "to'xta", "bas", "jim bo'l", "yetadi", "stop", "хватит", "подожди"
 * - "correct" — "yo'q, unaqa demadim", "yo'q, unaqa emas", "noto'g'ri tushunding",
 *               "не так", "I didn't say that"
 *
 * Long speech is a question, not a keyword (the provider's own barge-in handles it), and the
 * microphone hears Hamroh too: words that Hamroh itself is saying are its echo, not the owner.
 * Speech recognition often writes Uzbek in Cyrillic, so text is read in Latin letters first.
 */

import { latin } from "./farewell";
import { mentionsHamroh } from "./room";

export type Interrupt = "call" | "stop" | "correct";

/** A keyword phrase is short; anything longer is the owner's next question. */
export const MAX_INTERRUPT_WORDS = 8;

const CORRECT = new RegExp(
  [
    // yo'q, unaqa/unday/bunaqa demadim | emas | mas | dedim-ku
    "\\byo'?q\\b.{0,12}\\b(unaqa|unday|undaymas|unaqamas|bunaqa|bunday|u\\s+emas|bu\\s+emas)\\b",
    "\\b(unaqa|unday|bunaqa|bunday)\\s+(demadim|demagandim|demoqchi\\s+emasman|emas|mas|dedimmi)\\b",
    "\\b(men\\s+)?(buni|uni|bunday|unday)?\\s*demadim\\b",
    "\\bnoto'?g'?ri\\s+(tushun|eshit|angla)\\w*",
    "\\b(tushunmading|tushunmadingiz|adashding|adashdingiz)\\b",
    "\\bboshqa\\s+narsa(ni)?\\s+(dedim|demoqchi\\w*|so'?radim)\\b",
    // Russian, read in Latin letters
    "\\b(net,?\\s+)?ne\\s+(tak|to|eto)\\b",
    "\\bya\\s+(ne\\s+)?(eto|tak)\\s+ne\\s+(skazal|govoril)\\w*",
    "\\bya\\s+ne\\s+(eto|tak|to)\\s+(skazal|govoril)\\w*",
    "\\bty\\s+ne\\s+(tak|pravil'?no)\\s+ponyal\\w*",
    // English
    "\\bnot\\s+what\\s+i\\s+(said|meant|asked)\\b",
    "\\bi\\s+(didn'?t|did\\s+not)\\s+(say|mean|ask)\\b",
    "\\bthat'?s\\s+not\\s+(it|right|what\\s+i)\\b",
    "\\byou\\s+misunderstood\\b",
  ].join("|"),
  "iu",
);

const STOP = new RegExp(
  [
    "\\bto'?xta(ng|ting|sin|b\\s+tur\\w*)?\\b",
    "\\bbas(\\s+qil\\w*)?\\b",
    "\\bjim(\\s+bo'?l\\w*)?\\b",
    "\\b(yetadi|yetar|bo'?ldi\\s+qil\\w*|gapirma\\w*)\\b",
    "\\bbekor\\s+qil\\w*",
    "\\bkut(ib\\s+tur\\w*|ing)?\\b",
    "\\bbir\\s+(daqiqa|minut|soniya)\\b",
    // Russian, read in Latin letters
    "\\b(stop|xvatit|hvatit|ostanovi\\w*|podojdi\\w*|pogodi|zamolchi|tixo|otmena)\\b",
    // English
    "\\b(stop|wait|hold\\s+on|enough|cancel|be\\s+quiet|shut\\s+up)\\b",
  ].join("|"),
  "iu",
);

/** Words that may stand with the name and still be a call ("Hamroh, eshit", "hey Hamroh"). */
const CALL_FILLER = /^(hey|ey|eh|ha|xo'?sh|hamroh\w*|xamrox\w*|hamrox\w*|xamroh\w*|optimus|ezo\w*|eshit\w*|menga|qara\w*|quloq|sol|bu\s*yoqqa|slushay|poslushay|listen|look|jon|aka|opa|do'?stim)$/u;

const words = (text: string) => text.replace(/[^\p{L}\p{N}'\s]/gu, " ").split(/\s+/).filter(Boolean);

/** The phrase is Hamroh's own voice coming back through the microphone. */
function isEcho(heard: string[], spoken: string): boolean {
  if (!spoken.trim()) return false;
  const said = ` ${words(latin(spoken)).join(" ")} `;
  return said.includes(` ${heard.join(" ")} `);
}

/**
 * What the owner's short words mean while Hamroh speaks or works, or null when they are not
 * an interruption (a question, chatter, or Hamroh's own echo). `spoken` is what Hamroh is
 * saying right now.
 */
export function interruptOf(heard: string, spoken = ""): Interrupt | null {
  const said = latin(heard);
  const parts = words(said);
  if (!parts.length || parts.length > MAX_INTERRUPT_WORDS) return null;
  if (isEcho(parts, spoken)) return null;
  const text = parts.join(" ");
  if (CORRECT.test(text)) return "correct";
  if (STOP.test(text) && parts.length <= 5) return "stop";
  if (mentionsHamroh(text) && parts.length <= 4 && parts.every((part) => CALL_FILLER.test(part))) return "call";
  return null;
}
