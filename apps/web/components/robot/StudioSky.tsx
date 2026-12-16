import { useEffect, useState } from "react";
import s from "./atlas.module.css";
export function StudioSky() {
  const [setting, choose] = useState("clock");
  const [hour, clock] = useState(() => new Date().getUTCHours());
  const [weather, set] = useState<{ day: boolean; sunny: boolean; rain: boolean; time: string } | null>();
  useEffect(() => {
    const controller = new AbortController();
    function refresh() {
      clock(new Date().getUTCHours());
      if (setting === "live")
        void fetch("/hamroh-demo/sky", { signal: controller.signal })
          .then((r) => (r.ok ? r.json() : null))
          .then(
            (v) => {
              if (!controller.signal.aborted) set(v);
            },
            () => {
              if (!controller.signal.aborted) set(null);
            },
          );
    }
    refresh();
    const timer = setInterval(refresh, 900000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [setting]);
  const local = (hour + 5) % 24;
  const auto = local >= 6 && local < 19 ? "day" : "night";
  const sky =
    setting === "live" && weather
      ? weather.rain
        ? "rain"
        : !weather.day
          ? "night"
          : weather.sunny
            ? "sun"
            : "day"
      : setting === "clock" || setting === "live"
        ? auto
        : setting;
  return (
    <div className={s.sky} data-sky={sky}>
      <select aria-label="Kabinet yorug‘ligi" value={setting} onChange={(e) => choose(e.target.value)}>
        <option value="clock">Toshkent vaqti</option>
        <option value="live">Xatirchi ob-havosi</option>
        <option value="sun">Quyosh</option>
        <option value="day">Kunduz</option>
        <option value="night">Tun</option>
        <option value="rain">Yomg‘ir</option>
      </select>
      {setting === "live" && (
        <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">
          Open-Meteo ·{" "}
          {weather === undefined ? "…" : (weather?.time?.replace("T", " ") ?? "Olinmadi, vaqt rejimi")}
        </a>
      )}
    </div>
  );
}
