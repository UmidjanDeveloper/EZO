"use client";
import {Atlas} from "@/components/robot/Atlas";
import {StudioSky} from "@/components/robot/StudioSky";
import type { Gaze } from "@ezo/avatar";
import type { Portrait } from "@/components/robot/office-portrait";
import css from "./demo.module.css";
import React, { useState, useRef, useEffect, useCallback } from "react";

import { createOfficeRig } from "@/components/robot/office-rig";
import { createPortrait } from "@/components/robot/office-portrait";
import { CouncilOverlay } from "@/components/robot/CouncilOverlay";
import { STAGE_AGENTS } from "@/components/robot/NeuralAgents";
import { FaceTracking } from "@/components/robot/FaceTracking";
import styles from "@/components/robot/council.module.css";
import { Mic, AudioLines, Smile, RotateCcw } from "lucide-react";
const samples = [
  "Tadqiqot natijalarini manbalar bo‘yicha solishtiryapman.",
  "Yig‘ilish bayonnomasi  ·  Namuna\n\nXatirchi tumanida bandlik holati\n\n1. Dehqonoboddagi bo‘sh ish o‘rinlarini aniqlash.\n2. Mahallalar kesimida haftalik hisobot tayyorlash.",
  "Bugungi uchrashuvlar\n09:00   Ishchi guruh\n11:30   Mahallalar bilan muloqot",
  "Xatirchi · Namuna\nMustaqillik 84%\nDehqonobod 65%\nSangijuman 72%",
  "Hujjat tahlili\nQaror bandlari, ijro muddati va mas’ul tashkilotlar.",
  "Xabar loyihasi\nHurmatli hamkasblar, yig‘ilish soat 10:00 da boshlanadi.",
];
const citations = [
  {
    url: "https://lex.uz/uz/docs/-6445145#-6445179",
    excerpt:
      "Oʻzbekiston Respublikasining davlat tili oʻzbek tilidir.\nOʻzbekiston Respublikasi oʻz hududida istiqomat qiluvchi millat va elatlarning tillari, urf-odatlari va anʼanalari hurmat qilinishini taʼminlaydi, ularning rivojlanishi uchun sharoit yaratadi.",
    title: "Oʻzbekiston Respublikasi Konstitutsiyasi",
    location: "4-modda",
    heading: "",
  },
  {
    url: "https://lex.uz/uz/docs/-6445145#-6445182",
    excerpt:
      "Oʻzbekiston Respublikasi qonun bilan tasdiqlanadigan oʻz davlat ramzlari — bayrogʻi, gerbi va madhiyasiga ega.\nDavlat ramzlari davlat himoyasidadir.",
    title: "Oʻzbekiston Respublikasi Konstitutsiyasi",
    location: "5-modda",
    heading: "",
  },
];
export default function Demo() {
  const [atlas,openAtlas]=useState(false);
  const [daily, dailyMode] = useState(false);
  const [step, setStep] = useState(-1);
  const cues = ["Mustaqillik", "Dehqonobod", "Sangijuman", "4-modda", "5-modda", "Bayonnoma"];
  const [full, setFull] = useState(false);
  const [controls, show] = useState(true);
  const canvas = useRef<HTMLCanvasElement>(null),
    gaze = useRef<Gaze | null>(null),
    pose = useRef({ mode: "Tayyor", active: -1 });
  const [agent, setActive] = useState(-1),
    [state, setMode] = useState("Tayyor"),
    [failure, setFailure] = useState(false);
  useEffect(() => {
    if (step < 0) return;
    const timer = setTimeout(
      () => {
        if (step === 5) {
          setStep(-1);
          setActive(-1);
          setMode("Tayyor");
          show(false);
        } else setStep(step + 1);
      },
      step < 3 ? 4300 : 6500,
    );
    return () => clearTimeout(timer);
  }, [step]);
  const active = step < 0 ? agent : step < 3 ? 3 : step === 5 ? 1 : 4;
  const mode = step < 0 ? state : "Gapiryapti";
  const look = useCallback((g: Gaze | null) => {
    gaze.current = g;
  }, []);
  useEffect(() => {
    pose.current = { mode, active };
  }, [mode, active]);
  useEffect(() => {
    const controller = new AbortController();
    const surfaceCanvas = canvas.current!;
    surfaceCanvas.dataset.motion = matchMedia("(prefers-reduced-motion: reduce)").matches ? "reduced" : "auto";
    let stage: Portrait | undefined;
    const toggle = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        openAtlas(false);
        dailyMode(false);
        setStep(-1);
        setFull(false);
        setActive(-1);
        setMode("Tayyor");
        show(false);
      }
      if (e.key === "Enter" && e.target === document.body) show((value) => !value);
    };
    document.addEventListener("keydown", toggle);
    let frame = 0,
      x = 0,
      y = 0;
    function loop(ms: number) {
      const t = ms / 1000,
        { mode, active: i } = pose.current,
        side = i % 2 ? 1 : -1;
      const target =
        i < 0
          ? gaze.current
          : {
              yaw: side * 0.87,
              pitch: (innerWidth / innerHeight <= 1.1 ? [1, 0.8, 0.6] : [0.55, 0, -0.42])[i >> 1],
            };
      x += ((target?.yaw || 0) - x) * 0.1;
      y += (-(target?.pitch || 0) - y) * 0.1;
      const laugh = mode === "Tabassum" ? 1 : 0;
      stage?.draw({
        time: t,
        x,
        y,
        roundness: 0.3,
        roll: 0,
        eyeX: x,
        eyeY: y,
        jaw: mode === "Gapiryapti" ? Math.abs(Math.sin(t * 12) * Math.sin(t * 4)) : 0,
        blink: Math.pow(Math.max(0, Math.cos(1.6 * t)), 120),
        smile: laugh,
        sad: 0,
        cry: 0,
        anger: 0,
        attention: mode === "Tinglayapti" ? 1 : 0,
        laugh,
        agent: i,
      });
      frame = requestAnimationFrame(loop);
    }
    createOfficeRig(surfaceCanvas, controller.signal)
      .catch(() => undefined)
      .then((rig) => {
        // Strict Mode can cancel the first mount while textures are loading.
        // A cancelled mount must never claim the next mount's canvas as 2D.
        if (controller.signal.aborted) {
          rig?.dispose();
          return;
        }
        surfaceCanvas.dataset.renderer = rig ? "webgl" : "portrait";
        return rig ?? createPortrait(surfaceCanvas, controller.signal, { council: true });
      })
      .then((surface) => {
        if (!surface) return;
        if (controller.signal.aborted) {
          surface.dispose();
          return;
        }
        stage = surface;
        frame = requestAnimationFrame(loop);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailure(true);
      });
    return () => {
      document.removeEventListener("keydown", toggle);
      controller.abort();
      cancelAnimationFrame(frame);
      stage?.dispose();
    };
  }, []);
  return (
    <main
      className={css.scene} data-atlas={atlas}
      data-open={controls}
      onPointerUp={() => { if (canvas.current) delete canvas.current.dataset.turn; }}
      onPointerLeave={() => { if (canvas.current) delete canvas.current.dataset.turn; }}
      onPointerCancel={() => { if (canvas.current) delete canvas.current.dataset.turn; }}
      onPointerMove={(e) => {
        if (full && e.buttons && canvas.current) canvas.current.dataset.turn = String((e.clientX / innerWidth - 0.5) * 2.4);
        look({
          yaw: (e.clientX / innerWidth) * 2 - 1,
          pitch: 1 - (e.clientY / innerHeight) * 2,
        });
      }}
    >
      <button
        className={css.start}
        style={{ left: "3%", right: "auto", display: "block" }}
        onClick={() => {
          setStep(-1);
          setFull(false);
          setMode("Tayyor");
          show(!daily);
          setActive(daily ? -1 : 2);
          dailyMode(!daily);
        }}
      >
        {daily ? "× Yopish" : "Brifing · namuna"}
      </button>
      <button
        className={css.start}
        onClick={() => {
          dailyMode(false);
          if (step < 0) {
            setFull(false);
            show(true);
            setStep(0);
          } else {
            setStep(-1);
            setActive(-1);
            show(false);
            setMode("Tayyor");
          }
        }}
      >
        {step < 0 ? "▶  Taqdimot" : "■  Yakunlash"}
      </button>
      <canvas
        data-full={full}
        ref={canvas}
        aria-label="Hamroh"
        onClick={() => {
          dailyMode(false);
          setStep(-1);
          if(atlas)return;
          show(!controls);
          setActive(-1);
          setMode("Tayyor");
          look(null);
        }}
      />
      {!full&&controls&&step<0&&!daily&&agent<0&&<StudioSky/>}
      {atlas&&<Atlas demo close={()=>openAtlas(false)}/>}
      {failure && <p>Sahna yuklanmadi</p>}
      <header>
        <button
          onClick={() => {
            dailyMode(false);
            setStep(-1);
            setActive(-1);
            setMode("Tayyor");
            setFull(!full);
          }}
        >
          {full ? "Kabinet" : "To‘liq tana"}
        </button>
        <button onClick={()=>{setFull(false);dailyMode(false);setStep(-1);setActive(-1);setMode("Tayyor");openAtlas(true)}}>Atlas</button>
        <small>Namuna</small>
        <FaceTracking language="uz" look={look} />
      </header>
      {controls && !full && !atlas && (
        <CouncilOverlay
          demoBrief={daily ? (map) => <SampleBrief map={map} /> : undefined}
          spoken={cues[step]}
          citations={active === 4 ? citations : []}
          active={STAGE_AGENTS[active]?.id}
          reply={samples[active] ?? ""}
          language="uz"
          onSelect={(id) => {
            dailyMode(false);
            setStep(-1);
            setActive(STAGE_AGENTS.findIndex((a) => a.id === id));
            setMode("Gapiryapti");
          }}
        />
      )}
      {controls && !full && active >= 0 && step < 0 && !daily && (
        <button type="button" className={css.dismiss} onClick={() => {
          setActive(-1);
          setMode("Tayyor");
        }}>Yopish ×</button>
      )}
      <footer>
        {(
          [
            ["Tinglayapti", Mic],
            ["Gapiryapti", AudioLines],
            ["Tabassum", Smile],
            ["Tayyor", RotateCcw],
          ] as const
        ).map(([name, Icon]) => (
          <button
            key={name}
            aria-label={name}
            title={name}
            aria-pressed={mode === name}
            onClick={() => {
              dailyMode(false);
              setStep(-1);
              setActive(-1);
              setMode(name);
              if (name === "Tayyor") {
                show(false);
                setFull(false);
              }
            }}
          >
            <Icon size={18} />
          </button>
        ))}
        <span>{mode}</span>
      </footer>
    </main>
  );
}
const measures = ["Dehqonobod", "Sangijuman", "Mustaqillik"].map((name, i) => ({
  name,
  percent: [65, 72, 84][i],
}));
function SampleBrief({ map }: { map: (rows: typeof measures) => React.ReactNode }) {
  const [tab, setTab] = useState(0);
  const [project, select] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => () => window.speechSynthesis?.cancel(), []);
  function read() {
    if (!window.speechSynthesis) {
      setError(true);
      return;
    }
    window.speechSynthesis.cancel();
    const voice = new SpeechSynthesisUtterance(
      "Namuna. Muddati o‘tgan bitta topshiriq bor. Bugun bitta topshiriqning muddati tugaydi. Kechikkan murojaat yo‘q.",
    );
    voice.lang = "uz-UZ";
    voice.onerror = (e) => {
      if (!["canceled", "interrupted"].includes(e.error)) setError(true);
    };
    window.speechSynthesis.speak(voice);
  }
  return (
    <div className={styles.brief}>
      <header>
        <strong data-aim="">Kunlik brifing</strong> Namuna <button onClick={read}>▶ Tinglash</button>
      </header>
      {error && <small>Brauzer ovozli o‘qishni boshlay olmadi.</small>}
      <nav>
        {["Ijro", "Loyihalar", "Lex.uz", "Yig‘ilishlar"].map((name, i) => (
          <button key={name} aria-pressed={tab === i} onClick={() => setTab(i)}>
            {name}
          </button>
        ))}
      </nav>
      {tab === 0 && (
        <>
          <div className={styles.metrics}>
            <div>
              Kechikkan<b>1</b>
            </div>
            <div>
              Bugun<b>1</b>
            </div>
            <div>
              Murojaat · kech<b>0</b>
            </div>
          </div>
          <details>
            <summary>Yil boshidan bajarilganlar · bir xil davr</summary>
            {[92, 113].map((n, i) => (
              <div className={styles.project} key={n}>
                {2025 + i} · {n} ta
                <i style={{ width: (n / 113) * 100 + "%" }} />
              </div>
            ))}
          </details>
          <section>
            T-01 · Suv ta’minoti bo‘yicha hisobot<small>Kommunal bo‘lim</small>
          </section>
          <section>
            T-02 · Bandlik ko‘rsatkichlarini tekshirish
            <small>Bandlik bo‘limi</small>
          </section>
        </>
      )}
      {tab === 1 && (
        <>
          <select aria-label="Loyiha" value={project ? "x" : ""} onChange={(e) => select(!!e.target.value)}>
            <option value="">Faol loyihalar · 1</option>
            <option value="x">Bandlik · namuna</option>
          </select>
          {project ? (
            map(measures)
          ) : (
            <button className={styles.project} onClick={() => select(true)}>
              Bandlik · namuna · 74%
              <i style={{ width: "74%" }} />
            </button>
          )}
        </>
      )}
      {tab === 2 &&
        citations.map((c) => (
          <section key={c.url}>
            <a href={c.url} target="_blank" rel="noopener noreferrer">
              {c.title} · {c.location} ↗
            </a>
          </section>
        ))}
      {tab === 3 && (
        <section>
          Infratuzilma · namuna
          <small>T-01 · Suv ta’minoti bo‘yicha hisobot</small>
        </section>
      )}
    </div>
  );
}
