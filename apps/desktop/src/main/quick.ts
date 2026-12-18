import { playbackCommand, type Playback } from "./playback";
import { websiteCommand, type Website } from "./browserCommand";
import { WAKE, stripWake } from "./commandText";

export type Quick =
  | Playback
  | Website
  | { kind: "telegramApp" }
  | { kind: "youtubeHome" }
  | { kind: "youtube" | "music"; query: string }
  | { kind: "telegram"; username: string; text: string }
  | { kind: "telegramReport" }
  | { kind: "document"; format: string }
  | { kind: "word" };
export function quickCommand(raw: string): Quick | null {
  const text = stripWake(raw)
    .replace(/[‘’ʻʼ`]/g, "'")
    .replace(/\s+/g, " ");
  if (text.length > 600) return null;
  const phrase = text.replace(/[.!?]+$/, "");
  if (/^telegram(?:dagi|dan|da)? (?:javoblar |bugungi )?(?:hisobot(?:i|ini)?|otchot)(?: ber| ko'rsat)?$/iu.test(phrase))
    return { kind: "telegramReport" };
  const auto =
    /^telegram(?:da|dan)?\s+@?([a-z][a-z0-9_]{4,31})\s+(?:ga\s+)?(?:mening o'rnimga |nomimdan )?javob (?:ber|yoz|tayyorla)$/iu.exec(
      phrase,
    );
  if (auto) return { kind: "telegram", username: auto[1]!, text: "" };
  const doc =
    /^(pdf|excel|eksel|xlsx|csv|txt|hujjat|fayl|dokument)(?:ni|(?: fayl| hujjat)(?:i)?(?:ni)?)? (?:ochib )?(?:tahlil qil|xulosa qil|o'qi)$/iu.exec(
      phrase,
    );
  if (doc) return { kind: "document", format: doc[1]!.toLowerCase() };
  const telegram =
    /^telegram(?:da|dan|ga)?\s+@?([a-z][a-z0-9_]{4,31})(?:\s+ga)?\s+(?:javob yoz|yoz|yubor)\s*[:,—-]?\s+(.+)$/iu.exec(
      text,
    );
  if (telegram) return { kind: "telegram", username: telegram[1]!, text: telegram[2]! };
  const s = text.replace(/[.!?]+$/, "");
  if (/^(?:word|vord)(?: (?:fayl|file|hujjat)(?:i)?(?: *ni)?)? (?:ochib |och va )?tahlil qil$/iu.test(s))
    return { kind: "word" };
  // A separate Uzbek case suffix ("YouTube ni") is not a search query.
  if (
    /^(?:you[ -]?tube|yu[ -]?tu[bp]|юту[бп])(?:[ '-]*(?:ni|ни))?[, ]+(?:(?:och|оч)(?:ib ber|иб бер|ing|инг|gin|гин)?|ishga tushir|ишга тушир)$/iu.test(
      s,
    )
  )
    return { kind: "youtubeHome" };
  const playback = playbackCommand(s);
  if (playback) return playback;
  const site = websiteCommand(s);
  if (site?.url === "https://web.telegram.org/" && !site.chrome && !/web|\.org/iu.test(s))
    return { kind: "telegramApp" };
  if (site) return site;
  const video = /^(?:youtube|yutub|you tube)[' -]*(?:da|dan)?\s+(.+?)\s+(?:och|qo'y|qo'yib ber|top|yoq)$/iu.exec(s);
  if (video) return { kind: "youtube", query: video[1]! };
  const song =
    /^(?:yandex|yandeks)(?: music| musiqa)?[' -]?(?:ni|da|dan)?(?: och,? va)? (.+?) (?:och|qo'y|qo'yib ber|yoq)$/iu.exec(
      s,
    );
  if (song) return { kind: "music", query: /^musiqa$/i.test(song[1]!) ? "" : song[1]! };
  return null;
}

// Only these fixed home pages can open without the wake word in a listening session.
export function listeningCommand(text: string): Quick | null {
  const cmd = quickCommand(text);
  if (
    cmd?.kind === "website" &&
    ["https://web.telegram.org/", "https://github.com/", "https://www.youtube.com/"].includes(cmd.url)
  )
    return cmd;
  return cmd?.kind === "telegramApp" || cmd?.kind === "youtubeHome" || WAKE.test(text.trim()) ? cmd : null;
}
