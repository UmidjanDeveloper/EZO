export interface Website {
  kind: "website";
  url: string;
  chrome: boolean;
}
const sites: Record<string, string> = {
  github: "github.com",
  githab: "github.com",
  gitxab: "github.com",
  гитхаб: "github.com",
  youtube: "www.youtube.com",
  yutub: "www.youtube.com",
  yutup: "www.youtube.com",
  ютуб: "www.youtube.com",
  google: "www.google.com",
  gugl: "www.google.com",
  gmail: "mail.google.com",
  jimeyl: "mail.google.com",
  telegram: "web.telegram.org",
  телеграм: "web.telegram.org",
  telegrom: "web.telegram.org",
  telegramdesktop: "web.telegram.org",
  telegramilovasi: "web.telegram.org",
  telegramweb: "web.telegram.org",
  instagram: "www.instagram.com",
  facebook: "www.facebook.com",
  linkedin: "www.linkedin.com",
  whatsapp: "web.whatsapp.com",
  lexuz: "lex.uz",
  leksuz: "lex.uz",
  govuz: "gov.uz",
  mygovuz: "my.gov.uz",
  hamroh: "987.uz",
  chatgpt: "chatgpt.com",
  claude: "claude.ai",
  gemini: "gemini.google.com",
  yandex: "yandex.uz",
  yandeks: "yandex.uz",
  yandexmusic: "music.yandex.ru",
  yandeksmusiqa: "music.yandex.ru",
  drive: "drive.google.com",
  googledrive: "drive.google.com",
  googlemaps: "maps.google.com",
  wikipedia: "www.wikipedia.org",
};

const chromeName = "(?:(?:google |gugl )?(?:chrome?|xrom|hrom|krom|хром))";
const browser = chromeName + "(?:[' -]?(?:dan|da|дан|да)| orqali| brauzerida|[' -]?ni och(?:ib| va))";
const prefix = new RegExp("^" + browser + "[, ]+", "iu");
const suffix = new RegExp("[, ]+" + browser + "$", "iu");
const onlyChrome = new RegExp("^" + chromeName + "$", "iu");

export function websiteCommand(input: string): Website | null {
  const match =
    /^(?:iltimos,? )?(?:menga )?(.+?)[, ]+(?:och(?:ib ber(?:ing)?|ib qo'y|ing|gin)?|kir(?:ib ber)?|ishga tushir|оч(?:иб бер|инг)?)(?:,? iltimos)?$/iu.exec(
      input.toLowerCase(),
    );
  if (!match) return null;
  const target = match[1]!;
  const chrome = prefix.test(target) || suffix.test(target);
  const name = target
    .replace(prefix, "")
    .replace(suffix, "")
    .replace(/(?: sayt(?:i)?)?(?:[' -]?(?:ni|ga|ни|га))?$/iu, "")
    .trim();
  if (onlyChrome.test(name) && !chrome) return { kind: "website", chrome: true, url: "https://www.google.com/" };
  const key = name.replace(/[ -]/g, "");
  const host = Object.hasOwn(sites, key) ? sites[key] : null;
  if (host) return { kind: "website", chrome, url: "https://" + host + "/" };
  // Domain only. No protocols other than HTTPS, paths, credentials, ports or CLI options.
  const domain = name.replace(/^https:\/\//, "").replace(/\/$/, "");
  if (domain.length > 253 || !/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$/.test(domain)) return null;
  return { kind: "website", chrome, url: "https://" + domain + "/" };
}
