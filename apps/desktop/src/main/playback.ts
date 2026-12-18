export type Playback = {
  kind: "playback";
  action: "seek" | "move" | "fraction" | "pause" | "resume" | "mute" | "unmute";
  value: number;
};
const command = (action: Playback["action"], value = 0): Playback => ({ kind: "playback", action, value });

export function playbackCommand(text: string): Playback | null {
  const subject = text
    .toLowerCase()
    .replace(/^(?:you ?tube|yu ?tu[bp])[' -]?(?:dagi|da|ni) +/, "")
    .replace(/^(?:shu |hozirgi )?video(?:rolik)?(?:[' -]?ni)? +/, "");
  const explicit = subject !== text.toLowerCase();
  const s = subject.replace(/,? iltimos$/, "").replace(/(?:ib ber|ing)$/, "");
  if (/^(?:to'xtat|pauza(?:ga qo'y)?|pause)$/.test(s) && (explicit || s !== "to'xtat")) return command("pause");
  if (/^(?:davom ettir|davom et|ijro et|qo'y|o'ynat|play)$/.test(s) && (explicit || /^play$/.test(s)))
    return command("resume");
  if (explicit && /^ovozini (?:o'chir|yoq)$/.test(s)) return command(s.endsWith("yoq") ? "unmute" : "mute");
  if (
    /^(?:(?:ozroq |biroz |sal |bir oz )?(?:oldinga )?o'tkazib,? )?(?:o'rtasiga|yarmiga|o'rtasidan|yarmidan) (?:qo'y|o'tkaz|olib bor|boshlat|boshla)$/.test(
      s,
    )
  )
    return command("fraction", 0.5);
  if (/^(?:boshiga (?:olib bor|qaytar|o'tkaz|qo'y)|boshidan (?:qo'y|boshla))$/.test(s)) return command("seek");
  const pct = /^(\d{1,3})\s*(?:%|foiz)(?:ga|iga)? (?:o'tkaz|qo'y)$/.exec(s);
  if (pct && Number(pct[1]) <= 100) return command("fraction", Number(pct[1]) / 100);
  const clock = /^(\d{1,3}):([0-5]\d)(?: ga|ga)? (?:o'tkaz|qo'y)$/.exec(s);
  if (clock) return command("seek", Number(clock[1]) * 60 + Number(clock[2]));
  const words: Record<string, number> = {
    bir: 1,
    ikki: 2,
    uch: 3,
    "to'rt": 4,
    besh: 5,
    olti: 6,
    yetti: 7,
    sakkiz: 8,
    "to'qqiz": 9,
    "o'n": 10,
    "o'n besh": 15,
    yigirma: 20,
    "o'ttiz": 30,
  };
  const amount =
    /^(\d{1,4}|[a-z']+|o'n besh) *(soniya|sekund|daqiqa|minut)(?:ga|siga|dan)? (?:(oldinga|orqaga|ortga) )?(o'tkaz|qo'y|qaytar|sur)$/.exec(
      s,
    );
  if (amount) {
    const n = Number(amount[1]) || words[amount[1]!];
    if (!n || !Number.isFinite(n)) return null;
    const seconds = n * (/daqiqa|minut/.test(amount[2]!) ? 60 : 1);
    if (amount[3] || amount[4] === "qaytar") return command("move", seconds * (amount[3] === "oldinga" ? 1 : -1));
    return command(amount[4] === "qo'y" || amount[0].includes("siga ") ? "seek" : "move", seconds);
  }
  if (/^(?:ozroq|sal|biroz|bir oz|oldinga|orqaga|ortga) (?:o'tkaz|qaytar|sur)$/.test(s))
    return command("move", /orqaga|ortga|qaytar/.test(s) ? -10 : 10);
  return null;
}

// Serialized into Electron's isolated world. Keep this function self-contained.
export async function controlVideo({ action, value }: Playback): Promise<string> {
  if (location.origin !== "https://www.youtube.com") return "Hamroh oynasida YouTube videosi ochilmagan.";
  const container = document.querySelector("#movie_player");
  if (container?.classList.contains("ad-showing")) return "Reklama tugagach qayta urinib ko‘ring.";
  const v = container?.querySelector<HTMLVideoElement>("video.html5-main-video");
  if (!v || !v.currentSrc) return "Video hali yuklanmagan.";
  if (action === "pause") {
    v.pause();
    return v.paused ? "Video to‘xtatildi." : "Video to‘xtamadi.";
  }
  if (action === "resume") {
    await Promise.race([v.play(), new Promise((resolve) => setTimeout(resolve, 2000))]);
    return v.paused ? "Video boshlanmadi." : "Video davom etmoqda.";
  }
  if (action === "mute" || action === "unmute") {
    v.muted = action === "mute";
    return v.muted ? "Video ovozi o‘chirildi." : "Video ovozi yoqildi.";
  }
  if (!Number.isFinite(v.duration) || v.duration <= 0 || container?.classList.contains("ytp-live"))
    return "Video davomiyligi aniqlanmadi yoki jonli efir.";
  const target = Math.min(
    v.duration,
    Math.max(0, action === "fraction" ? v.duration * value : action === "move" ? v.currentTime + value : value),
  );
  const src = v.currentSrc;
  if (Math.abs(target - v.currentTime) > 0.05) {
    await new Promise<void>((resolve, reject) => {
      const finish = () => {
        clearTimeout(timer);
        v.removeEventListener("seeked", finish);
        resolve();
      };
      const timer = setTimeout(finish, 2500);
      v.addEventListener("seeked", finish);
      try {
        v.currentTime = target;
      } catch (e) {
        reject(e);
        finish();
      }
    });
  }
  if (v.seeking || v.currentSrc !== src || Math.abs(v.currentTime - target) > 1.5) return "O‘tkazish tasdiqlanmadi.";
  const t = Math.floor(target);
  return "Video " + Math.floor(t / 60) + ":" + String(t % 60).padStart(2, "0") + " ga o‘tkazildi.";
}
