export type Quick =
  | { kind: "youtube" | "music"; query: string }
  | { kind: "telegram"; username: string; text: string }
  | { kind: "word" };
export function quickCommand(raw: string): Quick | null {
  const text = raw
    .trim()
    .replace(/^(?:hamroh|xamroh|hamrox)[, !:.]+/iu, "")
    .replace(/[‘’ʻʼ`]/g, "'")
    .replace(/\s+/g, " ");
  if (text.length > 600) return null;
  const telegram =
    /^telegram(?:da|dan|ga)?\s+@?([a-z][a-z0-9_]{4,31})(?:\s+ga)?\s+(?:javob yoz|yoz|yubor)\s*[:,—-]?\s+(.+)$/iu.exec(
      text,
    );
  if (telegram) return { kind: "telegram", username: telegram[1]!, text: telegram[2]! };
  const s = text.replace(/[.!?]+$/, "");
  if (/^(?:word|vord)(?: (?:fayl|file|hujjat)(?:i)?(?: *ni)?)? (?:ochib |och va )?tahlil qil$/iu.test(s))
    return { kind: "word" };
  const video = /^(?:youtube|yutub|you tube)[' -]*(?:da|dan)?\s+(.+?)\s+(?:och|qo'y|qo'yib ber|top|yoq)$/iu.exec(s);
  if (video) return { kind: "youtube", query: video[1]! };
  const song =
    /^(?:yandex|yandeks)(?: music| musiqa)?[' -]?(?:ni|da|dan)?(?: och,? va)? (.+?) (?:och|qo'y|qo'yib ber|yoq)$/iu.exec(
      s,
    );
  if (song) return { kind: "music", query: /^musiqa$/i.test(song[1]!) ? "" : song[1]! };
  return null;
}
